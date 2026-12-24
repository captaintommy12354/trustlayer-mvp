/**
 * TRUST 信任层 · 生产版 x402 后端（Coinbase CDP 接入改造）
 * ==========================================================
 * 把 mock 结算换成 Coinbase CDP 真 x402 网关：
 *   - /query 未付费 → 调 CDP 创建 checkout → 返回 402 + x402_url
 *   - /webhook/cdp → 接 CDP checkout COMPLETED → 写 KV 流水 settled=on-chain
 *   - /query?paid=true → 查 KV 是否有 COMPLETED → 有则 200，无则 402
 *   - /ledger → settled=on-chain + 真 tx_hash
 *
 * 部署前置（需用户配合，等凭据）：
 *   1. 注册 Coinbase CDP 账号，创建 Agentic Account
 *   2. 开通 Checkouts/x402，拿到 CDP API Key
 *   3. 填 CDP_API_KEY / CDP_API_BASE 到环境变量
 *   4. wrangler secret put CDP_API_KEY
 *
 * 诚实标注：CDP 具体 API 调用以 Coinbase CDP 文档为准（本文件为结构骨架，
 * 等凭据+文档到位后填实际接口）。Mock 阶段仍可用 trust-x402-backend.js。
 * 红线：不碰资金池/不做稳定币结算/人民币不通流；收款到个人 EOA。
 */

const X402_RECEIVER_WALLET = "0xfc370A364B9F026993b17283cd4182898E771c8e"; // 个人 EOA
const X402_NETWORK = "base";
const X402_FEE_USD = 0.005;

// ---- CDP 配置（环境变量注入，等凭据）----
const CDP_API_BASE = (env.CDP_API_BASE || "https://api.cdp.coinbase.com").trim();
const CDP_API_KEY = (env.CDP_API_KEY || "").trim(); // 空 = 未配置，回退 mock 模式

function json(resp, status = 200) {
  return new Response(JSON.stringify(resp, null, 2), {
    status,
    headers: { "content-type": "application/json", "access-control-allow-origin": "*" },
  });
}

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
  if (ledger.txs.length > 500) ledger.txs = ledger.txs.slice(-500);
  await env.TRUST_LEDGER?.put("ledger", JSON.stringify(ledger));
  return ledger;
}

/** 查 KV：该 caller 对该 agent 是否有 COMPLETED checkout */
async function hasCompletedCheckout(env, caller, agent) {
  const raw = await env.TRUST_LEDGER?.get(`checkout_${caller}_${agent}`, "json");
  return raw && raw.status === "COMPLETED";
}

/**
 * 调 CDP 创建 checkout（等凭据+文档到位后填实际接口）。
 * 骨架：POST CDP_API_BASE/v1/checkouts，带 API Key。
 */
async function createCheckout(env, agent, fee_usd) {
  if (!CDP_API_KEY) return null; // 未配置，回退 mock
  // TODO: 填 CDP 实际创建 checkout 接口
  const res = await fetch(`${CDP_API_BASE}/v1/checkouts`, {
    method: "POST",
    headers: {
      "Content-Type": "application/json",
      Authorization: `Bearer ${CDP_API_KEY}`,
    },
    body: JSON.stringify({
      payTo: X402_RECEIVER_WALLET,
      amount: fee_usd,
      network: X402_NETWORK,
      description: `TRUST trust query: ${agent}`,
    }),
  });
  if (!res.ok) throw new Error(`CDP checkout failed: ${res.status}`);
  const data = await res.json();
  return { checkout_id: data.checkout_id || data.id, x402_url: data.pay_url || data.url };
}

/**
 * CDP webhook：接 COMPLETED 事件 → 写 KV。
 * 验证 webhook 签名（等 CDP 文档到位后填验签逻辑）。
 */
async function handleCdpWebhook(env, req) {
  // TODO: 验签（CDP webhook signature）
  const body = await req.text();
  let event;
  try { event = JSON.parse(body); } catch { return json({ error: "invalid json" }, 400); }

  if (event.type === "COMPLETED" || event.status === "COMPLETED") {
    const checkoutId = event.checkout_id || event.id;
    const caller = event.caller || event.payer || "unknown";
    const agent = event.agent || event.description || "";
    const txHash = event.tx_hash || event.transaction_hash || "";
    const fee = event.amount || X402_FEE_USD;

    // 写 KV：checkout 记录 + ledger
    await env.TRUST_LEDGER?.put(`checkout_${caller}_${agent}`, JSON.stringify({
      checkout_id: checkoutId, status: "COMPLETED", tx_hash: txHash, ts: Math.floor(Date.now() / 1000),
    }));
    await appendLedger(env, {
      ts: Math.floor(Date.now() / 1000), caller, target: agent,
      fee_usd: fee, network: X402_NETWORK, receiver: X402_RECEIVER_WALLET,
      tx_hash: txHash, settled: "on-chain",
    });
    return json({ status: "ok", received: "COMPLETED" });
  }
  return json({ status: "ok", received: event.type || "unknown" });
}

