#!/usr/bin/env python3
"""
真实关系采集：ERC-8004 ReputationRegistry NewFeedback → 信任关系入库
====================================================================

数据源（链上公共事件，无需任何许可）：
  Ethereum 主网 Reputation Registry
  0x8004baa17c55a88189ae136b182e5fda19de9b63

事件签名（keccak topic0 已用 4byte 目录与样本数据复核）：
  NewFeedback(uint256 indexed agentId, address indexed clientAddress,
              uint64 feedbackIndex, int128 value, uint8 valueDecimals,
              string indexed indexedTag1, string tag1, string tag2,
              string endpoint, string feedbackURI, bytes32 feedbackHash)
  topic0 = 0x6a4a61743519c9d648a14e6493f47dbe3ff1aa29e7785c96c8326a205e58febc

一条 NewFeedback = 一条真实的「客户地址 → agent」关系：
  src = clientAddress（真正在链上签出发送交易的钱包，不是自报）
  dst = agentId（被评的 ERC-8004 agent）
  其余保留：tag1/tag2/endpoint/value/valueDecimals/feedbackURI/feedbackHash

产物（append-only，按 tx_hash:log_index 幂等去重）：
  data/relations_feedback.json   全部关系记录（含 value/tag 等原始语义）
  data/graph_edges_real.json     TrustGraph 可加载的边（type=feedback）
  data/relations_summary.json    统计摘要

用法：
  python -m trustlayer.relation_collector --cache        # 用 worker/sql 里已下载的 Chainbase 结果（0 credits）
  python -m trustlayer.relation_collector --incremental  # 增量：从已有最大区块（-64 缓冲）查最新
  python -m trustlayer.relation_collector --full         # 全量重拉
"""
import argparse
import glob
import json
import os
import sys
import time
import urllib.request
import urllib.error
from collections import Counter
from datetime import datetime, timezone

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
DATA_DIR = os.path.join(ROOT, "data")
SQL_DIR = os.path.join(ROOT, "worker", "sql")
ENV_FILE = os.path.join(ROOT, "worker", ".chainbase.env")

FEEDBACK_FILE = os.path.join(DATA_DIR, "relations_feedback.json")
EDGES_FILE = os.path.join(DATA_DIR, "graph_edges_real.json")
SUMMARY_FILE = os.path.join(DATA_DIR, "relations_summary.json")

REPUTATION_REGISTRY = "0x8004baa17c55a88189ae136b182e5fda19de9b63"
NEW_FEEDBACK_TOPIC0 = "0x6a4a61743519c9d648a14e6493f47dbe3ff1aa29e7785c96c8326a205e58febc"
CHAINBASE_BASE = "https://api.chainbase.com/api/v1"
CHUNK_BLOCKS = 800_000
REORG_BUFFER_BLOCKS = 64
MAX_URI_LEN = 512


# ---------------------------------------------------------------- utils
def _log(*a):
    print(*a, flush=True)


def load_json(path, default):
    try:
        with open(path, "r", encoding="utf-8") as f:
            return json.load(f)
    except FileNotFoundError:
        return default


def save_json(path, obj):
    tmp = path + ".tmp"
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump(obj, f, ensure_ascii=False, separators=(",", ":"))
    os.replace(tmp, path)


def load_chainbase_key():
    key = os.environ.get("CHAINBASE_API_KEY", "").strip()
    if key:
        return key
    text = open(ENV_FILE, "r", encoding="utf-8").read()
    for line in text.splitlines():
        line = line.strip()
        if line.startswith("CHAINBASE_API_KEY="):
            return line.split("=", 1)[1].strip()
    raise RuntimeError("找不到 CHAINBASE_API_KEY（环境变量或 worker/.chainbase.env）")


# ---------------------------------------------------------------- chainbase SQL
def _http_json(method, path, body=None, key=None, timeout=120):
    req = urllib.request.Request(
        CHAINBASE_BASE + path,
        data=json.dumps(body).encode("utf-8") if body is not None else None,
        method=method,
        headers={
            "X-API-KEY": key,
            "Content-Type": "application/json; charset=utf-8",
            "User-Agent": "trust-relation-collector/1.0",
        },
    )
    with urllib.request.urlopen(req, timeout=timeout) as resp:
        return json.loads(resp.read().decode("utf-8"))


def run_sql(sql, poll=3.0, max_wait=600.0):
    """执行一条 Chainbase SQL，轮询到 FINISHED，返回 [{列名: 值}, ...]。"""
    key = load_chainbase_key()
    first = _http_json("POST", "/query/execute", {"sql": sql}, key)
    data = first.get("data")
    exec_id = None
    if isinstance(data, list) and data:
        exec_id = data[0].get("executionId") or data[0].get("execution_id")
    if not exec_id:
        raise RuntimeError("Chainbase 未返回 executionId: %s" % str(first)[:500])

    t0 = time.time()
    status = ""
    while time.time() - t0 < max_wait:
        time.sleep(poll)
        st = _http_json("GET", "/execution/%s/status" % exec_id, key=key)
        arr = st.get("data") or []
        status = str(arr[0].get("status", "")).upper() if arr else ""
        if status in ("FINISHED", "FAILED", "CANCELLED", "ERROR"):
            break
    if status != "FINISHED":
        raise RuntimeError("Chainbase 执行未完成: status=%s execution=%s" % (status, exec_id))

    res = _http_json("GET", "/execution/%s/results" % exec_id, key=key)
    table = res.get("data") or {}
    cols = [c["name"] for c in table.get("columns", [])]
    rows = table.get("data", [])
    return [dict(zip(cols, r)) for r in rows]


