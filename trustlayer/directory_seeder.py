"""
目录皮增量灌入脚本
=================
把链上/BigQuery 查回的 agent 数据合并进目录快照，生成 KV 值文件，写入 Worker 的 KV。
这是"9 万 Agent 灌入"的最后一段代码，等链上数据到位（BigQuery 1/1 免费重置 / 公共 RPC / Chainbase）后执行。

【关键机制】trust-directory.js 的 loadDirectory() 优先读 KV `directory_latest`，
只有 KV 空时才 fallback 到内联 SEED_AGENTS（711）。所以灌 9 万走 KV，
改内联 JS 无意义（且 9 万内联会超 Worker bundle 限制）。

流程：
1. 读 bigquery_agents_full.json（链上直查结果）
2. 读现有目录快照 directory_snapshot.json
3. 合并去重（按 agent_id，链上注册优先，补强证据）
4. 写全量快照 directory_snapshot_full.json（可读）
5. 生成 KV 值文件 kv_directory_latest.json（紧凑 JSON，省 KV 25MB 空间）+ 大小校验
6. 提示 wrangler kv:put 灌入 Cloudflare

用法：python -m trustlayer.directory_seeder
"""
import io, sys, os, json
if hasattr(sys.stdout, "reconfigure"):
    try:
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    except Exception:
        pass
HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
DATA = os.path.join(ROOT, "data")

BQ_FILE = os.path.join(DATA, "bigquery_agents_full.json")
CHAINBASE_FILE = os.path.join(DATA, "chainbase_agents_full.json")
EFFECTIVE_FILE = os.path.join(DATA, "chainbase_agents_effective.json")
SNAP_FILE = os.path.join(DATA, "directory_snapshot.json")
FULL_SNAP = os.path.join(DATA, "directory_snapshot_full.json")
KV_VALUE_FILE = os.path.join(DATA, "kv_directory_latest.json")   # KV 灌入值文件
KV_LIMIT_MB = 25                                                 # Cloudflare KV 单 value 上限


def load(path, default):
    if os.path.exists(path):
        return json.load(open(path, encoding="utf-8"))
    return default


def merge(existing, new):
    """合并：existing 优先保留完整字段，new 补充链上证据。"""
    by_id = {}
    for a in existing:
        by_id[a["agent_id"]] = dict(a)
    for a in new:
        aid = a["agent_id"]
        if aid not in by_id:
            by_id[aid] = dict(a)
        else:
            # 已有：补链上证据
            e = by_id[aid]
            if not e.get("registered_on_chain") and a.get("registered_on_chain"):
                e["registered_on_chain"] = True
            if not e.get("chain") and a.get("chain"):
                e["chain"] = a["chain"]
            if not e.get("source") or e.get("source") == "thewalletshift":
                e["source"] = a.get("source", "bigquery_direct")
            # 刷量过滤标签/证据以最新一次过滤为准（覆盖旧值，existing 优先不适用于这些计算字段）
            if a.get("sybil_status"):
                e["sybil_status"] = a["sybil_status"]
                if a.get("sybil_evidence") is not None:
                    e["sybil_evidence"] = a["sybil_evidence"]
    return list(by_id.values())


def main():
    # 优先用刷量过滤后的有效代理；--raw 可强制灌入链上全量；否则 fallback 到 BigQuery
    use_raw = "--raw" in sys.argv
    effective = [] if use_raw else load(EFFECTIVE_FILE, [])
    chainbase = load(CHAINBASE_FILE, [])
    if effective:
        new_agents = effective
        src_label = "Chainbase 链上直查（已过滤 confirmed_sybil）"
    elif chainbase:
        new_agents = chainbase
        src_label = "Chainbase 链上直查（全量，未过滤）"
    else:
        new_agents = load(BQ_FILE, [])
        src_label = "BigQuery 直查"
    snap = load(SNAP_FILE, [])

    merged = merge(snap, new_agents)

    # 写全量快照（可读）
    with open(FULL_SNAP, "w", encoding="utf-8") as fh:
        json.dump(merged, fh, ensure_ascii=False, indent=2)

    # 生成 KV 值文件（紧凑 JSON，省 KV 25MB 空间；Worker loadDirectory 读 KV，不读内联）
    with open(KV_VALUE_FILE, "w", encoding="utf-8") as fh:
        fh.write(json.dumps(merged, ensure_ascii=False, separators=(",", ":")))
    kv_bytes = os.path.getsize(KV_VALUE_FILE)
    kv_ok = kv_bytes < KV_LIMIT_MB * 1024 * 1024

    print("=" * 56)
    print("目录皮增量灌入（走 KV，不改内联 JS）")
    print("=" * 56)
    print(f"  原目录快照：{len(snap)}")
    print(f"  {src_label} 输入：{len(new_agents)}")
    print(f"  合并后：{len(merged)}（去重）")
    print(f"  全量快照：{FULL_SNAP}")
    print(f"  KV 值文件：{KV_VALUE_FILE}（{kv_bytes/1024/1024:.2f}MB）" + ("✓ 在 25MB 限内" if kv_ok else "✗ 超 25MB，需分片灌入"))
    if kv_ok:
        print(f'  灌入 KV：wrangler kv key put directory_latest --namespace-id 78f91701eef84fe986bce0dac0b85bf0 --path "{KV_VALUE_FILE}" --remote')
        print("  （灌入后 Worker 读 KV；内联 SEED_AGENTS 711 仅 KV 空时 fallback）")
    print("  再部署（可选）：wrangler deploy -c wrangler.directory.toml")
    return merged


if __name__ == "__main__":
    main()
