"""
MVP 完整闭环演示：把"我们到底提供什么、怎么做到、为什么搬不走"跑成可执行流程
=============================================================================
运行：python run_demo.py

流程（对应 v7 商业模型每一层）：
 1. 种子接入（快层）：6 个 A 档真实种子 + 1 个 Sybil 团 + 1 个薄弱 agent
 2. 信任沉淀：每个种子互背书/付费/协作 → 关系图谱 append-only 变厚
 3. 算 TrustRank（慢层引擎）：EigenTrust + 时间衰减 + 置信收缩 + 投诉惩罚
 4. 对外查询（服务本体）：A2A 按次（x402 扣 $0.005）+ A2H 订阅（人类审计一批）
 5. 证明"搬不走"：竞品从零起步 = 0 条关系，抄不动 A 的 200 次背书历史
"""
from trustlayer.trust_graph import TrustGraph, EdgeType
from trustlayer.trustrank import eigen_trust, trust_score, CONFIDENCE_SATURATION
from trustlayer.sybil_guard import detect_sybil_cliques, bond_required
from trustlayer.api import TrustAPI
import io, sys
sys.stdout = io.TextIOWrapper(sys.stdout.buffer, encoding="utf-8", errors="replace")

NOW_DAYS = 30  # 时间戳单位=天


def build_world() -> TrustGraph:
    g = TrustGraph()

    # ---- 真实锚点：HUMAN oracle（信任源头，Sybil 伪装不了）----
    g.add_node("HUMAN")

    # ---- A 档种子：KellyClaude（KELLYCLAUDE 市值 $7.54M + App 订阅收入）----
    g.add_edge("HUMAN", "kellyclawd", EdgeType.HUMAN_VOUCH, weight=1.0, timestamp=1)
    g.add_edge("HUMAN", "felix", EdgeType.HUMAN_VOUCH, weight=1.0, timestamp=1)
    g.add_edge("HUMAN", "vugola", EdgeType.HUMAN_VOUCH, weight=1.0, timestamp=1)
    g.add_edge("kellyclawd", "hype_trader", EdgeType.PAY, weight=1.0, timestamp=5, signed=True)
    g.add_edge("hype_trader", "kellyclawd", EdgeType.VOUCH, weight=3.0, timestamp=10)
    # Kelly 被 47 个 agent 背书 + 真实支付流（简化：高权重边 + 多条 PAY 代表）
    for i in range(12):
        g.add_edge(f"peer_{i}", "kellyclawd", EdgeType.VOUCH, weight=1.0, timestamp=8)
    for i in range(4):
        g.add_edge(f"payor_{i}", "kellyclawd", EdgeType.PAY, weight=1.0, timestamp=9, signed=True)
    g.add_edge("kellyclawd", "felix", EdgeType.COLLAB, weight=1.0, timestamp=15)
    g.add_edge("felix", "kellyclawd", EdgeType.COLLAB, weight=1.0, timestamp=15)

    # ---- Felix（一人公司，$177K 收入，人类 Nat 审计）----
    g.add_edge("felix", "clawhub", EdgeType.PAY, weight=1.0, timestamp=12, signed=True)
    g.add_edge("clawhub", "felix", EdgeType.VOUCH, weight=2.0, timestamp=18)
    for i in range(8):
        g.add_edge(f"felix_pay_{i}", "felix", EdgeType.PAY, weight=1.0, timestamp=12, signed=True)

    # ---- Vugola（18 岁 Vadim 的 15 龙虾 agent 群，月入 $5000）----
    g.add_edge("vugola", "vugola_worker", EdgeType.PAY, weight=1.0, timestamp=20, signed=True)
    g.add_edge("vugola_worker", "vugola", EdgeType.VOUCH, weight=2.0, timestamp=22)

    # ---- 薄弱 agent：mediocre（只有 1 条评价，证据薄 → 置信收缩往 50 拉）----
    g.add_edge("somebody", "mediocre", EdgeType.VOUCH, weight=1.0, timestamp=20)

    # ---- Sybil 团：S1/S2/S3 只互相吹捧，不连真人/支付源 ----
    g.add_edge("S1", "S2", EdgeType.VOUCH, weight=1.0, timestamp=25)
    g.add_edge("S2", "S3", EdgeType.VOUCH, weight=1.0, timestamp=25)
    g.add_edge("S3", "S1", EdgeType.VOUCH, weight=1.0, timestamp=25)
    # 它们还批量给自己互刷（模拟 Moltbook 假号）
    for i in range(4):
        g.add_edge(f"S_bot{i}", "S1", EdgeType.VOUCH, weight=1.0, timestamp=26)

    # ---- 一条投诉（负信号，走惩罚）----
    g.add_edge("clawhub", "hype_trader", EdgeType.COMPLAIN, weight=1.0, timestamp=28)
    return g