def _fetch_feedback_rows(start_block, end_block):
    sql = (
        "SELECT block_number, block_timestamp, transaction_hash, log_index, "
        "topic1, topic2, data FROM ethereum.transaction_logs "
        "WHERE address = '%s' AND topic0 = '%s' "
        "AND block_number BETWEEN %d AND %d ORDER BY block_number, log_index"
        % (REPUTATION_REGISTRY, NEW_FEEDBACK_TOPIC0, start_block, end_block)
    )
    return run_sql(sql)


def _block_bounds():
    sql = (
        "SELECT MIN(block_number) AS min_block, MAX(block_number) AS max_block "
        "FROM ethereum.transaction_logs WHERE address = '%s' AND topic0 = '%s'"
        % (REPUTATION_REGISTRY, NEW_FEEDBACK_TOPIC0)
    )
    r = run_sql(sql)[0]
    return int(r["min_block"]), int(r["max_block"])


def _chunks(start, end, size=CHUNK_BLOCKS):
    a = start
    while a <= end:
        yield a, min(end, a + size - 1)
        a += size


# ---------------------------------------------------------------- decode
def _word(data_hex, i):
    return int(data_hex[i * 64:(i + 1) * 64], 16)


def _dyn_string(data_hex, byte_off):
    ln = int(data_hex[byte_off * 2:byte_off * 2 + 64], 16)
    raw = bytes.fromhex(data_hex[byte_off * 2 + 64: byte_off * 2 + 64 + ln * 2])
    return raw.decode("utf-8", "replace")


def _ts_of(block_time):
    # Chainbase block_timestamp 形如 "2026-02-25 04:09:11"（UTC，无时区后缀）
    s = str(block_time).replace("T", " ").replace("Z", "")
    dt = datetime.strptime(s[:19], "%Y-%m-%d %H:%M:%S").replace(tzinfo=timezone.utc)
    return int(dt.timestamp())


def parse_row(row):
    """把一行 transaction_logs 解成一条关系记录。"""
    bn = int(row["block_number"])
    tx = row["transaction_hash"]
    li = int(row["log_index"])
    t1 = row["topic1"]
    t2 = row["topic2"]
    data = row["data"] or ""
    if data.startswith("0x") or data.startswith("0X"):
        data = data[2:]

    agent_id = int(t1, 16)
    client = "0x" + t2[-40:].lower()

    feedback_index = _word(data, 0)
    v = _word(data, 1)
    if v >= 2 ** 127:
        v -= 2 ** 128
    decimals = _word(data, 2)
    tag1 = _dyn_string(data, _word(data, 3))
    tag2 = _dyn_string(data, _word(data, 4))
    endpoint = _dyn_string(data, _word(data, 5))
    feedback_uri = _dyn_string(data, _word(data, 6))
    feedback_hash = "0x" + data[7 * 64:8 * 64]

    value = None
    if 0 <= decimals <= 30:
        value = v / (10 ** decimals)

    return {
        "id": "%s:%d" % (tx, li),
        "src": client,
        "dst": str(agent_id),
        "chain": "ethereum",
        "contract": REPUTATION_REGISTRY,
        "tx_hash": tx,
        "log_index": li,
        "block_number": bn,
        "block_time": row["block_timestamp"],
        "timestamp": _ts_of(row["block_timestamp"]),
        "feedback_index": feedback_index,
        "value_raw": v,
        "value_decimals": decimals,
        "value": value,
        "tag1": tag1,
        "tag2": tag2,
        "endpoint": endpoint,
        "feedback_uri": feedback_uri[:MAX_URI_LEN],
        "feedback_uri_len": len(feedback_uri),
        "feedback_hash": feedback_hash,
        "signed": True,
    }


def _rows_from_cache():
    files = sorted(glob.glob(os.path.join(SQL_DIR, "erc8004_feedback_chunk*_result.json")))
    rows = []
    for fp in files:
        d = json.load(open(fp, "r", encoding="utf-8"))
        table = d["data"]
        cols = [c["name"] for c in table["columns"]]
        for r in table["data"]:
            rows.append(dict(zip(cols, r)))
    return rows


# ---------------------------------------------------------------- build artifacts
def build_edge(r):
    # TrustRank 的时间戳单位是「天」（time_decay_factor 用 days）；记录里是 unix 秒，这里换算
    return {
        "src": r["src"],
        "dst": r["dst"],
        "type": "feedback",
        "weight": 1.0,
        "timestamp": round(r["timestamp"] / 86400.0, 6),
        "signed": True,
        "note": "ERC-8004 NewFeedback tag1=%s tag2=%s tx=%s#%d" % (r["tag1"], r["tag2"], r["tx_hash"], r["log_index"]),
    }


