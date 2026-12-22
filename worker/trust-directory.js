/**
 * 自建 Agent 目录皮（Cloudflare Worker，免费）
 * =================================================
 * 索引 ER-8004 官方注册表的 agent，提供搜索/发现，每个 agent 挂载 TRUST 信任分。
 * 这是自建"目录皮"——皮在自己手里，不依赖 The Wallet Shift 等第三方。
 *
 * 数据源：
 *   - 链上：ER-8004 官方 Identity Registry 0x8004A169...（官方已部署，我们只读）
 *   - 信任分：TRUST 查询端点（我们的"毛"）
 *
 * 部署：wrangler deploy -c wrangler.directory.toml
 * 前置：TRUST_KV（存目录索引）+ 可选 BIGQUERY（直查链上，无则走内置样例）
 */

export default {
  async fetch(req, env, ctx) {
    const url = new URL(req.url);
    const path = url.pathname;

    // --- 搜索目录 ---
    if (path === "/api/search" && req.method === "GET") {
      const q = url.searchParams.get("q") || "";
      const limit = Math.min(parseInt(url.searchParams.get("limit") || "20"), 100);
      const agents = await loadDirectory(env);
      const filtered = q
        ? agents.filter((a) => (a.name || "").toLowerCase().includes(q.toLowerCase()))
        : agents;
      return jsonOk({
        query: q,
        total: agents.length,
        returned: filtered.slice(0, limit).length,
        results: filtered.slice(0, limit).map((a) => ({
          agent_id: a.agent_id,
          name: a.name,
          category: a.category,
          endpoint: a.endpoint,
          x402: a.x402,
          trust_rank: a.trust_rank,
          risk_level: a.risk_level,
        })),
      });
    }

    // --- 单个 agent 详情（含信任分）---
    if (path.startsWith("/api/agent/") && req.method === "GET") {
      const id = path.replace("/api/agent/", "");
      const agents = await loadDirectory(env);
      const a = agents.find((x) => x.agent_id === id);
      if (!a) return jsonOk({ error: "agent not found" }, 404);
      return jsonOk({
        agent_id: a.agent_id,
        name: a.name,
        endpoint: a.endpoint,
        x402: a.x402,
        ens: a.ens,
        trust_rank: a.trust_rank,
        risk_level: a.risk_level,
        trust_endpoint: "https://trust-x402-backend.yiwo2025.workers.dev/query",
      });
    }

    // --- 目录统计 ---
    if (path === "/api/stats" && req.method === "GET") {
      const agents = await loadDirectory(env);
      return jsonOk({
        total_agents: agents.length,
        with_endpoint: agents.filter((a) => a.endpoint).length,
        with_x402: agents.filter((a) => a.x402).length,
        with_trust: agents.filter((a) => a.trust_rank != null).length,
        source: "self-hosted directory皮 (Cloudflare Workers, free)",
      });
    }

    // --- 健康检查 ---
    if (path === "/health") {
      return jsonOk({
        status: "ok",
        service: "TRUST self-hosted agent directory (皮)",
        source: "ER-8004 official registry + TRUST trust layer",
      });
    }

    return jsonOk({ error: "not found", endpoints: ["/health", "/api/search?q=&limit=", "/api/agent/<id>", "/api/stats"] }, 404);
  },
};

/** 加载目录：优先 KV，无则用内置样例（生产版接入 BigQuery 直查 ER-8004） */
async function loadDirectory(env) {
  try {
    const raw = await env.TRUST_DIRECTORY_KV?.get("directory_latest");
    if (raw) return JSON.parse(raw);
  } catch (e) {
    // KV 未绑定，用样例
  }
  // 样例：生产版用 BigQuery 直查 ER-8004 官方注册表填充
  return [
    { agent_id: "demo_1", name: "DemoAgent-A", category: "defi", endpoint: "https://demo-a.example", x402: true, trust_rank: 85, risk_level: "SAFE" },
    { agent_id: "demo_2", name: "DemoAgent-B", category: "data", endpoint: "https://demo-b.example", x402: false, trust_rank: 69, risk_level: "REVIEW" },
    { agent_id: "demo_3", name: "DemoAgent-C", category: "knowledge", endpoint: "", x402: false, trust_rank: 50, risk_level: "REVIEW" },
  ];
}

function jsonOk(obj, status = 200) {
  return new Response(JSON.stringify(obj), {
    status,
    headers: { "content-type": "application/json; charset=utf-8" },
  });
}
