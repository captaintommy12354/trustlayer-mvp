"""
防刷假管道（命门——Moltbook 150 万 99% 假账号就是死因）
=======================================================
"不刷假"不是道德口号，是护城河：巨头有数据但 99% 是假的，建不出真信任图；
我们死规则不刷假，一旦信誉建立，竞品刷假=自毁，不刷假=永远赶不上（时间壁垒）。

四组件（全 AI 自动化，<1h/周维护）：
1. Pfand 保证金：雇 agent 押 10% 可退保证金，活干完留签名评价才退 → 刷假要垫真钱，Sybil 不划算
2. 钱包聚类：关联钱包（同资金源/同行为）不算多独立声音
3. 资金源检测：共享资金来源 = 同一人刷多号 → 合并降权
4. 真人背书信号：agent 是否真人操作（最强锚，Sybil 伪装不了真人）
"""
from collections import defaultdict
from typing import Dict, List, Set, Tuple
from .trust_graph import TrustGraph, EdgeType

BOND_RATE = 0.10  # Pfand：10% 可退保证金


def is_real_source(graph: TrustGraph, agent: str) -> bool:
    """是否连到真实源头（真人背书 或 有真实支付流）。Sybil 伪装不了。"""
    return any(e.type in (EdgeType.HUMAN_VOUCH, EdgeType.PAY) for e in graph.in_edges(agent))


def detect_sybil_cliques(graph: TrustGraph, min_size: int = 3) -> List[Set[str]]:
    """
    找"只互相背书、不连到真实源头"的团（简化启发式）。
    生产版替换为 BigQuery 钱包行为分析（高扇出 rater / 新钱包 / 共享资金源）。

    判据：agent 的 全部 out-信任目标 都无真实源头，且它自己也无真实源头 → Sybil 候选。
    再按"共同目标 + 互指"聚成团。
    """
    out_vouch = defaultdict(list)
    for e in graph.edges:
        if e.type == EdgeType.VOUCH:
            out_vouch[e.src].append(e.dst)

    candidates: Set[str] = set()
    for a, targets in out_vouch.items():
        if targets and not is_real_source(graph, a) and \
           all(not is_real_source(graph, t) for t in targets):
            candidates.add(a)

    # 连通聚类（简化：共享 out-目标 即同团）
    cliques: List[Set[str]] = []
    for c in candidates:
        merged = False
        for cl in cliques:
            if any(shared_target(c, m, out_vouch) for m in cl):
                cl.add(c)
                merged = True
                break
        if not merged:
            cliques.append({c})
    return [cl for cl in cliques if len(cl) >= min_size]


def shared_target(a: str, m: str, out_vouch: Dict[str, List[str]]) -> bool:
    """a 和 m 是否互指 / 共享目标（同团信号）。"""
    return (m in out_vouch.get(a, [])) or (a in out_vouch.get(m, [])) or \
        bool(set(out_vouch.get(a, [])) & set(out_vouch.get(m, [])))


def bond_required(service_fee: float) -> float:
    """Pfand：雇 agent 押 10% 可退保证金。刷假要垫真钱 → 不划算。"""
    return round(service_fee * BOND_RATE, 4)


def wallet_cluster(weights: List[Tuple[str, float]],
                   funding_sources: Dict[str, str]) -> Dict[str, float]:
    """
    钱包聚类：共享资金来源/同行为的钱包归为一"独立声音"，不重复计数。
    输入: weights=[(wallet, weight)], funding_sources={wallet: source_id}
    返回: {资金来源: 合并权重}（独立声音 = 不同资金来源）
    """
    by_src = defaultdict(float)
    for w, fw in weights:
        by_src[funding_sources.get(w, w)] += fw
    return dict(by_src)