def summarize(records):
    n = len(records)
    agents = {r["dst"] for r in records}
    clients = {r["src"] for r in records}
    tags = Counter(r["tag1"] for r in records)
    vals = [r["value"] for r in records if r["value"] is not None]
    clean_vals = [v for v in vals if 0 <= v <= 100]
    out_of_range = [v for v in vals if v > 100 or v < 0]
    endpoints = sum(1 for r in records if r["endpoint"])
    uris = sum(1 for r in records if r["feedback_uri"])
    blocks = [r["block_number"] for r in records]
    times = sorted(r["block_time"] for r in records)
    return {
        "generated_at": datetime.now(timezone.utc).isoformat(),
        "source": {
            "chain": "ethereum",
            "contract": REPUTATION_REGISTRY,
            "event": "NewFeedback",
            "topic0": NEW_FEEDBACK_TOPIC0,
            "data_source": "Chainbase SQL API (ethereum.transaction_logs)",
        },
        "total_feedback": n,
        "unique_agents": len(agents),
        "unique_clients": len(clients),
        "with_endpoint": endpoints,
        "with_feedback_uri": uris,
        "top_tag1": tags.most_common(20),
        "value_stats": {
            "count": len(vals),
            "min": min(vals) if vals else None,
            "max": max(vals) if vals else None,
            "mean": (sum(clean_vals) / len(clean_vals)) if clean_vals else None,
            "in_0_100": len(clean_vals),
            "out_of_range": len(out_of_range),
        },
        "block_range": [min(blocks), max(blocks)] if blocks else None,
        "time_range": [times[0], times[-1]] if times else None,
    }


def write_artifacts(records):
    records = sorted(records, key=lambda r: (r["block_number"], r["log_index"]))
    save_json(FEEDBACK_FILE, records)
    save_json(EDGES_FILE, [build_edge(r) for r in records])
    summary = summarize(records)
    save_json(SUMMARY_FILE, summary)
    return summary


# ---------------------------------------------------------------- graph helper
def load_graph(records=None):
    """把 data/relations_feedback.json 加载成 TrustGraph（src=client 买方，dst=agent 卖方）。"""
    from .trust_graph import TrustGraph, EdgeType
    if records is None:
        records = load_json(FEEDBACK_FILE, [])
    g = TrustGraph()
    for r in records:
        g.add_edge(r["src"], r["dst"], EdgeType.FEEDBACK, weight=1.0,
                   timestamp=round(r["timestamp"] / 86400.0, 6), signed=True, src_is_caller=True)
    return g


# ---------------------------------------------------------------- main
def _merge(existing, new_records):
    by_id = {r["id"]: r for r in existing}
    added = 0
    for r in new_records:
        if r["id"] not in by_id:
            by_id[r["id"]] = r
            added += 1
    return list(by_id.values()), added


def main():
    ap = argparse.ArgumentParser(description="ERC-8004 真实关系采集（ReputationRegistry NewFeedback）")
    g = ap.add_mutually_exclusive_group(required=True)
    g.add_argument("--cache", action="store_true", help="用 worker/sql 已下载的 Chainbase 结果（0 credits）")
    g.add_argument("--incremental", action="store_true", help="从已有最大区块往后增量查最新")
    g.add_argument("--full", action="store_true", help="全量重拉（从事件最早区块到最新）")
    ap.add_argument("--chunk", type=int, default=CHUNK_BLOCKS, help="每块区块跨度（默认 800000）")
    args = ap.parse_args()

    existing = load_json(FEEDBACK_FILE, [])

    if args.cache:
        rows = _rows_from_cache()
        if not rows:
            raise SystemExit("没有可用的 worker/sql/erc8004_feedback_chunk*_result.json 缓存")
        _log("缓存行数:", len(rows))
        merged, added = _merge(existing, [parse_row(r) for r in rows])
        summary = write_artifacts(merged)
        _log("新增:", added, "累计:", summary["total_feedback"])
    else:
        lo, hi = _block_bounds()
        _log("链上事件区块范围:", lo, "→", hi)
        if args.incremental and existing:
            start = max(int(r["block_number"]) for r in existing) - REORG_BUFFER_BLOCKS
            start = max(start, lo)
        else:
            start = lo
        total_added = 0
        for (a, b) in _chunks(start, hi, args.chunk):
            _log("拉取区块", a, "→", b)
            rows = _fetch_feedback_rows(a, b)
            merged, added = _merge(existing, [parse_row(r) for r in rows])
            existing = merged
            total_added += added
            write_artifacts(existing)
            _log("  rows:", len(rows), "新增:", added, "累计:", len(existing))
        summary = summarize(existing)
        if not existing:
            write_artifacts(existing)
        _log("完成。新增:", total_added, "累计:", summary["total_feedback"])

    _log("agents:", summary["unique_agents"], "clients:", summary["unique_clients"])
    _log("产物:", FEEDBACK_FILE, "|", EDGES_FILE, "|", SUMMARY_FILE)


if __name__ == "__main__":
    main()
