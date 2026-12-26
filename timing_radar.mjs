#!/usr/bin/env node
/**
 * 时机雷达 v1 — TRUST 卡位时机周面板（2026-12-27 建）
 * ====================================================
 * 用法:
 *   node timing_radar.mjs            # 全量：Chainbase SQL + 目录/流量 + 本地卡片统计 + 人工信号
 *   node timing_radar.mjs --no-sql   # 跳过 Chainbase SQL（复用上次 state 的 supply 数字）
 * 输出:
 *   radar/timing_radar_YYYYMMDD.md   周面板（人读）
 *   radar/state_YYYYMMDD.json        本周结构化快照（机读）
 *   radar/history.jsonl              历史追加（每行一条 state）
 *
 * 五信号（对应 2026-12-27 用户认可的「时机雷达」）:
 *   T1 自然外部调用   — /api/traffic 的 14 天自然调用数（X-Trust-Internal:1 的雷达/自测请求不计）
 *   T2 供给周增速     — ERC-8004 Identity Registry(主网) 唯一 agent 数周增量（≥1%/周 → WARM）
 *   T3 需求扩张       — 人工：x402 付费买家数 / GMV / 集中度（脚本不自动抓，见 radar/manual_watch.json）
 *   T4 官方标准       — 人工：CAICT / ERC-8004 标准进展
 *   T5 竞品动作       — 人工：同方向融资或产品发布
 *
 * 诚实标注：T3–T5 是人工信号，脚本只做「上次记录 vs 本次标记」的展示，不自动判断新闻；
 *         T2 走 Chainbase SQL（每次执行约扣 100 credits，实测 2026-12-26 验证查询 106s）。
 */
import { readFileSync, writeFileSync, existsSync, mkdirSync, appendFileSync, readdirSync } from "node:fs";
import { dirname, join } from "node:path";
import { fileURLToPath } from "node:url";

const __dirname = dirname(fileURLToPath(import.meta.url));
const RADAR_DIR = join(__dirname, "radar");
const STATE_PREFIX = "state_";
const NO_SQL = process.argv.includes("--no-sql");

const DIRECTORY = "https://trust-directory.yiwo2025.workers.dev";
const CHAINBASE_BASE = "https://api.chainbase.com/api/v1";
const REGISTRY = "0x8004a169fb4a3325136eb29fa0ceb6d2e539a432";
const TOPIC0 = "0xca52e62c367d81bb2e328eb795f7c7ba24afb478408a26c0e201d155c449bc4a";
const DEFAULT_BASELINE = { uniq_agent: 59535, registered_cnt: 59644, uniq_owner: 10994, max_block: 26716239, max_ts: "2026-12-26 18:14:23" };
// 竞争窗口：2026-12-23 判定「6–18 个月」（20261223 TRUST竞争空白检查）
const WINDOW_SEEN = "2026-12-23";
const WINDOW_MONTHS = [6, 18];

const pad = (n) => String(n).padStart(2, "0");
const today = (() => { const d = new Date(); return `${d.getFullYear()}${pad(d.getMonth() + 1)}${pad(d.getDate())}`; })(); // 本地日期（Riyadh）
const nowIso = () => new Date().toISOString();
const sleep = (ms) => new Promise((r) => setTimeout(r, ms));
const round = (n, d = 2) => (n == null || Number.isNaN(n) ? null : Math.round(n * 10 ** d) / 10 ** d);

function loadChainbaseKey() {
  const text = readFileSync(join(__dirname, "worker", ".chainbase.env"), "utf8");
  const m = text.match(/^CHAINBASE_API_KEY=(.+)$/m);
  if (!m) throw new Error("CHAINBASE_API_KEY not found in worker/.chainbase.env");
  return m[1].trim();
}

async function getJson(url, headers = {}) {
  try {
    const r = await fetch(url, { headers });
    const text = await r.text();
    let json = null;
    try { json = JSON.parse(text); } catch (e) {}
    return { ok: r.ok, status: r.status, json, text };
  } catch (e) {
    return { ok: false, status: "ERR", error: String(e) };
  }
}

function findExecutionId(obj, depth = 0) {
  if (!obj || typeof obj !== "object" || depth > 4) return null;
  for (const k of Object.keys(obj)) {
    const v = obj[k];
    if (/^(execution_?id|executionId|id)$/i.test(k) && typeof v === "string" && v.length >= 8) return v;
    if (typeof v === "object") { const r = findExecutionId(v, depth + 1); if (r) return r; }
  }
  return null;
}

