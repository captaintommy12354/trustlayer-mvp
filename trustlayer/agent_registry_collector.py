"""
ERC-8004 注册增量采集（Chainbase SQL）
=====================================
每天把自上次采集区块之后的 Registered 事件增量拉回，合并进 chainbase_agents_full.json。
与 relation_collector.py 共用 Chainbase SQL 客户端与本地 .env 读取逻辑。

用法：
  python -m trustlayer.agent_registry_collector            # 增量（读 data/agent_registry_state.json）
  python -m trustlayer.agent_registry_collector --dry-run  # 只查询打印，不落盘
  python -m trustlayer.agent_registry_collector --init     # 用 chainbase_agents_raw.json 最大 block 初始化 state

状态文件：data/agent_registry_state.json  {"last_block": int, "updated_at": iso}
"""
import argparse
import base64
import json
import os
import sys
import time
import urllib.error
from datetime import datetime, timezone

if hasattr(sys.stdout, "reconfigure"):
    try:
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    except Exception:
        pass

from trustlayer import relation_collector as rc

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
DATA = os.path.join(ROOT, "data")

IDENTITY_REGISTRY = "0x8004a169fb4a3325136eb29fa0ceb6d2e539a432"
REGISTERED_TOPIC0 = "0xca52e62c367d81bb2e328eb795f7c7ba24afb478408a26c0e201d155c449bc4a"

AGENTS_FILE = os.path.join(DATA, "chainbase_agents_full.json")
RAW_FILE = os.path.join(DATA, "chainbase_agents_raw.json")
STATE_FILE = os.path.join(DATA, "agent_registry_state.json")
DELTA_DIR = os.path.join(ROOT, "worker", "sql")


def _load(path, default):
    try:
        with open(path, "r", encoding="utf-8") as fh:
            return json.load(fh)
    except FileNotFoundError:
        return default


def _save(path, obj, compact=False):
    tmp = path + ".tmp"
    with open(tmp, "w", encoding="utf-8") as fh:
        if compact:
            json.dump(obj, fh, ensure_ascii=False, separators=(",", ":"))
        else:
            json.dump(obj, fh, ensure_ascii=False, indent=1)
    os.replace(tmp, path)


def decode_abi_string(hexstr):
    if not hexstr or hexstr == "0x":
        return ""
    h = hexstr[2:] if hexstr.startswith("0x") else hexstr
    if len(h) < 128:
        return ""
    try:
        off = int(h[0:64], 16) * 2
        if off + 64 > len(h):
            return ""
        ln = int(h[off:off + 64], 16)
        body = h[off + 64: off + 64 + ln * 2]
        return bytes.fromhex(body).decode("utf-8", errors="replace")
    except Exception:
        return ""


def card_from_uri(uri):
    if not uri.startswith("data:"):
        return None
    i = uri.find("base64,")
    if i < 0:
        return None
    try:
        txt = base64.b64decode(uri[i + 7:]).decode("utf-8", errors="replace")
        return json.loads(txt)
    except Exception:
        return None


def rows_to_agents(rows):
    out = []
    for r in rows:
        aid = str(r.get("agent_id_dec") or r.get("agent_id") or "")
        if not aid:
            continue
        uri = decode_abi_string(r.get("data") or "")
        card = card_from_uri(uri)
        if card is None and uri.startswith("{"):
            try:
                card = json.loads(uri)
            except Exception:
                card = None
        card = card if isinstance(card, dict) else {}
        name = card.get("name") if isinstance(card.get("name"), str) else ""
        cands = []

        def _http(u):
            return isinstance(u, str) and (u.startswith("http://") or u.startswith("https://"))

        for s in (card.get("services") or []):
            if isinstance(s, str):
                if _http(s):
                    cands.append(s)
                continue
            if isinstance(s, dict):
                if _http(s.get("endpoint")):
                    cands.append(s["endpoint"])
                if _http(s.get("url")):
                    cands.append(s["url"])
        for e in (card.get("endpoints") or []):
            if _http(e):
                cands.append(e)
            elif isinstance(e, dict):
                if _http(e.get("endpoint")):
                    cands.append(e["endpoint"])
                if _http(e.get("url")):
                    cands.append(e["url"])
        ep = ""
        if cands:
            ep = cands[0]
        elif _http(card.get("endpoint")):
            ep = card["endpoint"]
        out.append({
            "agent_id": aid,
            "name": (name or "").strip()[:120],
            "endpoint": (ep or "")[:300],
            "risk_level": "REVIEW",
            "owner": (r.get("owner") or "").lower(),
            "tx_hash": r.get("transaction_hash") or "",
            "block_time": str(r.get("block_timestamp") or "").replace("T", " ")[:19],
            "metadata": "ERC-8004链上注册",
            "source": "chainbase_ethereum_direct",
            "chain": "ethereum",
            "registered_on_chain": True,
        })
    return out


