"""
自验证 + 公开数据算分（征信模式）
=================================
不依赖种子同意，双破局：
1. 自验证：我们作为真人 oracle，对采集的 agent 做真实性检查，通过的加 HUMAN_VOUCH 边
   （图谱从 0 边变成有锚点，不需要任何人配合）
2. 公开数据算分：用公开属性 + 自验证结果算 TrustRank，卖方不接入也有分
   （被评不需要同意，接入是优化——征信模式）

数据来源：data/agents.json（711 个已采集真实服务）
用法：python -m trustlayer.self_verify
产出：data/self_verification.json + 终端摘要
"""
import io, sys, os, json
if hasattr(sys.stdout, "reconfigure"):
    try:
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    except Exception:
        pass

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
DATA_DIR = os.path.join(ROOT, "data")
AGENTS_FILE = os.path.join(DATA_DIR, "agents.json")
OUTPUT = os.path.join(DATA_DIR, "self_verification.json")

from .trust_graph import TrustGraph, EdgeType
from .trustrank import trust_score


def load_agents():
    if os.path.exists(AGENTS_FILE):
        with open(AGENTS_FILE, "r", encoding="utf-8") as f:
            return json.load(f)
    return []


def verify_agent(agent: dict):
    """真实性自验证：基于公开可复核的证据。返回 (verified, evidence)。

    验证通过 = 有服务端点 + 至少一项其他真实信号（x402/ENS/服务描述/技能）。
    空壳（无端点）不通过。
    """
    evidence = []
    has_endpoint = bool(agent.get("endpoint"))
    has_x402 = bool(agent.get("x402"))
    has_ens = bool(agent.get("ens"))
    has_meta = bool(agent.get("metadata"))
    skills = agent.get("skills_count", 0) or 0

    if has_endpoint:
        evidence.append("有服务端点")
    if has_x402:
        evidence.append("支持x402支付")
    if has_ens:
        evidence.append("有ENS链上身份")
    if has_meta:
        evidence.append("有服务描述")
    if skills:
        evidence.append(f"{skills}个技能")

    if has_endpoint and (has_x402 or has_ens or has_meta or skills):
        return True, evidence
    return False, evidence


def build_graph(agents):
    """构建自验证图谱：HUMAN oracle → 验证通过的 agent 加 HUMAN_VOUCH。"""
    g = TrustGraph()
    g.add_node("HUMAN")
    verified = []
    not_verified = []
    for a in agents:
        ok, ev = verify_agent(a)
        aid = a["agent_id"]
        if ok:
            g.add_edge("HUMAN", aid, EdgeType.HUMAN_VOUCH, weight=2.0, timestamp=1.0)
            verified.append((aid, a, ev))
        else:
            not_verified.append((aid, a, ev))
    return g, verified, not_verified


def public_baseline_score(agent: dict, verified: bool) -> float:
    """公开数据基线分（征信模式）：透明复合分，不依赖 EigenTrust。

    逻辑：
    - 未验证 → 低分（空壳嫌疑，BLOCK 区间）
    - 验证通过 → 50 基准 + 公开证据强度梯度
      x402（真实支付能力）/ ENS（链上身份）/ 技能数 / 服务描述 / 端点
    - 这是"被评不需要同意"的基线，关系图谱分（买方活动）进来后再增强
    """
    if not verified:
        return 30.0
    score = 50.0                      # 验证通过基准
    if agent.get("x402"):
        score += 10.0                 # 真实支付能力（最强公开信号）
    if agent.get("ens"):
        score += 8.0                  # 链上身份
    skills = agent.get("skills_count", 0) or 0
    if skills >= 20:
        score += 8.0
    elif skills >= 10:
        score += 5.0
    elif skills >= 1:
        score += 2.0
    if agent.get("metadata"):
        score += 4.0
    if agent.get("endpoint"):
        score += 5.0
    return max(0.0, min(100.0, score))


