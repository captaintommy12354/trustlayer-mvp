"""
目录皮增量灌入脚本
=================
把 BigQuery 查回的 agent 数据，合并进目录快照，注入 Worker 文件，重新部署。
这是"9 万 Agent 灌入"的最后一段代码，等 BigQuery 凭据到位后执行。

流程：
1. 读 bigquery_agents_full.json（BigQuery 直查结果）
2. 读现有目录快照 directory_snapshot.json
3. 合并去重（按 agent_id，BigQuery 链上注册优先，补强证据）
4. 写入新快照 directory_snapshot_full.json
5. 注入 Worker 文件 trust-directory.js（替换 __SEED_DIRECTORY__）
6. 提示重新部署

用法：python -m trustlayer.directory_seeder
"""
import io, sys, os, json
sys.stdout = io.TextIOWrapper(sys.stdout.buffer, encoding="utf-8", errors="replace")
HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
DATA = os.path.join(ROOT, "data")

BQ_FILE = os.path.join(DATA, "bigquery_agents_full.json")
SNAP_FILE = os.path.join(DATA, "directory_snapshot.json")
FULL_SNAP = os.path.join(DATA, "directory_snapshot_full.json")
WORKER = os.path.join(ROOT, "worker", "trust-directory.js")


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
    return list(by_id.values())


def main():
    bq = load(BQ_FILE, [])
    snap = load(SNAP_FILE, [])

    merged = merge(snap, bq)

    # 写入新快照
    with open(FULL_SNAP, "w", encoding="utf-8") as fh:
        json.dump(merged, fh, ensure_ascii=False, indent=2)

    # 注入 Worker
    with open(WORKER, "r", encoding="utf-8") as fh:
        js = fh.read()
    js = js.replace("__SEED_DIRECTORY__", json.dumps(merged, ensure_ascii=False))
    with open(WORKER, "w", encoding="utf-8") as fh:
        fh.write(js)

    print("=" * 56)
    print("目录皮增量灌入")
    print("=" * 56)
    print(f"  原目录快照：{len(snap)}")
    print(f"  BigQuery 新增：{len(bq)}")
    print(f"  合并后：{len(merged)}（去重）")
    print(f"  新快照：{FULL_SNAP}")
    print(f"  已注入 Worker：{WORKER}")
    print("  下一步：wrangler deploy -c wrangler.directory.toml 重新部署")
    return merged


if __name__ == "__main__":
    main()
