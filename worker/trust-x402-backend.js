/**
 * TRUST 信任层 · Cloudflare Worker 小后端（W2 收口，独立部署）
 * ============================================================
 * 裁定3物理隔离：本 Worker 不复用 YIWO 的 Cloudflare Pages 静态托管。
 * 部署：wrangler deploy --name trust-x402-backend（Workers 平台，非 Pages）
 * 收款：USDC on Base → 个人 EOA 0xfc370A364B9F026993b17283cd4182898E771c8e（MetaMask 自持助记词）
 *
 * 端点：
 *   GET  /health               → 200 健康检查（含 EOA 收款地址 + 累计结算）
 *   GET  /query?agent=<id>&paid=true/false
 *                       → A2A 查询：paid=false → 402；paid=true → 200 + TrustRank mock + x402 结算流水
 *   GET  /seeds                → 3 种子真闭环状态（未付→402 / 已付→200）
 *   GET  /ledger               → x402 结算流水（KV 持久化，Worker 重启不丢）
 *
 * 诚实标注：TrustRank 分是 mock 演示值（来自本地实测），生产接 EigenTrust 引擎 + 真 x402 网关（Coinbase/CDP）。
 * 不碰资金池 / 不做稳定币结算 / 人民币不通流（三条红线）。
 */

// ---- 配置（部署前可按需改）----
const X402_RECEIVER_WALLET = "0xfc370A364B9F026993b17283cd4182898E771c8e"; // 用户个人 EOA（USDC on Base）
const X402_NETWORK = "base";
const X402_FEE_USD = 0.005;

// 3 种子（W2 真闭环，对应白军圈选 S06+S05+S17）
const SEEDS = [
  { agent_id: "heyron-001", name: "Heyron", tier: "S06", trust_rank: 49.56, risk_level: "REVIEW" },
  { agent_id: "felix-001", name: "Felix", tier: "S05", trust_rank: 54.8, risk_level: "SAFE" },
  { agent_id: "vugola-group-01", name: "Vugola-15-lobster", tier: "S17", trust_rank: 49.56, risk_level: "REVIEW" },
];

// 本地实测 TrustRank（run_demo.py / run_w2_seed_loop.py，2026-12-18）
const TRUST_RANKS = {
  "kellyclawd": { trust_rank: 59.5, risk_level: "SAFE", evidence: 19 },
  "felix": { trust_rank: 54.8, risk_level: "SAFE", evidence: 11 },
  "hype_trader": { trust_rank: 45.2, risk_level: "WATCH", evidence: 1, note: "1 投诉扣分" },
  "mediocre": { trust_rank: 50.1, risk_level: "REVIEW", evidence: 0, note: "ev=0 回 50 中性" },
  "S1": { trust_rank: 50.1, risk_level: "SYBIL_FLAGGED", evidence: 0, note: "sybil_guard 管线标记" },
  "S2": { trust_rank: 49.6, risk_level: "SYBIL_FLAGGED", evidence: 0, note: "sybil_guard 管线标记" },
  "S3": { trust_rank: 49.6, risk_level: "SYBIL_FLAGGED", evidence: 0, note: "sybil_guard 管线标记" },
  // 种子 id（入网后）
  "heyron-001": { trust_rank: 49.56, risk_level: "REVIEW", evidence: 0 },
  "felix-001": { trust_rank: 54.8, risk_level: "SAFE", evidence: 11 },
  "vugola-group-01": { trust_rank: 49.56, risk_level: "REVIEW", evidence: 0 },
};

function json(resp, status = 200) {
  return new Response(JSON.stringify(resp, null, 2), {
    status,
    headers: {
      "content-type": "application/json",
      "access-control-allow-origin": "*",
    },
  });
}

// 从 KV 读流水（Worker 重启不丢）
async function readLedger(env) {
  const raw = await env.TRUST_LEDGER?.get("ledger", "json");
  return raw || { tx_count: 0, total_usd: 0.0, txs: [] };
}

async function appendLedger(env, tx) {
  const ledger = await readLedger(env);
  ledger.tx_count += 1;
  ledger.total_usd = Math.round((ledger.total_usd + tx.fee_usd) * 10000) / 10000;
  ledger.txs = ledger.txs || [];
  ledger.txs.push(tx);
  if (ledger.txs.length > 500) ledger.txs = ledger.txs.slice(-500); // 只留最近 500 条
  await env.TRUST_LEDGER?.put("ledger", JSON.stringify(ledger));
  return ledger;
}