/** Chainbase SQL（新版异步）：POST /query/execute → 轮询 status → GET results */
async function chainbaseSql(sql, { timeoutMs = 150000 } = {}) {
  const key = loadChainbaseKey();
  const headers = { "X-API-KEY": key, "Content-Type": "application/json; charset=utf-8" };
  const res = await fetch(CHAINBASE_BASE + "/query/execute", { method: "POST", headers, body: JSON.stringify({ sql }) });
  const text = await res.text();
  let json = null; try { json = JSON.parse(text); } catch (e) {}
  const execId = json ? findExecutionId(json) : null;
  if (!execId) throw new Error(`no execution id (HTTP ${res.status}): ${text.slice(0, 300)}`);
  const t0 = Date.now();
  let status = "";
  while (Date.now() - t0 < timeoutMs) {
    await sleep(2000);
    const st = await getJson(`${CHAINBASE_BASE}/execution/${execId}/status`, { "X-API-KEY": key });
    const arr = st.json && Array.isArray(st.json.data) ? st.json.data : [];
    status = arr.length && arr[0].status ? String(arr[0].status).toUpperCase() : "";
    if (status === "FINISHED") break;
    if (["FAILED", "CANCELLED", "ERROR"].includes(status)) throw new Error(`query ${status}: ${st.text.slice(0, 400)}`);
  }
  if (status !== "FINISHED") throw new Error(`query timeout after ${timeoutMs}ms (last status: ${status || "unknown"})`);
  const rs = await getJson(`${CHAINBASE_BASE}/execution/${execId}/results`, { "X-API-KEY": key });
  const cols = (rs.json && rs.json.data && rs.json.data.columns ? rs.json.data.columns : []).map((c) => c.name);
  const rows = rs.json && rs.json.data && rs.json.data.data ? rs.json.data.data : [];
  if (!rows.length) throw new Error(`no rows: ${rs.text.slice(0, 300)}`);
  const obj = {};
  cols.forEach((c, i) => { obj[c] = rows[0][i]; });
  return { execution_id: execId, columns: cols, rows, first: obj };
}

function latestState() {
  if (!existsSync(RADAR_DIR)) return null;
  const files = readdirSync(RADAR_DIR).filter((f) => f.startsWith(STATE_PREFIX) && f.endsWith(".json")).sort();
  if (!files.length) return null;
  try {
    const st = JSON.parse(readFileSync(join(RADAR_DIR, files[files.length - 1]), "utf8"));
    return { file: files[files.length - 1], ...st };
  } catch (e) { return null; }
}

/** 本地快照卡片统计（来自 2026-12-26 的 chainbase_agents_raw.json） */
function localCardStats() {
  try {
    const recs = JSON.parse(readFileSync(join(__dirname, "data", "chainbase_agents_raw.json"), "utf8"));
    let parsed = 0, withServices = 0, withX402 = 0, withName = 0;
    for (const r of recs) {
      if (r.uri_kind !== "data") continue;
      const i = (r.uri || "").indexOf("base64,");
      if (i < 0) continue;
      let card;
      try { card = JSON.parse(Buffer.from(r.uri.slice(i + 7), "base64").toString("utf8")); } catch (e) { continue; }
      parsed++;
      if (card.name) withName++;
      if (card.services !== undefined) withServices++;
      if (card.x402Support === true || card.x402support === true) withX402++;
    }
    return { snapshot: "2026-12-26", total_records: recs.length, parseable_cards: parsed, cards_with_name: withName, cards_with_services: withServices, cards_x402support_true: withX402 };
  } catch (e) {
    return { error: String(e) };
  }
}

function readManual() {
  const p = join(RADAR_DIR, "manual_watch.json");
  if (!existsSync(p)) return { missing: true };
  try { return JSON.parse(readFileSync(p, "utf8")); } catch (e) { return { error: String(e) }; }
}

function addMonths(dateStr, months) {
  const d = new Date(dateStr + "T00:00:00Z");
  d.setUTCMonth(d.getUTCMonth() + months);
  return d.toISOString().slice(0, 10);
}

