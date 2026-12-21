"""筛选高价值触达候选 + 生成触达清单"""
import io, sys, os, json
sys.stdout = io.TextIOWrapper(sys.stdout.buffer, encoding="utf-8", errors="replace")
HERE = os.path.dirname(os.path.abspath(__file__))
DATA = os.path.join(HERE, "data")

agents = json.load(open(os.path.join(DATA, "agents.json"), encoding="utf-8"))
selfv = json.load(open(os.path.join(DATA, "self_verification.json"), encoding="utf-8"))

# 用 self_verification 的分，按 agent_id 索引
score_map = {r["agent_id"]: r for r in selfv["results"]}

# 筛选：验证通过 + 有端点 + (x402 或 ENS) + 分>=60
candidates = []
for a in agents:
    aid = a["agent_id"]
    s = score_map.get(aid, {})
    if not s.get("verified"):
        continue
    if not a.get("endpoint"):
        continue
    has_strong = a.get("x402") or a.get("ens")
    if not has_strong:
        continue
    score = s.get("public_baseline", 0)
    if score >= 60:
        candidates.append({
            "agent_id": aid,
            "name": a.get("name", ""),
            "category": a.get("category", ""),
            "x402": a.get("x402", False),
            "ens": a.get("ens", ""),
            "endpoint": a.get("endpoint", ""),
            "score": score,
            "risk_level": s.get("risk_level", ""),
            "evidence": s.get("evidence", []),
        })

# 按分排序
candidates.sort(key=lambda x: -x["score"])

print(f"==== 筛选结果 ====")
print(f"总样本: {len(agents)}")
print(f"高价值候选（验证通过+端点+(x402|ENS)+分>=60）: {len(candidates)}")
print(f"\n==== Top 30 候选（按分排序）====")
for i, c in enumerate(candidates[:30], 1):
    ens = c["ens"] or "无"
    x402 = "✓" if c["x402"] else "✗"
    print(f"{i:>2}. [{c['score']:>5.1f} {c['risk_level']:<6}] {c['name'][:22]:<22} x402={x402} ENS={ens} cat={c['category'][:20]}")

# 存候选清单
out = os.path.join(DATA, "outreach_candidates.json")
with open(out, "w", encoding="utf-8") as f:
    json.dump(candidates, f, ensure_ascii=False, indent=2)
print(f"\n已写入 {out}（{len(candidates)} 个候选）")

# 分类统计
from collections import Counter
cat_count = Counter(c["category"] for c in candidates)
print(f"\n==== 候选类别分布（Top5）====")
for cat, n in cat_count.most_common(5):
    print(f"  {cat}: {n}")
