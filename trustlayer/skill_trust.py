"""
技能信任分计算（子系统 C：信任分计算）
================================================
将现有 trustrank.py 的 EigenTrust 引擎从"agent"扩展为"技能"节点，
建立"技能 -> 开发者钱包 -> 使用 agent"三方信任图谱，输出每个技能的
0-100 信任分 + SAFE/REVIEW/UNSAFE 风险等级。

复用现有模块：
- trust_graph.TrustGraph / EdgeType：图结构与边类型
- trustrank.trust_score / trustrank.risk_level：核心计算与分级
- sybil_guard.is_real_source / detect_sybil_cliques：防刷假
"""
import sys
from datetime import datetime, timezone
from typing import Dict, List, Optional, Tuple

if hasattr(sys.stdout, "reconfigure"):
    try:
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    except Exception:
        pass

from .trust_graph import TrustGraph, EdgeType
from . import trustrank


def now_days() -> float:
    """返回当前时间（天），与 trustrank 时间戳单位一致。"""
    return datetime.now(timezone.utc).timestamp() / 86400.0


def build_skill_graph(skills: List[Dict],
                      reviews: List[Dict],
                      erc8004_agents: Optional[List[Dict]] = None) -> Tuple[TrustGraph, List[float]]:
    """
    构建技能信任图谱 + b_prior 先验向量。

    节点类型：
    - skill 节点（被评方，is_caller=False）：skill_id
    - developer 节点（钱包地址，is_caller=False）：wallet 地址
    - agent 节点（使用方，is_caller=True）：agent_id（ERC-8004 注册的 agent）

    边类型：
    - skill -> developer (VOUCH, weight=1.0)：技能归属开发者
    - developer -> skill (COLLAB, weight=0.5)：开发者发布技能（反向，弱信号）
    - agent -> skill (QUERY, weight=0.3)：agent 查询过该技能信任分（付费证据）
    - agent -> developer (PAY, weight=10.0)：agent 付过开发者钱（真实支付流，最高权重）
    - agent -> skill (HUMAN_VOUCH, weight=5.0)：真人背书该技能（最强锚）
    - agent -> skill (COMPLAIN, weight=1.0)：agent 投诉该技能（走惩罚，不进矩阵）

    b_prior：只有连到真实源头（HUMAN_VOUCH 或 PAY）的节点 > 0，Sybil 团无 b 源 -> 分≈0。

    返回 (graph, b_prior)。
    """
    graph = TrustGraph()
    b_prior: List[float] = []
    node_idx: Dict[str, int] = {}

    def _idx(nid: str) -> int:
        if nid not in node_idx:
            node_idx[nid] = len(node_idx)
            b_prior.append(0.0)
        return node_idx[nid]

    # 1. 加入技能节点
    for s in skills:
        sid = s.get("skill_id", "")
        if not sid:
            continue
        graph.add_node(sid, is_caller=False, meta={
            "name": s.get("name", ""),
            "source": s.get("source", ""),
            "risk_level": s.get("risk_level", "UNKNOWN"),
        })
        _idx(sid)

    # 2. 加入开发者钱包节点 + skill->developer 边
    for s in skills:
        sid = s.get("skill_id", "")
        wallet = s.get("wallet", "") or ""
        if not sid or not wallet:
            continue
        graph.add_node(wallet, is_caller=False, meta={"type": "developer_wallet"})
        _idx(wallet)
        graph.add_edge(sid, wallet, EdgeType.VOUCH, weight=1.0, timestamp=now_days(), signed=False)

    # 3. 加入 ERC-8004 agent 节点（买方，is_caller=True）
    agent_ids = set()
    if erc8004_agents:
        for a in erc8004_agents:
            aid = str(a.get("agent_id", ""))
            if not aid:
                continue
            graph.add_node(aid, is_caller=True, meta={
                "chain": a.get("chain", "ethereum"),
                "registered_on_chain": True,
                "source": a.get("source", "chainbase_ethereum_direct"),
            })
            _idx(aid)
            agent_ids.add(aid)

    # 4. b_prior：连到真实源头的节点 > 0
    # 开发者钱包若对应某个已注册 agent（链上身份），给与先验信任
    for s in skills:
        wallet = s.get("wallet", "") or ""
        sid = s.get("skill_id", "")
        if wallet and wallet in node_idx and sid in node_idx:
            # 若该钱包对应已知 ERC-8004 agent，视为真实源头
            if wallet in agent_ids or s.get("registered_on_chain"):
                b_prior[node_idx[wallet]] = 1.0
            # 技能本身若有审查通过记录，也给少量先验
            if sid in node_idx and s.get("risk_level") == "SAFE":
                b_prior[node_idx[sid]] = max(b_prior[node_idx[sid]], 0.5)

    # 5. 加入审查结果作为边（skill 被审查通过/警告/拒绝）
    for r in reviews:
        sid = r.get("skill_id", "")
        result = r.get("result", "UNKNOWN")
        if not sid:
            continue
        if result == "PASS":
            # 审查通过 -> 技能自身自背书（弱正信号）
            graph.add_edge(sid, sid, EdgeType.VOUCH, weight=0.5, timestamp=now_days(), signed=False)
            b_prior[node_idx[sid]] = max(b_prior[node_idx[sid]], 0.3)
        elif result == "BLOCK":
            # 审查拒绝 -> 投诉边（走惩罚）
            # 找一个虚拟审查员节点作为 src
            reviewer = "system_reviewer"
            graph.add_node(reviewer, is_caller=False, meta={"type": "reviewer"})
            _idx(reviewer)
            graph.add_edge(reviewer, sid, EdgeType.COMPLAIN, weight=1.0, timestamp=now_days(), signed=False)

    return graph, b_prior


