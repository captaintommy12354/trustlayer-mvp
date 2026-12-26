// Chainbase Data Cloud SQL API (new, Alpha) client
// 用法:
//   node cb_sql.js "SELECT 1 AS ok"
//   node cb_sql.js --file q.sql --out result.json
//   node cb_sql.js --status <execution_id>
//   node cb_sql.js --results <execution_id>
// 读取 worker/.chainbase.env 的 CHAINBASE_API_KEY
const fs = require("fs");
const path = require("path");
const BASE = "https://api.chainbase.com/api/v1";

function loadKey() {
  const text = fs.readFileSync(path.join(__dirname, ".chainbase.env"), "utf8");
  const m = text.match(/^CHAINBASE_API_KEY=(.+)$/m);
  if (!m) throw new Error("CHAINBASE_API_KEY not found");
  return m[1].trim();
}

async function req(method, urlPath, body) {
  let lastErr;
  for (let attempt = 1; attempt <= 5; attempt++) {
    try {
      const res = await fetch(BASE + urlPath, {
        method,
        headers: { "X-API-KEY": loadKey(), "Content-Type": "application/json; charset=utf-8" },
        body: body ? JSON.stringify(body) : undefined,
      });
      const text = await res.text();
      let json = null; try { json = JSON.parse(text); } catch (e) {}
      if (res.status === 429) {
        const h = {};
        for (const [k, v] of res.headers) if (/rate|retry|limit|reset|remaining/i.test(k)) h[k] = v;
        console.log("429 (attempt " + attempt + ") headers:", JSON.stringify(h), "-> wait 20s");
        if (attempt < 5) { await new Promise((r) => setTimeout(r, 20000)); continue; }
      }
      return { status: res.status, text, json };
    } catch (e) {
      lastErr = e;
      const code = e.cause ? (e.cause.code || e.cause.message) : e.message;
      console.log("network error attempt " + attempt + ": " + code);
      await new Promise((r) => setTimeout(r, 4000 * attempt));
    }
  }
  throw lastErr;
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

const sleep = (ms) => new Promise((r) => setTimeout(r, ms));

async function waitAndGet(execId, outFile) {
  console.log("execution id:", execId);
  for (let i = 0; i < 90; i++) {
    await sleep(2000);
    const st = await req("GET", "/execution/" + execId + "/status");
    let stJson = st.json;
    let stArr = stJson && Array.isArray(stJson.data) ? stJson.data : [];
    let status = stArr.length && stArr[0].status ? String(stArr[0].status).toUpperCase() : "";
    if (i % 3 === 0) console.log("status:", status, (stArr[0] && stArr[0].progress !== undefined) ? ("progress " + stArr[0].progress) : "", (stArr[0] && stArr[0].message) ? String(stArr[0].message).slice(0, 300) : "");
    if (status === "FINISHED") break;
    if (status === "FAILED" || status === "CANCELLED" || status === "ERROR") { console.log("QUERY FAILED:", st.text.slice(0, 1000)); }
  }
  const rs = await req("GET", "/execution/" + execId + "/results");
  console.log("results HTTP", rs.status, "len", rs.text.length);
  console.log(rs.text.slice(0, 3000));
  if (outFile) { fs.writeFileSync(outFile, rs.text); console.log("saved ->", outFile); }
  return rs.text;
}

async function main() {
  const args = process.argv.slice(2);
  if (args[0] === "--status") { const r = await req("GET", "/execution/" + args[1] + "/status"); console.log(r.status, r.text.slice(0, 2000)); return; }
  if (args[0] === "--results") { const r = await req("GET", "/execution/" + args[1] + "/results"); console.log(r.status, "len", r.text.length); console.log(r.text.slice(0, 3000)); const oi = args.indexOf("--out"); if (oi >= 0) { fs.writeFileSync(args[oi + 1], r.text); console.log("saved ->", args[oi + 1]); } return; }
  let sql; const outIdx = args.indexOf("--out"); const outFile = outIdx >= 0 ? args[outIdx + 1] : null;
  if (args[0] === "--file") sql = fs.readFileSync(args[1], "utf8").replace(/^\uFEFF/, ""); else sql = args[0];
  const t0 = Date.now();
  const r = await req("POST", "/query/execute", { sql });
  console.log("execute HTTP", r.status, "time", ((Date.now() - t0) / 1000).toFixed(1) + "s", "len", r.text.length);
  console.log(r.text.slice(0, 1500));
  const id = r.json ? findExecutionId(r.json) : null;
  if (id) await waitAndGet(id, outFile);
  else console.log("(no execution id found; raw saved only)");
}
main().catch((e) => { console.error("ERR", e.message, e.cause ? (e.cause.code || e.cause.message) : ""); process.exit(1); });
