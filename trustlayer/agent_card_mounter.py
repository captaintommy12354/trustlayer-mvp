"""
Agent Card 信任查询挂载器
================================
把"信任查询"作为一个 skill，挂载到 agent 的 Agent Card（A2A 标准）。
这样调用方在 A2A 协议里发现 agent 时，自动看到"信任查询"入口（协议级被动发现）。

输入：候选 agent 的 endpoint（含 .well-known/agent-card.json 的）
产出：data/agent_card_enhanced/<agent_id>_agent_card.json
     —— 原始 Agent Card + 新增 trust_query skill + 我们的查询端点

用法：python -m trustlayer.agent_card_mounter [--all]
"""
import io, sys, os, json, argparse, urllib.request
if hasattr(sys.stdout, "reconfigure"):
    try:
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    except Exception:
        pass

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
DATA = os.path.join(ROOT, "data")
CARDS_DIR = os.path.join(DATA, "agent_card_enhanced")

TRUST_QUERY_SKILL = {
    "id": "trust_query",
    "name": "Trust Query",
    "description": (
        "Query the TRUST trust layer for this agent's TrustRank score "
        "(0-100) + reasoning (vouches, real collaboration edges, complaint rate, "
        "human vouch). Paid query via x402 (USDC on Base, $0.005). "
        "First 30 queries free. Endpoint: https://trust-x402-backend.yiwo2025.workers.dev/query"
    ),
    "tags": ["trust", "trust_rank", "x402", "verification", "a2a"]
}

TRUST_QUERY_ENDPOINT = "https://trust-x402-backend.yiwo2025.workers.dev/query"


def fetch_json(url, timeout=10):
    try:
        req = urllib.request.Request(url, headers={"User-Agent": "trust-agent-card-mounter/1.0"})
        with urllib.request.urlopen(req, timeout=timeout) as r:
            return r.getcode(), json.loads(r.read().decode("utf-8"))
    except Exception as e:
        return None, str(e)


def derive_agent_card_url(endpoint):
    """从 endpoint 推导 Agent Card 的 .well-known URL"""
    if not endpoint:
        return None
    ep = endpoint.rstrip("/")
    # 已是 agent-card / agent.json
    if "agent-card" in ep.lower() or "agent.json" in ep.lower():
        return ep
    # 从 endpoint 的域名推导 .well-known
    # 取 scheme://host
    import re
    m = re.match(r"(https?://[^/]+)", ep)
    if m:
        host = m.group(1)
        return f"{host}/.well-known/agent-card.json"
    return None


def enhance_card(card, agent_id, name):
    """给原始 Agent Card 注入 trust_query skill"""
    if not isinstance(card, dict):
        return None, "card not dict"
    skills = card.get("skills", [])
    if not isinstance(skills, list):
        skills = []
        card["skills"] = skills
    # 去重：已有 trust_query 不重复加
    existing_ids = {s.get("id") for s in skills if isinstance(s, dict)}
    if "trust_query" not in existing_ids:
        skills.append(TRUST_QUERY_SKILL)
    # 标记信任查询入口
    card["_trust_layer"] = {
        "query_endpoint": TRUST_QUERY_ENDPOINT,
        "agent_id": agent_id,
        "name": name,
        "note": "由 TRUST 信任层挂载的信任查询 skill（协议级被动发现）",
    }
    return card, "ok"


def main():
    parser = argparse.ArgumentParser(description="Agent Card 信任查询挂载器")
    parser.add_argument("--agent", help="指定 agent_id（用 data/agents.json 里的）")
    parser.add_argument("--all", action="store_true", help="挂载所有有 endpoint 的候选")
    args = parser.parse_args()

    os.makedirs(CARDS_DIR, exist_ok=True)
    agents = json.load(open(os.path.join(DATA, "agents.json"), encoding="utf-8"))
    if args.agent:
        agents = [a for a in agents if a["agent_id"] == args.agent]

    mounted, skipped, failed = [], [], []
    for a in agents:
        aid = a["agent_id"]
        ep = a.get("endpoint", "")
        if not ep:
            skipped.append((aid, "无 endpoint"))
            continue
        ac_url = derive_agent_card_url(ep)
        if not ac_url:
            skipped.append((aid, "无法推导 agent card url"))
            continue
        code, card = fetch_json(ac_url)
        if code != 200 or not isinstance(card, dict):
            failed.append((aid, ac_url, f"获取失败: {card}"))
            continue
        enhanced, status = enhance_card(card, aid, a.get("name", ""))
        if status != "ok":
            failed.append((aid, ac_url, f"增强失败: {status}"))
            continue
        out = os.path.join(CARDS_DIR, f"{aid}_agent_card.json")
        with open(out, "w", encoding="utf-8") as fh:
            json.dump(enhanced, fh, ensure_ascii=False, indent=2)
        mounted.append((aid, a.get("name", ""), ac_url, out))

    print("=" * 56)
    print("Agent Card 信任查询挂载器")
    print("=" * 56)
    print(f"挂载成功: {len(mounted)}")
    for aid, name, url, out in mounted:
        print(f"  ✅ {name[:20]:<20} {url}")
    print(f"\n跳过: {len(skipped)}")
    for aid, why in skipped[:10]:
        print(f"  - {aid}: {why}")
    print(f"\n失败: {len(failed)}")
    for aid, url, why in failed[:10]:
        print(f"  - {aid}: {why}")
    print(f"\n产物目录: {CARDS_DIR}")
    print("信任查询 skill 已注入 skills[]，调用方发现 agent 时自动可见")


if __name__ == "__main__":
    main()
