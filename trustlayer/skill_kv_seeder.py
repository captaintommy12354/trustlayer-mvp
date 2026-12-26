"""
技能 KV 灌入脚本（子系统 D：验证与对外 API）
================================================
把已采集的技能索引（skill_index_latest.json）经过 B 审查 + C 信任分 + D 合并判定，
生成一段紧凑 JSON 写入 data/skill_kv_latest.json，灌入 Cloudflare KV 的 `skill_all` 键，
供 Worker 只读查询（/api/skill/search、/api/skill/verify、/api/skill/<id>）。

KV key：skill_all（单条，全部技能；当前 300 条 ≈ 数十 KB，远小于 25MB 上限）
灌入语法（wrangler 4.176.0，从 worker/ 目录执行）：
  wrangler kv key put skill_all --path ../data/skill_kv_latest.json --namespace-id 78f91701eef84fe986bce0dac0b85bf0 --remote
"""
import sys
import os
import json
from typing import Dict, List

if hasattr(sys.stdout, "reconfigure"):
    try:
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    except Exception:
        pass

from .skill_review import review_skills, summary as review_summary
from .skill_trust import build_skill_graph
from .skill_verify import verify_skills, verdict_summary

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
DATA = os.path.join(ROOT, "data")
INDEX_FILE = os.path.join(DATA, "skill_index_latest.json")
OUT_FILE = os.path.join(DATA, "skill_kv_latest.json")
KV_LIMIT_MB = 25


def load_index() -> List[Dict]:
    if os.path.exists(INDEX_FILE):
        try:
            with open(INDEX_FILE, encoding="utf-8") as fh:
                return json.load(fh)
        except Exception:
            pass
    return []


def build_kv_records(skills: List[Dict]) -> List[Dict]:
    """跑 B 审查 → C 信任分 → D 合并判定，产出 KV 记录（保留技能元数据 + 验证结论）。"""
    reviews = review_skills(skills)
    graph, b_prior = build_skill_graph(skills, reviews, [])
    verdicts = verify_skills(skills, graph, b_prior)
    by_id = {v["skill_id"]: v for v in verdicts}

    records: List[Dict] = []
    for s in skills:
        sid = s.get("skill_id", "")
        v = by_id.get(sid)
        if not v:
            continue
        rec = {
            "skill_id": sid,
            "name": v.get("name") or s.get("name", ""),
            "server_name": s.get("server_name", ""),
            "publisher": s.get("publisher", ""),
            "description": s.get("description", ""),
            "version": s.get("version", ""),
            "website_url": s.get("website_url", ""),
            "repository": s.get("repository", ""),
            "endpoints": s.get("endpoints", []),
            "packages": s.get("packages", []),
            "verdict": v.get("verdict", "REVIEW"),
            "risk_level": v.get("risk_level", "REVIEW"),
            "review": v.get("review"),
            "trust": v.get("trust"),
            "reasons": v.get("reasons", []),
            "source": s.get("source", ""),
            "wallet": s.get("wallet", ""),
            "wallet_source": s.get("wallet_source", "not_available"),
            "linked_agents": s.get("linked_agents", []),
            "registered_on_chain": s.get("registered_on_chain", False),
            "collected_at": s.get("collected_at", ""),
        }
        records.append(rec)
    return records


def main():
    skills = load_index()
    if not skills:
        print("  [skill_kv] skill_index_latest.json 为空，先运行 python -m trustlayer.skill_collector")
        return

    records = build_kv_records(skills)
    value = json.dumps(records, ensure_ascii=False, separators=(",", ":"))
    with open(OUT_FILE, "w", encoding="utf-8") as fh:
        fh.write(value)
    kv_bytes = os.path.getsize(OUT_FILE)
    kv_ok = kv_bytes < KV_LIMIT_MB * 1024 * 1024

    reviews = [r for r in (x.get("review") for x in records) if r]
    ver_sum = verdict_summary([{"verdict": x["verdict"]} for x in records])

    print("=" * 56)
    print("技能 KV 灌入（子系统 D）")
    print("=" * 56)
    print(f"  技能条目：{len(records)}")
    print(f"  审查分布：{review_summary(reviews)}")
    print(f"  判定分布：{ver_sum}")
    print(f"  KV 值文件：{OUT_FILE}（{kv_bytes/1024:.1f}KB）" + (" ✓ 在 25MB 限内" if kv_ok else " ✗ 超 25MB，需分片灌入"))
    if kv_ok:
        print("  灌入 KV（单条，全部技能）：")
        print(f'    wrangler kv key put skill_all --path "{OUT_FILE}" --namespace-id 78f91701eef84fe986bce0dac0b85bf0 --remote')
    print("  Worker 读取键：TRUST_DIRECTORY_KV → skill_all")


if __name__ == "__main__":
    main()
