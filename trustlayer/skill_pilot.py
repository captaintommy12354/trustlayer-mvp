"""
技能审查试点（子系统 F：验证）
================================================
对 data/skill_index_latest.json 里的真实 MCP 技能全量跑：
  B 静态审查（skill_review）→ C 信任分（skill_trust）→ D 统一判定（skill_verify）
产出：
  - 控制台统计（审查结果分布 / verdict 分布 / 主要原因分布 / WARN·BLOCK 明细）
  - data/skill_pilot_review.json：逐条审查与验证明细 + 汇总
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
OUT_FILE = os.path.join(DATA, "skill_pilot_review.json")


def load_index(path: str = INDEX_FILE) -> List[Dict]:
    if os.path.exists(path):
        with open(path, encoding="utf-8") as fh:
            return json.load(fh)
    return []


def run_pilot(skills: List[Dict], save: bool = True) -> Dict:
    reviews = review_skills(skills)
    graph, b_prior = build_skill_graph(skills, reviews, [])
    verdicts = verify_skills(skills, graph, b_prior)

    rev_sum = review_summary(reviews)
    ver_sum = verdict_summary(verdicts)

    # 主要原因计数（审查 reasons 按文本归一）
    reason_counts: Dict[str, int] = {}
    for r in reviews:
        for reason in r.get("reasons", []):
            key = reason.split("：")[0]
            reason_counts[key] = reason_counts.get(key, 0) + 1

    flagged = [r for r in reviews if r["result"] in ("WARN", "BLOCK")]
    by_verdict: Dict[str, List[Dict]] = {"ALLOW": [], "REVIEW": [], "BLOCK": []}
    for v in verdicts:
        by_verdict.setdefault(v["verdict"], []).append(v)

    report = {
        "generated_at": __import__("datetime").datetime.now(__import__("datetime").timezone.utc).isoformat(),
        "source_index": os.path.basename(INDEX_FILE),
        "index_total": len(skills),
        "review_summary": rev_sum,
        "verdict_summary": ver_sum,
        "reason_counts": reason_counts,
        "flagged_count": len(flagged),
        "flagged": flagged,
        "samples": {"ALLOW": by_verdict["ALLOW"][:5], "REVIEW": by_verdict["REVIEW"][:3], "BLOCK": by_verdict["BLOCK"][:5]},
        "results": {"reviews": reviews, "verdicts": verdicts},
    }
    if save:
        with open(OUT_FILE, "w", encoding="utf-8") as fh:
            json.dump(report, fh, ensure_ascii=False, indent=1)
    return report


def main():
    skills = load_index()
    if not skills:
        print(f"索引为空：{INDEX_FILE}，请先运行 python -m trustlayer.skill_collector")
        return
    report = run_pilot(skills)
    print("=" * 56)
    print("技能审查试点（子系统 F）")
    print("=" * 56)
    print(f"  样本总数（MCP Registry 最新版）：{report['index_total']}")
    print(f"  审查结果（PASS/WARN/BLOCK）：{report['review_summary']}")
    print(f"  验证判定（ALLOW/REVIEW/BLOCK）：{report['verdict_summary']}")
    print("  原因计数：")
    for k, v in sorted(report["reason_counts"].items(), key=lambda kv: -kv[1]):
        print(f"    - {k}: {v}")
    print(f"  被标记为 WARN/BLOCK 的条目数：{report['flagged_count']}")
    for r in report["flagged"][:30]:
        print(f"    [{r['result']}] {r['name']} ({r['skill_id']}) score={r['risk_score']} reasons={r['reasons']}")
    print(f"  明细已写入：{OUT_FILE}")


if __name__ == "__main__":
    main()