def fetch_delta(last_block):
    sql = (
        "SELECT CONV(SUBSTR(topic1, 3), 16, 10) AS agent_id_dec, "
        "CONCAT('0x', SUBSTR(topic2, 27)) AS owner, "
        "block_number, block_timestamp, transaction_hash, log_index, data "
        "FROM ethereum.transaction_logs "
        "WHERE address = '%s' AND topic0 = '%s' AND block_number > %d "
        "ORDER BY block_number, log_index"
        % (IDENTITY_REGISTRY, REGISTERED_TOPIC0, last_block)
    )
    last_err = None
    for attempt in range(1, 7):
        try:
            return rc.run_sql(sql)
        except urllib.error.HTTPError as e:
            last_err = e
            if e.code != 429:
                raise
            wait = 20 * attempt
            print(f"  429 限流（第 {attempt} 次），等待 {wait}s 后重试…", flush=True)
            time.sleep(wait)
    raise last_err


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--dry-run", action="store_true")
    ap.add_argument("--init", action="store_true")
    args = ap.parse_args()

    raw = _load(RAW_FILE, [])
    agents = _load(AGENTS_FILE, [])

    state = _load(STATE_FILE, None)
    if args.init or not state:
        max_block = 0
        for r in raw:
            try:
                max_block = max(max_block, int(r.get("block_number") or 0))
            except Exception:
                pass
        if max_block == 0:
            max_block = max((int(a.get("block_number") or 0) for a in raw), default=0)
        state = {"last_block": max_block, "updated_at": None}
        print(f"初始化 state：last_block={max_block}（来源：chainbase_agents_raw.json）")
        if not args.dry_run:
            _save(STATE_FILE, state)

    last_block = int(state.get("last_block") or 0)
    print(f"增量查询 Registered：block_number > {last_block}")
    rows = fetch_delta(last_block)
    print(f"  返回 {len(rows)} 行")
    if rows:
        print("  block 范围:", rows[0].get("block_number"), "→", rows[-1].get("block_number"))
    if args.dry_run:
        return 0

    if not rows:
        state["updated_at"] = datetime.now(timezone.utc).isoformat()
        _save(STATE_FILE, state, compact=True)
        print("  无新增，state 不变")
        return 0

    new_agents = rows_to_agents(rows)
    by_id = {a["agent_id"]: i for i, a in enumerate(agents)}
    added = updated = 0
    for a in new_agents:
        if a["agent_id"] in by_id:
            agents[by_id[a["agent_id"]]] = a
            updated += 1
        else:
            by_id[a["agent_id"]] = len(agents)
            agents.append(a)
            added += 1

    _save(AGENTS_FILE, agents, compact=True)

    # 同步 raw（只追加新事件对应 agent，保持原字段结构）
    max_block_num = max(int(r.get("block_number") or 0) for r in rows)
    state = {"last_block": max_block_num, "updated_at": datetime.now(timezone.utc).isoformat()}

    if args.init:
        pass
    _save(STATE_FILE, state, compact=True)

    os.makedirs(DELTA_DIR, exist_ok=True)
    stamp = datetime.now(timezone.utc).strftime("%Y%m%d")
    delta_file = os.path.join(DELTA_DIR, f"erc8004_registered_delta_{stamp}.json")
    with open(delta_file, "w", encoding="utf-8") as fh:
        json.dump(rows, fh, ensure_ascii=False, separators=(",", ":"))

    print(f"  新增代理 {added}，更新代理 {updated}，总代理 {len(agents)}")
    print(f"  state.last_block → {max_block_num}")
    print(f"  delta 落盘：{delta_file}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