async function main() {
  mkdirSync(RADAR_DIR, { recursive: true });
  const prev = latestState();
  const prevSupply = prev && prev.supply ? prev.supply : null;
  const baseline = prevSupply && prevSupply.uniq_agent ? prevSupply : DEFAULT_BASELINE;
  const baselineBlock = baseline.max_block || DEFAULT_BASELINE.max_block;

  // --- 1) 供给：Chainbase SQL ---
  let supply = { ...DEFAULT_BASELINE, source: "baseline 2026-12-26", checked_at: null, is_stale: true };
  if (!NO_SQL) {
    const sql = `SELECT COUNT(*) AS registered_cnt,
       COUNT(DISTINCT topic1) AS uniq_agent,
       COUNT(DISTINCT topic2) AS uniq_owner,
       COUNT(DISTINCT CASE WHEN block_number > ${baselineBlock} THEN topic1 END) AS new_agents,
       SUM(CASE WHEN block_number > ${baselineBlock} THEN 1 ELSE 0 END) AS new_events,
       MAX(block_number) AS max_block,
       MAX(block_timestamp) AS max_ts
FROM ethereum.transaction_logs
WHERE address = '${REGISTRY}'
  AND topic0 = '${TOPIC0}'`;
    try {
      const r = await chainbaseSql(sql);
      const f = r.first;
      supply = {
        registered_cnt: Number(f.registered_cnt), uniq_agent: Number(f.uniq_agent), uniq_owner: Number(f.uniq_owner),
        new_agents_since_prev: Number(f.new_agents) || 0, new_events_since_prev: Number(f.new_events) || 0,
        max_block: Number(f.max_block), max_ts: String(f.max_ts),
        baseline_block: baselineBlock,
        source: "chainbase_sql ethereum.transaction_logs", checked_at: nowIso(), is_stale: false,
        execution_id: r.execution_id,
      };
    } catch (e) {
      supply.error = String(e);
      supply.checked_at = nowIso();
    }
  } else {
    supply.checked_at = nowIso();
  }
  const prevAgents = baseline.uniq_agent;
  const weeklyGrowthPct = supply.uniq_agent > 0 && !supply.error
    ? round(((supply.uniq_agent - prevAgents) / prevAgents) * 100, 2)
    : null;

  // --- 2) 目录 & 自然流量 ---
  const H = { "X-Trust-Internal": "1" };
  const dirStats = await getJson(`${DIRECTORY}/api/stats`, H);
  const dirTraffic = await getJson(`${DIRECTORY}/api/traffic`, H);
  const dirHealth = await getJson(`${DIRECTORY}/health`, H);
  const stats = dirStats.ok ? dirStats.json : null;
  const traffic = dirTraffic.ok && dirTraffic.json ? dirTraffic.json : null;

  // --- 3) 本地卡片统计 ---
  const cards = localCardStats();

  // --- 4) 人工信号 ---
  const manual = readManual();
  const mChanged = manual && !manual.missing && !manual.error ? {
    demand: manual.demand && manual.demand.changed === true,
    official: manual.official && manual.official.changed === true,
    competitors: manual.competitors && manual.competitors.changed === true,
  } : null;

  // --- 5) 触发判断 ---
  const trafficReady = !!traffic;
  const naturalTotal = traffic ? traffic.natural_total : null;
  const triggers = [
    {
      id: "T1", name: "自然外部调用（14 天）",
      status: !trafficReady ? "UNKNOWN" : (naturalTotal > 0 ? "TRIGGERED" : "NOT_TRIGGERED"),
      detail: trafficReady ? `natural_total=${naturalTotal}（/api/search、/api/agent/*、/api/skill/*，不含 X-Trust-Internal 请求）` : "目录尚未部署 /api/traffic 计数端点",
    },
    {
      id: "T2", name: "供给周增速 ≥ 1%",
      status: supply.error ? "UNKNOWN" : (weeklyGrowthPct >= 1 ? "TRIGGERED" : "NOT_TRIGGERED"),
      detail: supply.error ? `SQL 失败：${supply.error}` : `uniq_agent ${prevAgents} → ${supply.uniq_agent}（+${supply.uniq_agent - prevAgents}, ${weeklyGrowthPct}%）`,
    },
    { id: "T3", name: "需求扩张（x402 买家/GMV/集中度）", status: mChanged ? (mChanged.demand ? "TRIGGERED" : "NOT_TRIGGERED") : "UNKNOWN", detail: manual && manual.demand ? `基线 ${manual.demand.as_of}: 付费买家 ${manual.demand.x402_paying_buyers}, 月 GMV $${manual.demand.x402_monthly_gmv_usd}, 头部占比 ${manual.demand.top_seller_share_pct}%, 典型买家 $${manual.demand.typical_buyer_month_usd}/月` : "manual_watch.json 缺失" },
    { id: "T4", name: "官方标准进展（CAICT / ERC-8004）", status: mChanged ? (mChanged.official ? "TRIGGERED" : "NOT_TRIGGERED") : "UNKNOWN", detail: manual && manual.official ? (manual.official.items || []).join("；") : "manual_watch.json 缺失" },
    { id: "T5", name: "竞品动作（同方向融资/产品）", status: mChanged ? (mChanged.competitors ? "TRIGGERED" : "NOT_TRIGGERED") : "UNKNOWN", detail: manual && manual.competitors ? (manual.competitors.items || []).join("；") : "manual_watch.json 缺失" },
  ];
  const triggered = triggers.filter((t) => t.status === "TRIGGERED");
  const verdict = triggered.length
    ? `出现加码信号（${triggered.map((t) => t.id).join(", ")}）→ 人工复核后决定是否从「零成本占位」切到「加码」`
    : "维持零成本占位（未到加码时点）";

  const windowLatest = addMonths(WINDOW_SEEN, WINDOW_MONTHS[1]);
  const daysToLatest = Math.ceil((new Date(windowLatest + "T00:00:00Z").getTime() - Date.now()) / 86400000);

  const state = {
    date: today, generated_at: nowIso(),
    supply, weekly_growth_pct: weeklyGrowthPct,
    directory: stats ? { total_agents: stats.total_agents, shown_agents: stats.shown_agents, with_trust: stats.with_trust, with_x402: stats.with_x402, skills_total: stats.skills_total, skills_allow: stats.skills_allow, skills_review: stats.skills_review, skills_block: stats.skills_block } : { error: dirStats.status },
    traffic: traffic ? { window_days: traffic.window_days, natural_total: traffic.natural_total, days: traffic.days } : { error: dirTraffic.status },
    cards, manual, mChanged, triggers, verdict,
    window: { seen: WINDOW_SEEN, months: WINDOW_MONTHS, latest: windowLatest, days_to_latest: daysToLatest },
  };

  // --- 6) 写文件 ---
  const statePath = join(RADAR_DIR, `state_${today}.json`);
  writeFileSync(statePath, JSON.stringify(state, null, 2), "utf8");
  appendFileSync(join(RADAR_DIR, "history.jsonl"), JSON.stringify({ date: state.date, generated_at: state.generated_at, uniq_agent: supply.uniq_agent, weekly_growth_pct: weeklyGrowthPct, natural_total: naturalTotal, verdict: state.verdict }) + "\n", "utf8");

  // --- 7) Markdown 周面板 ---
  const L = [];
  L.push(`# 时机雷达 · ${today}`);
  L.push("");
  L.push(`> 生成：${state.generated_at} · 脚本 \`timing_radar.mjs\`（每周跑一次即可）`);
  L.push(`> **判定：${verdict}**`);
  L.push("");
  L.push("## 五信号");
  L.push("");
  L.push("| # | 信号 | 当前 | 判定 |");
  L.push("|---|---|---|---|");
  for (const t of triggers) L.push(`| ${t.id} | ${t.name} | ${t.detail} | ${t.status} |`);
  L.push("");
  L.push("## 供给：ERC-8004 主网注册（Identity Registry `0x8004a169…a432`）");
  L.push("");
  if (supply.error) {
    L.push(`- ⚠️ 本周 Chainbase SQL 失败：\`${supply.error}\`（保留上次数字，不编造）`);
  } else {
    L.push(`- 唯一 agent：**${supply.uniq_agent}**（上次 ${prevAgents}，本周 +${supply.uniq_agent - prevAgents}，${weeklyGrowthPct}%）`);
    L.push(`- Registered 事件：${supply.registered_cnt} · 唯一 owner：${supply.uniq_owner}`);
    L.push(`- 最新区块：${supply.max_block} · 最新时间：${supply.max_ts}（UTC）`);
    L.push(`- 数据来源：${supply.source}${supply.is_stale ? "（未跑 SQL，沿用上次）" : `，execution ${supply.execution_id}`}`);
  }
  L.push("");
  L.push("## 目录与自然流量");
  L.push("");
  if (stats) {
    L.push(`- 目录：total ${stats.total_agents} · shown ${stats.shown_agents} · with_trust ${stats.with_trust} · with_x402 ${stats.with_x402}`);
    L.push(`- 技能：${stats.skills_total}（ALLOW ${stats.skills_allow} / REVIEW ${stats.skills_review} / BLOCK ${stats.skills_block}）· skills_with_wallet ${stats.skills_with_wallet}`);
  } else L.push(`- ⚠️ 目录 /api/stats 取不到（${dirStats.status}）`);
  if (traffic) {
    L.push(`- 自然调用（近 ${traffic.window_days} 天，已排除雷达/自测请求）：**${traffic.natural_total}**`);
    const nz = (traffic.days || []).filter((d) => d.total > 0);
    if (nz.length) for (const d of nz) L.push(`  - ${d.date}: ${d.total}（${JSON.stringify(d.by_path)}）`);
    else L.push("  - （每天都 0：仍无外部自然调用）");
  } else L.push(`- ⚠️ 自然流量端点不可用（${dirTraffic.status}）——目录 worker 需部署 /api/traffic 计数`);
  L.push("");
  L.push("## 链上卡片统计（本地快照，2026-12-26）");
  L.push("");
  if (cards.error) L.push(`- ⚠️ 读取失败：${cards.error}`);
  else {
    L.push(`- 可解析 data: agent card：${cards.parseable_cards}（带 name ${cards.cards_with_name}）`);
    L.push(`- 声明 services：${cards.cards_with_services} · 声明 x402Support=true：${cards.cards_x402support_true}`);
    L.push(`- 口径：来自 chainbase_agents_raw.json 的 data-URI 卡片解析，不是全量；截至快照日`);
  }
  L.push("");
  L.push("## 人工信号（脚本不自动抓新闻；每周花 5 分钟核对 radar/manual_watch.json）");
  L.push("");
  if (manual.missing || manual.error) L.push(`- ⚠️ manual_watch.json ${manual.missing ? "缺失" : "解析失败：" + manual.error}`);
  else {
    L.push(`- 需求（T3）：基线 ${manual.demand.as_of} — 付费买家 ${manual.demand.x402_paying_buyers}、月 GMV $${manual.demand.x402_monthly_gmv_usd}、头部单一卖家占比 ${manual.demand.top_seller_share_pct}%、典型买家月花 $${manual.demand.typical_buyer_month_usd}；本周有变化：${manual.demand.changed ? "是" : "否"}`);
    L.push(`- 官方（T4）：${(manual.official.items || []).join("；")}；本周有变化：${manual.official.changed ? "是" : "否"}`);
    L.push(`- 竞品（T5）：${(manual.competitors.items || []).join("；")}；本周有变化：${manual.competitors.changed ? "是" : "否"}`);
  }
  L.push("");
  L.push("## 窗口倒计时");
  L.push("");
  L.push(`- 2026-12-23 判定竞争空白窗口 ≈ 6–18 个月 → 最晚约 **${windowLatest}**（还剩 ${daysToLatest} 天）`);
  L.push("- 窗口是估计值，不是承诺；雷达只负责提示，不替代判断");
  L.push("");
  L.push("## 本周动作清单（<15 分钟）");
  L.push("");
  L.push("- [ ] 看 T1 是否 > 0：有自然调用 → 找到调用方，人工跟进");
  L.push("- [ ] 看 T2 周增速是否 ≥1%：连续两周 WARM → 可考虑加码");
  L.push("- [ ] 打开 manual_watch.json，把 T3/T4/T5 的 changed 改成本周是否看到新变化");
  L.push("- [ ] 红线自检：本周没写过「认证/可信/担保」、没碰资金池/稳定币/人民币");
  L.push("");
  L.push("## 数据来源 & 诚实标注");
  L.push("");
  L.push("- T1 来自目录 Worker KV 计数（traffic:YYYY-MM-DD），仅统计 /api/search、/api/agent/*、/api/skill/*，带 `X-Trust-Internal: 1` 的雷达/自测请求不计；KV 写入是免费额度内。");
  L.push("- T2 来自 Chainbase SQL（ethereum.transaction_logs，Registered topic0），每次执行约扣 100 credits；查的是 Ethereum 主网，不是全链。");
  L.push("- T3/T4/T5 是人工信号，脚本不做新闻判断；基线数字来自公开口径（2026-12 x402 统计）。");
  L.push("- 本雷达不宣称「可信/认证」，只做数据面板。");
  const mdPath = join(RADAR_DIR, `timing_radar_${today}.md`);
  writeFileSync(mdPath, L.join("\n") + "\n", "utf8");

  console.log("--- 时机雷达", today, "---");
  console.log("verdict:", verdict);
  for (const t of triggers) console.log(` ${t.id} [${t.status}] ${t.name}: ${t.detail}`);
  console.log("written:", mdPath);
  console.log("written:", statePath);
}

main().catch((e) => { console.error("radar failed:", e && e.stack || e); process.exit(1); });
