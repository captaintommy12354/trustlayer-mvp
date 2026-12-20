"""
W2 真闭环演示：3 种子（S06 Heyron + S05 Felix + S17 Vugola群）
每个种子 查信誉 → x402 未付→402 / 已付→200+扣款+链上沉淀
收款进个人 EOA 钱包（占位，你部署前替换 X402_RECEIVER_WALLET 为你自己的地址）
"""
import sys, io
sys.stdout = io.TextIOWrapper(sys.stdout.buffer, encoding="utf-8", errors="replace")
from pathlib import Path
import json

sys.path.insert(0, str(Path(__file__).resolve().parent))
from trustlayer.trust_graph import TrustGraph, Edge, EdgeType
from trustlayer import trustrank
from trustlayer.api import TrustAPI
from trustlayer.x402_wallet import X402Wallet, run_seed_closed_loop, SEEDS

# ---- 构造最小真闭环图：3 种子 + 真人背书 + 1 支付流（让 EigenTrust 有分可算）----
g = TrustGraph()
g.add_node("HUMAN")  # 真人 oracle（信任源头）
for s in SEEDS:
    g.add_node(s["agent_id"])
# 真人背书 3 种子（vouch 边，进信任矩阵）
for s in SEEDS:
    g.add_edge("HUMAN", s["agent_id"], EdgeType.HUMAN_VOUCH, weight=2.0, timestamp=365-5)
# 1 个真实支付流（x402 流水边，进信任矩阵，给种子加可信质量）
g.add_edge(SEEDS[0]["agent_id"], "some_peer", EdgeType.PAY, weight=3.0, timestamp=365-2)
g.add_node("some_peer")

ids = g.node_ids()
b_prior = [0.0] * len(ids)
b_prior[ids.index("HUMAN")] = 10.0  # 真人 oracle 先验信任

api = TrustAPI(g, b_prior, now_days=0.0)
wallet = X402Wallet()

print("=" * 56)
print("W2 真闭环：3 种子 × x402 收款钱包（个人 EOA）")
print("=" * 56)
loop = run_seed_closed_loop(api, wallet)
for s in loop["seeds"]:
    print(f"\n[{s['seed']['tier']}] {s['seed']['name']} ({s['seed']['agent_id']})")
    print(f"  未付费 → HTTP {s['unpaid_response']}（Payment Required）")
    p = s["paid_response"]
    print(f"  已付费 → HTTP {p['status']}  TrustRank={p['trust_rank']}  {p['risk_level']}")
    print(f"  x402 结算: {p['x402_tx']}  （{wallet.network} USDC → 个人 EOA）")

print("\n" + "=" * 56)
print("收款钱包状态（个人 EOA，物理隔离公司外汇壁垒）")
print("=" * 56)
w = loop["wallet"]
print(f"  收款地址: {w['receiver']}   （用户个人 EOA，USDC on Base）")
print(f"  网络: {w['network']}   结算笔数: {w['tx_count']}   累计: ${w['total_usd']}")
print(f"  变现路径: 链上 USDC → P2P 出金到银行卡（不挂青岛公司对公）")
print("\n" + loop["note"])
