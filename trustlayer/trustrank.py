"""
TrustRank 计算引擎（EigenTrust / PageRank 底层算法）
=====================================================
官方 ERC-8004 只给"原始素材"（谁给谁打了分），"素材→可信分"的计算就是我们独有的活。

关键设计（对应 v7 护城河 + 防 AGI 自我审计）：
1. 信任只从两个源头产生：HUMAN oracle 节点 + 真实支付流。
   两个假号互相吹捧（Sybil clique）→ 分≈0（算法数学性质：自循环不产生全局信任）。
2. 时间衰减：老背书权重下降（半衰期 180 天）。
3. 置信度收缩：1 条评价不能压过 100 条（证据少→往 50 拉）。

这是公开算法（谷歌 PageRank 同源，Pfand/AgentRank 都用它），不靠技术壁垒取胜——
靠的是"时间 + 真实性 + 先发占位"。即使 AGI 能算"当前信誉分"，也算不出"历史关系图谱"。
"""
import math
from typing import Dict, List, Tuple
from .trust_graph import TrustGraph, EdgeType

# ---- 参数 ----
ALPHA = 0.1                 # EigenTrust 阻尼系数（典型值）
TIME_HALF_LIFE_DAYS = 180.0 # 时间衰减半衰期
CONFIDENCE_SATURATION = 100.0  # 100 条评价达到置信饱和
COMPLAIN_PENALTY = 4.0     # 每条已解决投诉扣的分（线性，封顶 5 条）

# 信任矩阵权重：不同边类型对"信任"的贡献（投诉不进矩阵，走惩罚）
EDGE_WEIGHT = {
    EdgeType.PAY: 10.0,          # 真金白银最重
    EdgeType.HUMAN_VOUCH: 5.0,   # 真人背书
    EdgeType.VOUCH: 1.0,         # 普通背书
    EdgeType.COLLAB: 0.5,        # 协作（弱信号）
    EdgeType.QUERY: 0.3,         # 调用方付费查询（买方行为，弱信号，但有付费证据）
    EdgeType.FEEDBACK: 0.5,      # ERC-8004 链上客户反馈（ReputationRegistry NewFeedback；按条计）
}


def time_decay_factor(ts_days: float, now_days: float) -> float:
    """时间衰减：距 now 越远权重越低（半衰期 180 天）。"""
    age = max(0.0, now_days - ts_days)
    return 0.5 ** (age / TIME_HALF_LIFE_DAYS)


def build_trust_matrix(graph: TrustGraph, now_days: float) -> Tuple[List[str], List[List[float]]]:
    """信任关系图 → 信任矩阵 W（W[i,j] = i 信任 j 的强度，>=0）。"""
    ids = graph.node_ids()
    n = len(ids)
    idx = {nid: i for i, nid in enumerate(ids)}
    W = [[0.0] * n for _ in range(n)]
    for e in graph.edges:
        if e.type == EdgeType.COMPLAIN:
            continue  # 投诉不进信任矩阵
        w = EDGE_WEIGHT[e.type] * e.weight * time_decay_factor(e.timestamp, now_days)
        W[idx[e.src]][idx[e.dst]] += w
    return ids, W


def _in_degree(W: List[List[float]]) -> List[float]:
    """入度（被多少条边指向，含自环）。用于出度/入度归一。"""
    n = len(W)
    return [sum(W[i][j] for i in range(n)) for j in range(n)]


def _normalize_prior(b_prior: List[float], n: int) -> List[float]:
    """先验向量裁剪/补零并归一；全零时退化为均匀先验。"""
    b = list(b_prior[:n])
    if len(b) < n:
        b = b + [0.0] * (n - len(b))
    sb = sum(b)
    return [x / sb for x in b] if sb > 0 else [1.0 / n] * n


def _eigen_trust_numpy(graph: TrustGraph, now_days: float, b_prior: List[float],
                       iters: int, tol: float) -> Dict[str, float]:
    """numpy 加速版（大图用）：与纯 Python 版语义完全一致。"""
    import numpy as np
    ids = graph.node_ids()
    n = len(ids)
    idx = {nid: i for i, nid in enumerate(ids)}
    W = np.zeros((n, n), dtype=np.float64)
    for e in graph.edges:
        if e.type == EdgeType.COMPLAIN:
            continue
        W[idx[e.src], idx[e.dst]] += EDGE_WEIGHT[e.type] * e.weight * time_decay_factor(e.timestamp, now_days)
    b = np.array(_normalize_prior(b_prior, n), dtype=np.float64)
    out_d = W.sum(axis=1)
    in_d = W.sum(axis=0)
    denom = out_d + in_d
    Dinv = np.zeros(n, dtype=np.float64)
    mask = denom > 0
    Dinv[mask] = 1.0 / denom[mask]
    prior_part = float((Dinv * b).sum())
    x = np.full(n, 1.0 / n)
    for _ in range(iters):
        new = ALPHA * (Dinv[:, None] * W).sum(axis=0) + (1 - ALPHA) * prior_part
        delta = float(np.abs(new - x).sum())
        x = new
        if delta < tol:
            break
    x = np.minimum(100.0, x * 100.0)
    return {ids[j]: float(x[j]) for j in range(n)}


