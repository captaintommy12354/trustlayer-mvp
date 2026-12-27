"""
信任关系图谱（数据模型）
========================
整个信任层的地基：用一张有向图记录"谁信任谁 / 谁和谁协作过 / 谁投诉过谁 / 谁付过谁钱"。

关键认知（对应 v7 护城河）：
- 这不是"内容"（帖子/注册量，可爬可刷——Moltbook 150 万 99% 假号就是死因）
- 这是"活关系"：只能往前攒，时间压缩不了；竞品从零起步 = 让所有智能体"重新互相认识一遍"

节点分两类（市场定位见 competitive_landscape.md / market_sizing.md）：
- **卖方节点（被评方）**：常驻 agent / 服务。是"内容"，被调用方查询的对象。
- **买方节点（调用方/caller）**：发起 x402 调用的 agent / 平台 / 人。是"客户"，付费查信用的对象。
  买方节点用 `is_caller=True` 标记，用来单独统计"谁在调用、调用了谁、付费了多少"。

边 = 信任/协作/投诉/支付/查询 事件（每条都带时间戳 + 是否链上签名）
"""
from dataclasses import dataclass, field
from enum import Enum
from typing import Dict, List, Optional


class EdgeType(Enum):
    VOUCH = "vouch"             # 背书：A 信任 B（B 靠谱）
    COLLAB = "collaborate"      # 协作：A 和 B 完成过共同任务（弱信号）
    COMPLAIN = "complaint"      # 投诉：A 投诉 B（负信号，走惩罚，不进信任矩阵）
    PAY = "payment"            # 真实支付流：A 付过 B 钱（权重最高，因为有钱）
    HUMAN_VOUCH = "human_vouch"  # 真人背书：操作者确认 B 背后有真人（最强锚，Sybil 伪装不了）
    QUERY = "query"            # 调用方 A 查询卖方 B 的信任分（买方行为，付费证据）
    FEEDBACK = "feedback"      # 链上客户反馈：ERC-8004 ReputationRegistry NewFeedback（真实钱包 → agent）


@dataclass
class Edge:
    src: str
    dst: str
    type: EdgeType
    weight: float = 1.0
    timestamp: float = 0.0      # demo 里单位=天；生产里=unix 秒
    signed: bool = False        # 是否链上签名验证（防篡改）


@dataclass
class Node:
    nid: str
    is_caller: bool = False     # 买方节点（调用方）标记；False=卖方节点（被评方）
    meta: Dict = field(default_factory=dict)


class TrustGraph:
    """有向信任关系图。边只增不改（append-only），保证历史沉淀不可逆。"""

    def __init__(self):
        self.nodes: List[Node] = []
        self.edges: List[Edge] = []
        self._idx: Dict[str, int] = {}

    # ---- 节点 ----
    def add_node(self, nid: str, is_caller: bool = False, meta: Dict = None):
        if nid not in self._idx:
            self._idx[nid] = len(self.nodes)
            self.nodes.append(Node(nid, is_caller=is_caller, meta=meta or {}))
        else:
            # 已存在节点：若之前标记为买方/卖方，新标记更正时更新
            i = self._idx[nid]
            if is_caller and not self.nodes[i].is_caller:
                self.nodes[i].is_caller = True

    # ---- 边（append-only）----
    def add_edge(self, src, dst, etype, weight=1.0, timestamp=0.0, signed=False,
                 src_is_caller=False, dst_is_caller=False):
        self.add_node(src, is_caller=src_is_caller)
        self.add_node(dst, is_caller=dst_is_caller)
        self.edges.append(Edge(src, dst, etype, weight, timestamp, signed))

    # ---- 查询 ----
    def out_edges(self, nid):
        return [e for e in self.edges if e.src == nid]

    def in_edges(self, nid):
        return [e for e in self.edges if e.dst == nid]

    def edge_count(self):
        return len(self.edges)

    def node_ids(self):
        return [n.nid for n in self.nodes]

    def caller_nodes(self):
        """买方节点（调用方）列表——付费查信用的客户。"""
        return [n.nid for n in self.nodes if n.is_caller]

    def seller_nodes(self):
        """卖方节点（被评方）列表——被查询的内容。"""
        return [n.nid for n in self.nodes if not n.is_caller]

    def caller_call_count(self, caller_id: str):
        """买方调用某卖方的次数（QUERY 边数）——买方活跃度 + 收入信号。"""
        return sum(1 for e in self.out_edges(caller_id) if e.type == EdgeType.QUERY)

    def seller_caller_count(self, seller_id: str):
        """某卖方被多少个不同买方调用过（去重）——卖方接单能力信号。"""
        return len({e.src for e in self.in_edges(seller_id) if e.type == EdgeType.QUERY})

    def agent_pair_relations(self):
        """n 个智能体互背书 = n*(n-1)/2 条关系（100 → 4950）。返回(理论对数, 实际节点数)。"""
        n = len(self.nodes)
        return (n * (n - 1) / 2.0, n)

    def now_days(self):
        """图里最新时间戳（demo 单位=天）。"""
        return max((e.timestamp for e in self.edges), default=0.0)