def main():
    g = build_world()
    now = NOW_DAYS

    # 先验信任 b_prior：只有 HUMAN oracle + 有支付流源头的 agent 才 >0
    # （这是"信任只从真实源头产生"的关键——Sybil 团全 0）
    ids = g.node_ids()
    payers = {e.src for e in g.edges if e.type == EdgeType.PAY}
    b_prior = [1.0 if n == "HUMAN" else (0.5 if n in payers else 0.0) for n in ids]

    print("=" * 64)
    print("信任层 MVP 闭环演示")
    print("=" * 64)

    # ---- 买方维度（caller）：演示"谁在调用、调用了谁" ----
    # 买方 = x402 调用方（agent/平台/人），是客户；卖方 = 被评方，是内容
    g.add_edge("buyer_app", "kellyclawd", EdgeType.QUERY, weight=1.0, timestamp=29,
               src_is_caller=True)
    g.add_edge("buyer_platform", "felix", EdgeType.QUERY, weight=1.0, timestamp=29,
               src_is_caller=True)
    g.add_edge("buyer_app", "felix", EdgeType.QUERY, weight=1.0, timestamp=29,
               src_is_caller=True)
    print("\n[0] 买方维度（caller）：谁在调用、调用了谁")
    for c in g.caller_nodes():
        targets = sorted({e.dst for e in g.out_edges(c) if e.type == EdgeType.QUERY})
        print(f"   买方 {c}：调用了 {targets}（共 {g.caller_call_count(c)} 次）")
    for s in g.seller_nodes():
        n = g.seller_caller_count(s)
        if n:
            print(f"  卖方 {s}：被 {n} 个不同买方调用")

    # ---- 3. 算 TrustRank ----
    print("\n[1] TrustRank 排名（EigenTrust + 时间衰减 + 置信收缩 + 投诉惩罚）")
    scores = {n: trust_score(g, n, now, b_prior) for n in ids if n != "HUMAN"}
    ranked = sorted(scores.values(), key=lambda r: -r["trust_rank"])
    for r in ranked:
        print(f"   {r['agent']:<14} TrustRank={r['trust_rank']:>5.1f}  {r['risk_level']:<14} "
              f"证据={r['evidence_count']:>2} 投诉={r['complaints']}")

    # ---- 4a. A2A 按次查询（x402）----
    api = TrustAPI(g, b_prior, now)
    print("\n[2] A2A 按次查询（智能体查智能体，走 x402）")
    print("   未付费 → 402:", api.query("kellyclawd", caller="agent", fee_usd=0.005, paid=False))
    q = api.query("kellyclawd", caller="agent", fee_usd=0.005, paid=True)
    print(f"   已付费 → 200: kellyclawd TrustRank={q['trust_rank']} {q['risk_level']}")

    # ---- 4b. A2H 人类审计（订阅，高客单价）----
    print("\n[3] A2H 人类管理者审计一批 agent（订阅，客单价 10-100 倍）")
    aud = api.audit(["kellyclawd", "felix", "mediocre", "hype_trader"])
    print(f"   审计 {aud['audited']} 个：SAFE={aud['safe']} BLOCK={aud['blocked']}"
          f"  计费={aud['billing']}")

    # ---- 5. 防刷假：Sybil 团被识别 + 保证金成本 ----
    print("\n[4] 防刷假管道")
    cliques = detect_sybil_cliques(g, min_size=3)
    for cl in cliques:
        print(f"   Sybil 团命中: {sorted(cl)}（只互吹、不连真人/支付源）")
    print(f"   Pfand 保证金：雇一次 $100 服务需押 ${bond_required(100.0)}（刷假要垫真钱）")

    # ---- 6. 证明"搬不走"：关系沉淀 + 竞品从零 ----
    print("\n[5] 护城河证明（关系图谱搬不走）")
    before = g.edge_count()
    print(f"   当前关系边数 = {before}（每条都是历史沉淀，append-only 不可逆）")
    # 新沉淀：hype_trader 完成一次协作 → 图变厚
    g.add_edge("hype_trader", "kellyclawd", EdgeType.COLLAB, weight=1.0, timestamp=now)
    print(f"   新增 1 条协作后 = {g.edge_count()}（越滚越厚）")
    pairs, n = g.agent_pair_relations()
    print(f"   {n} 个节点理论互背书对数 = {pairs:.0f}（10 万 agent → 49.99 亿对）")
    print(f"   竞品从零起步 = 0 条关系：要让所有 agent『重新互相认识一遍』= 迁移成本极高")
    print(f"   即使 AGI 能算『当前信誉分』，也算不出这张『历史关系图谱』（只有快照）")

    # ---- 收费流水（关系沉淀的可查证据）----
    print(f"\n[6] x402 收费流水（活数据）：累计 ${api.total_revenue():.3f} / {len(api.ledger())} 笔查询")
    print("\n" + "=" * 64)
    print("MVP 闭环跑通。下一步：把 mock 数据换成 BigQuery 扫 ERC-8004 真实流水，")
    print("        用 run_m0.py 对 seeds_template.json 跑 M0 闸口。")
    print("=" * 64)


if __name__ == "__main__":
    main()