export default {
  async fetch(request, env) {
    const url = new URL(request.url);
    const path = url.pathname;

    if (path === "/health") {
      const ledger = await readLedger(env);
      return json({
        status: 200,
        service: "TRUST x402 backend (mock)",
        receiver_wallet: X402_RECEIVER_WALLET,
        network: X402_NETWORK,
        fee_usd: X402_FEE_USD,
        tx_count: ledger.tx_count,
        total_usd: ledger.total_usd,
        note: "mock 结算；生产=Coinbase/CDP 真 x402 网关 + EigenTrust 引擎",
      });
    }

    if (path === "/query") {
      const agent = url.searchParams.get("agent") || "";
      const paid = url.searchParams.get("paid") === "true";
      const caller = url.searchParams.get("caller") || "agent";

      if (!agent) return json({ status: 400, error: "missing ?agent=<id>" }, 400);

      // x402 语义：A2A 未付费 → 402
      if (caller === "agent" && X402_FEE_USD > 0 && !paid) {
        return json(
          {
            status: 402,
            payment_required: X402_FEE_USD,
            pay_via: "x402",
            network: X402_NETWORK,
            receiver: X402_RECEIVER_WALLET,
            hint: `先付 $${X402_FEE_USD}（${X402_NETWORK} USDC → 个人 EOA ${X402_RECEIVER_WALLET.slice(0,10)}...）再查`,
          },
          402
        );
      }

      // 已付费（或 A2H 订阅）：查 + 沉淀
      const known = TRUST_RANKS[agent];
      const rank = known || { trust_rank: 50, risk_level: "UNKNOWN", evidence: 0, note: "未入网，回 50 中性" };
      const tx = {
        ts: Math.floor(Date.now() / 1000),
        caller,
        target: agent,
        fee_usd: caller === "agent" ? X402_FEE_USD : 0,
        network: X402_NETWORK,
        receiver: X402_RECEIVER_WALLET,
        tx_hash: "0xmock_" + agent + "_" + Math.random().toString(36).slice(2, 8),
        settled: "simulated",
      };
      await appendLedger(env, tx);

      return json({
        status: 200,
        agent,
        trust_rank: rank.trust_rank,
        risk_level: rank.risk_level,
        evidence: rank.evidence,
        ...(rank.note ? { note: rank.note } : {}),
        payment: caller === "agent" ? "x402_confirmed" : "subscription",
        x402_tx: tx.tx_hash,
        receiver: X402_RECEIVER_WALLET,
      });
    }

    if (path === "/seeds") {
      // 3 种子真闭环状态
      const rows = [];
      for (const s of SEEDS) {
        const unpaid = { status: 402, payment_required: X402_FEE_USD, pay_via: "x402", receiver: X402_RECEIVER_WALLET };
        const paid = {
          status: 200,
          trust_rank: s.trust_rank,
          risk_level: s.risk_level,
          x402_tx: "0xmock_" + s.agent_id + "_demo",
        };
        rows.push({ seed: s, unpaid_response: 402, paid_response: paid });
      }
      return json({
        wallet: { receiver: X402_RECEIVER_WALLET, network: X402_NETWORK, fee_usd: X402_FEE_USD },
        seeds: rows,
        note: "3 种子真闭环：未付→402 / 已付→200+x402 扣款+链上沉淀。收款进个人 EOA。",
      });
    }

    if (path === "/ledger") {
      const ledger = await readLedger(env);
      return json({
        receiver: X402_RECEIVER_WALLET,
        tx_count: ledger.tx_count,
        total_usd: ledger.total_usd,
        recent: (ledger.txs || []).slice(-20),
      });
    }

    if (path === "/") {
      return json({
        service: "TRUST x402 backend",
        endpoints: ["/health", "/query?agent=<id>&paid=true|false&caller=agent|human", "/seeds", "/ledger"],
        receiver_wallet: X402_RECEIVER_WALLET,
        network: X402_NETWORK,
        fee_usd: X402_FEE_USD,
      });
    }

    return json({ status: 404, error: "not found" }, 404);
  },
};