def compute_skill_trust(graph: TrustGraph, b_prior: List[float],
                        skill_id: str, now_days_val: Optional[float] = None) -> Dict:
    """
    计算单个技能的信任分 + 风险等级 + 理由。
    复用 trustrank.trust_score 主入口。
    """
    if now_days_val is None:
        now_days_val = now_days()

    raw = trustrank.trust_score(graph, skill_id, now_days_val, b_prior)
    # 合并审查结果：若技能有明确审查结果，用审查结果微调
    # （这里 skill_trust 主负责图谱计算，审查结果已体现在 b_prior 和边中）
    return {
        "skill_id": skill_id,
        "trust_rank": raw.get("trust_rank", 0.0),
        "risk_level": raw.get("risk_level", "REVIEW"),
        "evidence_count": raw.get("evidence_count", 0),
        "complaints": raw.get("complaints", 0),
        "confidence": raw.get("confidence", 0.0),
        "reasons": raw.get("reasons", []),
        "computed_at": datetime.now(timezone.utc).isoformat(),
    }


def detect_skill_sybil(graph: TrustGraph) -> List[Dict]:
    """
    检测技能图谱中的 Sybil 团（复用 sybil_guard.detect_sybil_cliques）。
    返回可疑团列表，每条包含成员与疑似原因。
    """
    from . import sybil_guard
    cliques = sybil_guard.detect_sybil_cliques(graph, min_size=3)
    return [
        {"members": sorted(list(c)), "size": len(c),
         "reason": "疑似 Sybil 团：成员间互相背书、不连到真实源头（HUMAN_VOUCH/PAY）"}
        for c in cliques
    ]


def skill_trust_batch(graph: TrustGraph, b_prior: List[float],
                      skill_ids: List[str], now_days_val: Optional[float] = None) -> List[Dict]:
    """批量计算多个技能的信任分。"""
    return [compute_skill_trust(graph, b_prior, sid, now_days_val) for sid in skill_ids]


if __name__ == "__main__":
    # 自测：构造少量样例数据验证流程
    skills = [
        {"skill_id": "mcp:weather1", "name": "Weather Query", "wallet": "0xdev1", "registered_on_chain": True, "source": "test", "risk_level": "SAFE"},
        {"skill_id": "mcp:drainer1", "name": "Wallet Drainer", "wallet": "0xdev2", "registered_on_chain": False, "source": "test", "risk_level": "UNKNOWN"},
        {"skill_id": "mcp:file1", "name": "File Reader", "wallet": "0xdev1", "registered_on_chain": True, "source": "test", "risk_level": "SAFE"},
    ]
    reviews = [
        {"skill_id": "mcp:weather1", "result": "PASS", "risk_score": 10},
        {"skill_id": "mcp:drainer1", "result": "BLOCK", "risk_score": 85},
        {"skill_id": "mcp:file1", "result": "PASS", "risk_score": 5},
    ]
    erc8004 = [
        {"agent_id": "agent_alpha", "chain": "ethereum", "source": "test"},
        {"agent_id": "agent_beta", "chain": "ethereum", "source": "test"},
    ]

    graph, b_prior = build_skill_graph(skills, reviews, erc8004)
    print(f"图谱节点数：{len(graph.nodes)}, 边数：{graph.edge_count()}")
    print(f"b_prior 非零节点：{sum(1 for b in b_prior if b > 0)} / {len(b_prior)}")

    for sid in ["mcp:weather1", "mcp:drainer1", "mcp:file1"]:
        res = compute_skill_trust(graph, b_prior, sid)
        print(f"{sid}: trust_rank={res['trust_rank']}, risk={res['risk_level']}, evidence={res['evidence_count']}")

    sybil = detect_skill_sybil(graph)
    print(f"Sybil 团数：{len(sybil)}")