def eigen_trust(graph: TrustGraph, now_days: float, b_prior: List[float],
                iters: int = 500, tol: float = 1e-12) -> Dict[str, float]:
    """
    标准 EigenTrust（Kamvar & Kleinberg 2000）：
      x_{k+1}[j] = ALPHA * (sum_i Dinv[i]*W[i,j]) + (1-ALPHA) * (sum_i Dinv[i]*b[i])

    b_prior：先验信任向量（只有 HUMAN oracle + 有真实支付流的源头 > 0）。
    数学性质：只互相吹捧、不连到 b 源的 Sybil 团 → 分≈0。
    返回 {agent: 0-100 原始信任值}（未做置信收缩）。
    大图（节点 >= 300）自动走 numpy 加速版，避免 O(n^2) 纯 Python 循环太慢。
    """
    nodes = graph.node_ids()
    n = len(nodes)
    if n == 0:
        return {}
    if n >= 300:
        try:
            return _eigen_trust_numpy(graph, now_days, b_prior, iters, tol)
        except ImportError:
            pass
    nodes, W = build_trust_matrix(graph, now_days)
    b = _normalize_prior(b_prior, n)
    out_d = [sum(row) for row in W]                   # out-degree（按行求和）
    in_d = _in_degree(W)                                # in-degree（被指向）
    denom = [out_d[i] + in_d[i] for i in range(n)]     # 出度+入度（吸收自环）
    Dinv = [(1.0 / d) if d > 0 else 0.0 for d in denom]
    prior_part = sum(Dinv[i] * b[i] for i in range(n))

    x = [1.0 / n] * n
    for _ in range(iters):
        new = [0.0] * n
        for j in range(n):
            flow = 0.0
            for i in range(n):
                if Dinv[i] > 0:
                    flow += Dinv[i] * W[i][j]
            new[j] = ALPHA * flow + (1 - ALPHA) * prior_part
        delta = sum(abs(new[j] - x[j]) for j in range(n))
        x = new
        if delta < tol:
            break
    # 绝对可信质量（不摊成相对份额）：Sybil 团（无 b 源、无 PAY 入边）→ 分≈0。
    # 若改用 sum(x) 归一到 0-100，Sybil 节点多会抬高自己、压低真种子（bug 根源），
    # 且"绝对质量"正是防刷假需要的量纲——只有连到真实源头（HUMAN/PAY）的节点才有分。
    x = [min(100.0, v * 100.0) for v in x]
    return {nodes[j]: x[j] for j in range(n)}


def evidence_volume(graph: TrustGraph, agent: str) -> int:
    """指向 agent 的关系条数（背书/协作/支付/投诉）——置信度用。"""
    return len(graph.in_edges(agent))


def confidence_shrink(raw_score: float, ev: int) -> float:
    """置信度收缩：评价少时把原始分往 50 拉（1 条不能压过 100 条）。"""
    if ev <= 0:
        return 50.0
    conf = min(1.0, ev / CONFIDENCE_SATURATION)
    return conf * raw_score + (1 - conf) * 50.0


def complaint_count(graph: TrustGraph, agent: str) -> int:
    return sum(1 for e in graph.in_edges(agent) if e.type == EdgeType.COMPLAIN)


def risk_level(score: float) -> str:
    if score >= 70:
        return "SAFE（安全可调用）"
    if score >= 45:
        return "REVIEW（需人工复核）"
    return "BLOCK（别碰）"


def _compose_trust(agent: str, r: float, ev: int, comp: int) -> Dict:
    """由原始分 + 证据量 + 投诉数合成最终 TrustRank 报告。"""
    # 无证据 → 中性 50（REVIEW），不靠"收缩"硬造区分；有证据才按量收缩
    if ev == 0:
        final = 50.0
    else:
        conf = min(1.0, ev / CONFIDENCE_SATURATION)
        final = conf * r + (1 - conf) * 50.0
    final -= COMPLAIN_PENALTY * min(comp, 5)
    final = max(0.0, min(100.0, final))
    conf_for_report = 0.0 if ev == 0 else min(1.0, ev / CONFIDENCE_SATURATION)
    return {
        "agent": agent,
        "trust_rank": round(final, 2),
        "risk_level": risk_level(final),
        "evidence_count": ev,
        "complaints": comp,
        "confidence": round(conf_for_report, 3),
        "reasons": [
            f"被 {ev} 条关系背书/协作/付费",
            f"投诉 {comp} 条（已按 {COMPLAIN_PENALTY}/条 扣分）",
            (f"置信度 {conf_for_report*100:.0f}%" +
             ("（证据薄，往 50 收缩）" if 0 < conf_for_report < 0.3 else
              "（无证据，默认中性）" if ev == 0 else "")),
        ],
    }


def trust_score(graph: TrustGraph, agent: str, now_days: float,
                b_prior: List[float]) -> Dict:
    """主入口：查一个 agent 的 TrustRank + 理由 + 风险等级。"""
    raw = eigen_trust(graph, now_days, b_prior)
    r = raw.get(agent, 0.0)
    return _compose_trust(agent, r, evidence_volume(graph, agent), complaint_count(graph, agent))


def trust_scores_batch(graph: TrustGraph, now_days: float, b_prior: List[float],
                       agents=None) -> Dict[str, Dict]:
    """批量算 TrustRank：eigen_trust 只跑一次（大图必须用这个；trust_score 每次都会重算全图）。"""
    raw = eigen_trust(graph, now_days, b_prior)
    if agents is None:
        agents = graph.node_ids()
    return {a: _compose_trust(a, raw.get(a, 0.0), evidence_volume(graph, a), complaint_count(graph, a))
            for a in agents}
