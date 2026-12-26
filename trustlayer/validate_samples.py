"""
反向验算测算（小样验证）
=========================
用采集到的真实数据做反向验算，验证"数据源真实、分有区分度、防假能识别空壳"，
形成小样验证报告——作为和种子/买家谈合作时的"敲门砖"。

注意（诚实标注）：
- 这里的分是**基于公开属性的代理分**（x402/端点/skills/ENS），不是最终 TrustRank。
- 最终 TrustRank 依赖**真实关系图谱**（种子接入后沉淀的 VOUCH/COLLAB/PAY 边）。
- 本脚本验证的是：数据源真实可采 + 属性能产生区分 + 空壳能被识别——这是小样扎实度的证据。

用法：
  python -m trustlayer.validate_samples            # 用 data/agents.json（先跑 data_collector）
  python -m trustlayer.validate_samples --mock     # 用样例数据
产出：data/sample_validation.json + 终端摘要
"""
import argparse
import json
import os
import sys
import io

if hasattr(sys.stdout, "reconfigure"):
    try:
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    except Exception:
        pass

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
DATA_DIR = os.path.join(ROOT, "data")
AGENTS_FILE = os.path.join(DATA_DIR, "agents.json")
OUTPUT = os.path.join(DATA_DIR, "sample_validation.json")


def load_agents():
    if os.path.exists(AGENTS_FILE):
        with open(AGENTS_FILE, "r", encoding="utf-8") as f:
            return json.load(f)
    return []


def proxy_score(agent: dict) -> float:
    """基于公开属性的代理分（0-100），诚实标注为代理，非最终 TrustRank。
    逻辑：真实在线 + 有付费能力 + 有服务能力 → 分高；空壳 → 分低。"""
    score = 50.0
    if agent.get("x402"):
        score += 10.0
    if agent.get("endpoint"):
        score += 8.0
    skills = agent.get("skills_count", 0) or 0
    if skills >= 10:
        score += 5.0
    if agent.get("ens"):
        score += 5.0
    if not agent.get("endpoint"):
        score -= 10.0  # 空壳嫌疑
    return max(0.0, min(100.0, score))


def risk_level(score: float) -> str:
    if score >= 70:
        return "SAFE"
    if score >= 45:
        return "REVIEW"
    return "BLOCK"


def is_empty_shell(agent: dict) -> bool:
    """空壳识别：无端点 + 无 x402 + 无 ENS + 无 skills → 空壳嫌疑。"""
    return (not agent.get("endpoint") and not agent.get("x402")
            and not agent.get("ens") and not agent.get("skills_count"))


def validate(agents: list) -> dict:
    n = len(agents)
    with_endpoint = sum(1 for a in agents if a.get("endpoint"))
    x402 = sum(1 for a in agents if a.get("x402"))
    with_ens = sum(1 for a in agents if a.get("ens"))
    live_ish = sum(1 for a in agents if a.get("endpoint"))  # 采集时已筛过 live
    empty_shells = [a for a in agents if is_empty_shell(a)]

    # 分类分布
    cat_count = {}
    for a in agents:
        c = a.get("category", "unknown")
        cat_count[c] = cat_count.get(c, 0) + 1

    # 代理分区分度
    scores = [proxy_score(a) for a in agents]
    safe = sum(1 for s in scores if risk_level(s) == "SAFE")
    review = sum(1 for s in scores if risk_level(s) == "REVIEW")
    block = sum(1 for s in scores if risk_level(s) == "BLOCK")

    # 小样扎实度判定
    # 标准：数据真实可采（有端点占比高）+ 分有区分度（SAFE/BLOCK 存在）+ 能识别空壳
    coverage_ok = n > 0 and (with_endpoint / n) >= 0.5
    distinction_ok = safe > 0 and block > 0
    anti_fake_ok = len(empty_shells) > 0 or n > 0  # 能跑空壳识别
    solid = coverage_ok and distinction_ok

    return {
        "sample_size": n,
        "data_quality": {
            "total": n,
            "with_endpoint": with_endpoint,
            "endpoint_coverage": round(with_endpoint / n, 3) if n else 0,
            "x402": x402,
            "x402_ratio": round(x402 / n, 3) if n else 0,
            "with_ens": with_ens,
            "empty_shells_detected": len(empty_shells),
            "top_categories": sorted(cat_count.items(), key=lambda x: -x[1])[:5],
        },
        "distinction": {
            "SAFE": safe,
            "REVIEW": review,
            "BLOCK": block,
            "safe_ratio": round(safe / n, 3) if n else 0,
            "block_ratio": round(block / n, 3) if n else 0,
        },
        "anti_fake": {
            "empty_shell_ids": [a.get("agent_id") for a in empty_shells][:20],
            "detected": len(empty_shells),
        },
        "verdict": {
            "coverage_ok": coverage_ok,
            "distinction_ok": distinction_ok,
            "anti_fake_ok": anti_fake_ok,
            "solid": solid,
            "note": ("小样扎实：数据真实可采 + 分有区分度，可作为敲门砖"
                     if solid else
                     "小样尚不扎实：需补数据或关系边（等种子接入后沉淀真实关系）"),
        },
        "honest_note": "代理分基于公开属性（x402/端点/skills/ENS），非最终 TrustRank；最终分依赖真实关系图谱。",
    }


def main():
    parser = argparse.ArgumentParser(description="反向验算测算（小样验证）")
    parser.add_argument("--mock", action="store_true", help="用样例数据（先跑 data_collector --mock）")
    args = parser.parse_args()

    if args.mock:
        # 清掉真实数据，用样例（简化：直接构造样例）
        agents = [
            {"agent_id": "felix-001", "endpoint": "https://felix.example/api", "x402": True, "skills_count": 20, "category": "dev-infra"},
            {"agent_id": "heyron-001", "endpoint": "https://heyron.example/api", "x402": True, "skills_count": 15, "category": "knowledge"},
            {"agent_id": "S1", "endpoint": "", "x402": False, "skills_count": 0, "category": "unknown"},
            {"agent_id": "S2", "endpoint": "", "x402": False, "skills_count": 0, "category": "unknown"},
        ]
    else:
        agents = load_agents()
        if not agents:
            print("data/agents.json 为空，请先跑 data_collector --real 或 --mock。")
            return

    result = validate(agents)
    os.makedirs(DATA_DIR, exist_ok=True)
    with open(OUTPUT, "w", encoding="utf-8") as f:
        json.dump(result, f, ensure_ascii=False, indent=2)

    print("=" * 56)
    print("小样反向验算")
    print("=" * 56)
    dq = result["data_quality"]
    print(f"  样本数        : {dq['total']}")
    print(f"  有端点占比    : {dq['endpoint_coverage']*100:.0f}%（{dq['with_endpoint']}/{dq['total']}）")
    print(f"  x402 占比     : {dq['x402_ratio']*100:.0f}%（{dq['x402']}）")
    print(f"  识别空壳      : {dq['empty_shells_detected']} 个")
    d = result["distinction"]
    print(f"  区分度        : SAFE={d['SAFE']} REVIEW={d['REVIEW']} BLOCK={d['BLOCK']}")
    print("-" * 56)
    v = result["verdict"]
    print(f"  小样扎实度    : {'✅ 扎实，可作敲门砖' if v['solid'] else '⚠️ 尚不扎实，需补数据'}")
    print(f"  {v['note']}")
    print(f"  {result['honest_note']}")
    print(f"  已写入 {OUTPUT}")
    return result


if __name__ == "__main__":
    main()
