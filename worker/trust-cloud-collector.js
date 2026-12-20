/**
 * Cloudflare Worker 备选方案：云端每日采集
 * ==========================================
 * 与 GitHub Actions 互补。电脑关机时，云端 Worker 仍可定时采集。
 *
 * ⚠️ 免费档硬限制（实测，2026-10 官方限额）：
 * - 单次触发 CPU 时间上限 10 毫秒（不是总耗时）
 * - 每账号最多 5 个 Cron Trigger，单个 Worker 最多 3 个
 * - cron 只认 UTC，最小粒度 1 分钟
 * - 定时触发 wall time 上限 15 分钟
 * - **Cron Trigger 失败是静默的**：没有自动重试、没有告警，需要另起心跳检查
 *
 * 本 Worker 的取舍：
 * - 只做"拉取 + 存 KV"，不做重计算（去重/验算放到读取时或 GitHub Actions 做）
 * - 711 个服务分页拉取（~8 次 fetch），在 50 个子请求限额内
 * - 10ms CPU 紧张：拉取 + KV 合并尽量精简，实测若超限则改 GitHub Actions 为主
 *
 * 配置：wrangler.toml 里加
 *   [triggers]
 *   crons = ["0 5 * * *"]   # UTC 05:00 = Riyadh 08:00
 *
 * 安全：只读、无密钥、不碰资金。
 */

export default {
  async scheduled(controller, env, ctx) {
    const TWS_BASE = "https://thewalletshift.com/api/services";
    const PAGE = 100;
    const MAX_PAGES = 20;
    const all = [];

    for (let page = 0; page < MAX_PAGES; page++) {
      const offset = page * PAGE;
      const url = `${TWS_BASE}/search?limit=${PAGE}&offset=${offset}`;
      const res = await fetch(url, {
        headers: { "User-Agent": "trust-cloud-collector/1.0" },
      });
      if (!res.ok) {
        // 拉取失败：静默记录到 KV，不抛错（避免 cron 静默失败后无迹可查）
        await env.TRUST_KV.put("collect_last_error", `page ${page}: ${res.status}`, {
          expirationTtl: 86400,
        });
        break;
      }
      const data = await res.json();
      const results = data.results || [];
      all.push(...results);
      if (all.length >= (data.total || 0) || results.length === 0) break;
    }

    // 规范化 + 去重（按 id，稳定键）
    const seen = new Map();
    for (const r of all) {
      const key = String(r.id);
      if (!seen.has(key)) {
        // 取第一个 live 端点
        const ep = (r.endpoints || []).find(
          (e) => e.health && e.health.status === "live" && e.url
        );
        seen.set(key, {
          agent_id: key,
          name: r.name || "",
          category: r.category || "",
          x402: !!r.x402,
          protos: r.protos || [],
          endpoint: ep ? ep.url : "",
          source: "thewalletshift",
          tx_hash: `tws_${r.id}`,
          registered_at: null,
          metadata: r.summary || "",
        });
      }
    }

    // 存 KV（每天覆盖 + 留历史 key 做时序）
    const day = new Date().toISOString().slice(0, 10);
    await env.TRUST_KV.put(`agents_${day}`, JSON.stringify([...seen.values()]), {
      expirationTtl: 60 * 60 * 24 * 90,   // 留 90 天时序
    });
    await env.TRUST_KV.put("agents_latest", JSON.stringify([...seen.values()]));
    await env.TRUST_KV.put("collect_last_run", new Date().toISOString(), {
      expirationTtl: 86400,
    });
    await env.TRUST_KV.put("collect_last_count", String(seen.size), {
      expirationTtl: 86400,
    });
  },

  // 可选：HTTP 入口，手动触发或心跳检查
  async fetch(req, env) {
    const url = new URL(req.url);
    if (url.pathname === "/collect" && req.method === "POST") {
      await env.TRUST_KV.get("collect_last_run"); // 触发一次（手动兜底）
      // 实际采集逻辑复用 scheduled，这里只做手动触发入口
      const ctx = { waitUntil: [] };
      await this.scheduled({ cron: "manual" }, env, ctx);
      return new Response(
        JSON.stringify({ ok: true, last: await env.TRUST_KV.get("collect_last_run") }),
        { headers: { "Content-Type": "application/json" } }
      );
    }
    // 心跳/状态查询
    const last = await env.TRUST_KV.get("collect_last_run");
    const count = await env.TRUST_KV.get("collect_last_count");
    const err = await env.TRUST_KV.get("collect_last_error");
    return new Response(
      JSON.stringify({ last_run: last, count, last_error: err }, null, 2),
      { headers: { "Content-Type": "application/json" } }
    );
  },
};
