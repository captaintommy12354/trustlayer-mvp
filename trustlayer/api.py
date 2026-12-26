"""
对外服务接口（这就是我们卖给智能体/人类的东西）
==============================================
两个调用者，两条变现腿：
- A2A：智能体查智能体（按次 $0.005-$0.01，走 x402 自动扣款，钱包自动付，全程无人工）
- A2H：人类管理者/审计员查智能体（订阅 ¥50-500/月，客单价是 A2A 的 10-100 倍）

x402 语义（模拟）：调用方未付 → 返回 HTTP 402（Payment Required）让它付；
已付 → 返回 200 + 数据。生产里这就是 Coinbase/CDP 的 x402 端点行为。
"""
from typing import Dict, List
from .trust_graph import TrustGraph
from . import trustrank
from .skill_verify import verify_skill


class TrustAPI:
    def __init__(self, graph: TrustGraph, b_prior: List[float], now_days: float):
        self.graph = graph
        self.b_prior = b_prior
        self.now_days = now_days
        self._ledger: List[Dict] = []  # 收费流水（x402 结算记录，也是关系沉淀来源）

    # ---- 核心：查一个 agent 靠不靠谱 ----
    def query(self, agent: str, caller: str = "agent", fee_usd: float = 0.005,
              paid: bool = False) -> Dict:
        """
        查 agent 的 TrustRank。
        caller="agent" → A2A 按次（x402 扣 $fee_usd）
        caller="human" → A2H 订阅（已含在订阅里，不另扣）
        paid=False 时返回 402 提示先付款（模拟 x402）。
        """
        if caller == "agent" and fee_usd > 0 and not paid:
            return {"status": 402, "payment_required": fee_usd,
                    "pay_via": "x402", "hint": "先付 $%.3f 再查" % fee_usd}

        res = trustrank.trust_score(self.graph, agent, self.now_days, self.b_prior)
        res["status"] = 200
        res["caller"] = caller
        res["fee_usd"] = fee_usd if caller == "agent" else 0.0
        res["payment"] = "x402" if caller == "agent" else "subscription"
        # 沉淀：这次查询本身进流水（活数据，竞品搬不走）
        self._ledger.append({"caller": caller, "target": agent,
                             "fee_usd": res["fee_usd"]})
        # 沉淀：买方→卖方的 QUERY 边进图谱（买方维度，append-only）
        # caller="agent" 才是 x402 付费的买方；"human" 走订阅不进 QUERY 边
        if caller == "agent" and paid:
            from .trust_graph import EdgeType
            self.graph.add_edge(caller, agent, EdgeType.QUERY, weight=1.0,
                                timestamp=self.now_days, signed=False,
                                src_is_caller=True)
        return res

    # ---- 人类侧（A2H）：管理者审计一批 agent ----
    def audit(self, agents: List[str]) -> Dict:
        """人类管理者/审计员一次查一批（A2H 高客单价场景）。"""
        rows = [trustrank.trust_score(self.graph, a, self.now_days, self.b_prior)
                for a in agents]
        n_safe = sum(1 for r in rows if r["risk_level"].startswith("SAFE"))
        return {
            "status": 200,
            "audited": len(agents),
            "safe": n_safe,
            "blocked": sum(1 for r in rows if r["risk_level"].startswith("BLOCK")),
            "rows": rows,
            "billing": "subscription（A2H，¥50-500/月/人，已含）",
        }

    # ---- 收费流水（关系沉淀的可查证据）----
    def ledger(self) -> List[Dict]:
        return list(self._ledger)

    def total_revenue(self) -> float:
        return sum(r["fee_usd"] for r in self._ledger)

    # ---- D: 技能验证（审查 B + 信任 C 合并判定）----
    def verify_skill(self, skill: Dict) -> Dict:
        """
        对单个技能做完整验证（审查 + 信任分），返回统一 verdict。
        复用已建立的 graph/b_prior（由外部构建并传入 TrustAPI）。
        """
        graph = getattr(self, "_graph", None)
        b_prior = getattr(self, "_b_prior", None)
        now_days = getattr(self, "now_days", None)
        return verify_skill(skill, graph, b_prior, now_days)

    def set_graph(self, graph: TrustGraph, b_prior: List[float]):
        """外部注入信任图谱与先验向量，供 verify_skill 使用。"""
        self._graph = graph
        self._b_prior = b_prior