export default {
  async fetch(request, env) {
    const url = new URL(request.url);
    const path = url.pathname;
    const isConfigured = !!CDP_API_KEY;

    if (path === "/health") {
      const ledger = await readLedger(env);
      return json({
        status: 200,
        service: isConfigured ? "TRUST x402 backend (CDP)" : "TRUST x402 backend (mock)",
        cdp_configured: isConfigured,
        receiver_wallet: X402_RECEIVER_WALLET,
        network: X402_NETWORK,
        fee_usd: X402_FEE_USD,
        tx_count: ledger.tx_count,
        total_usd: ledger.total_usd,
        note: isConfigured ? "CDP 真 x402 网关" : "mock 结算；配 CDP_API_KEY 后切生产",
      });
    }

    if (path === "/webhook/cdp" && request.method === "POST") {
      return handleCdpWebhook(env, request);
    }

    if (path === "/query") {
      const agent = url.searchParams.get("agent") || "";
      const paid = url.searchParams.get("paid") === "true";
      const caller = url.searchParams.get("caller") || "agent";
      if (!agent) return json({ status: 400, error: "missing ?agent=<id>" }, 400);

      // 生产模式：已付费需有 COMPLETED 记录
      if (isConfigured) {
        if (caller === "agent" && !paid) {
          const checkout = await createCheckout(env, agent, X402_FEE_USD).catch(() => null);
          if (checkout) {
            return json({
              status: 402,
              payment_required: X402_FEE_USD,
              pay_via: "x402",
              network: X402_NETWORK,
              receiver: X402_RECEIVER_WALLET,
              checkout_id: checkout.checkout_id,
              x402_url: checkout.x402_url,
            }, 402);
          }
        }
        if (caller === "agent" && paid) {
          const completed = await hasCompletedCheckout(env, caller, agent);
          if (!completed) {
            return json({
              status: 402,
              payment_required: X402_FEE_USD,
              pay_via: "x402",
              hint: "需先完成 x402 支付（COMPLETED）再查询",
            }, 402);
          }
        }
      } else {
        // mock 模式：未付费直接 402
        if (caller === "agent" && X402_FEE_USD > 0 && !paid) {
          return json({
            status: 402, payment_required: X402_FEE_USD, pay_via: "x402",
            network: X402_NETWORK, receiver: X402_RECEIVER_WALLET,
            hint: `先付 $${X402_FEE_USD} 再查`,
          }, 402);
        }
      }

      // 查询（生产接 EigenTrust 引擎，此处先用 mock 分）
      const rank = { trust_rank: 50, risk_level: "REVIEW", evidence: 0 };
      const tx = {
        ts: Math.floor(Date.now() / 1000), caller, target: agent,
        fee_usd: caller === "agent" ? X402_FEE_USD : 0,
        network: X402_NETWORK, receiver: X402_RECEIVER_WALLET,
        tx_hash: isConfigured ? "0xpending" : "0xmock_" + agent,
        settled: isConfigured ? "on-chain" : "simulated",
      };
      await appendLedger(env, tx);

      return json({
        status: 200, agent,
        trust_rank: rank.trust_rank, risk_level: rank.risk_level, evidence: rank.evidence,
        payment: caller === "agent" ? "x402" : "subscription",
        x402_tx: tx.tx_hash, receiver: X402_RECEIVER_WALLET,
        settled: tx.settled,
      });
    }

    if (path === "/ledger") {
      const ledger = await readLedger(env);
      return json({
        receiver: X402_RECEIVER_WALLET,
        tx_count: ledger.tx_count,
        total_usd: ledger.total_usd,
        settled_mode: isConfigured ? "on-chain" : "simulated",
        recent: (ledger.txs || []).slice(-20),
      });
    }

    if (path === "/") {
      return json({
        service: "TRUST x402 backend (production/CDP)",
        endpoints: ["/health", "/query?agent=<id>&paid=true|false&caller=", "/webhook/cdp", "/ledger"],
        cdp_configured: isConfigured,
        receiver_wallet: X402_RECEIVER_WALLET,
        network: X402_NETWORK,
        fee_usd: X402_FEE_USD,
      });
    }

    return json({ status: 404, error: "not found" }, 404);
  },
};