def public_trust_rank(agents):
    """公开数据算分：不依赖种子同意，卖方不接入也有分。

    用透明复合基线分（验证状态+公开证据强度），关系图谱分待买方活动进来后增强。
    """
    g, verified, not_verified = build_graph(agents)   # 图谱锚点（HUMAN_VOUCH，供后续增强）
    ids = g.node_ids()
    b_prior = [0.0] * len(ids)
    b_prior[ids.index("HUMAN")] = 10.0
    now = 1.0

    results = []
    for aid, a, ev in verified:
        score = public_baseline_score(a, True)
        r = trust_score(g, aid, now, b_prior)         # 关系图谱分（当前为锚点级，待增强）
        results.append({
            "agent_id": aid, "name": a.get("name", ""), "verified": True,
            "evidence": ev,
            "public_baseline": round(score, 1),       # 公开数据基线分（征信模式主分）
            "graph_score": r["trust_rank"],           # 关系图谱分（待买方活动增强）
            "risk_level": risk_level_from(score),
            "confidence": r["confidence"],
        })
    for aid, a, ev in not_verified:
        score = public_baseline_score(a, False)
        r = trust_score(g, aid, now, b_prior)
        results.append({
            "agent_id": aid, "name": a.get("name", ""), "verified": False,
            "evidence": ev,
            "public_baseline": round(score, 1),
            "graph_score": r["trust_rank"],
            "risk_level": risk_level_from(score),
            "confidence": r["confidence"],
        })
    return results, g, verified, not_verified


def risk_level_from(score: float) -> str:
    """根据基线分给风险等级。"""
    if score >= 70:
        return "SAFE"
    if score >= 45:
        return "REVIEW"
    return "BLOCK"


def main():
    agents = load_agents()
    if not agents:
        print("data/agents.json 为空，请先跑：python -m trustlayer.data_collector --real")
        return

    results, g, verified, not_verified = public_trust_rank(agents)
    n = len(agents)
    nv = len(verified)

    safe = sum(1 for r in results if r["risk_level"] == "SAFE")
    review = sum(1 for r in results if r["risk_level"] == "REVIEW")
    block = sum(1 for r in results if r["risk_level"] == "BLOCK")

    print("=" * 56)
    print("自验证 + 公开数据算分（征信模式）")
    print("=" * 56)
    print(f"  样本数      : {n}")
    print(f"  自验证通过  : {nv}（加 HUMAN_VOUCH，图谱锚点）")
    print(f"  未通过      : {n - nv}（空壳/证据不足，不背书）")
    print(f"  图谱边数    : {g.edge_count()}（HUMAN_VOUCH，不依赖种子）")
    print(f"  区分度      : SAFE={safe} REVIEW={review} BLOCK={block}")
    print("-" * 56)
    verified_sorted = sorted([r for r in results if r["verified"]],
                            key=lambda x: -x["public_baseline"])
    print("  自验证通过 · Top10 高分（公开数据基线分）：")
    for r in verified_sorted[:10]:
        ev = "、".join(r["evidence"])
        print(f"    {r['name'][:18]:<18} 分={r['public_baseline']:>5.1f} {r['risk_level']:<6} [{ev}]")
    print("-" * 56)
    distinct = safe > 0 and block > 0
    print(f"  区分度      : {'✅ 有区分（验证+公开证据强度梯度）' if distinct else '⚠️ 区分度不足'}")
    print(f"  模式        : 卖方不接入也有分（征信模式），接入是优化")
    print(f"  诚实标注    : 基线分=公开属性+自验证；关系图谱分待买方真实 PAY/QUERY 数据增强")

    with open(OUTPUT, "w", encoding="utf-8") as f:
        json.dump({
            "sample_size": n, "verified": nv, "not_verified": n - nv,
            "edge_count": g.edge_count(),
            "distinction": {"SAFE": safe, "REVIEW": review, "BLOCK": block},
            "has_distinction": distinct,
            "results": results,
        }, f, ensure_ascii=False, indent=2)
    print(f"  已写入 {OUTPUT}")
    return results


if __name__ == "__main__":
    main()
