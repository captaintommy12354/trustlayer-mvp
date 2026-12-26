// 通用 CDP eval：node cdp_eval.js <expressionFile 或 expression> [--nav URL] [--wait ms]
const fs = require("fs");
const BASE = "http://127.0.0.1:9222";
async function main() {
  let expr = process.argv[2] || "document.title";
  let nav = null, waitMs = 2000;
  for (let i = 3; i < process.argv.length; i++) {
    if (process.argv[i] === "--nav") nav = process.argv[++i];
    else if (process.argv[i] === "--wait") waitMs = parseInt(process.argv[++i], 10);
  }
  if (fs.existsSync(expr)) expr = fs.readFileSync(expr, "utf8");
  const tabs = await (await fetch(BASE + "/json")).json();
  const page = tabs.find((t) => t.type === "page" && t.url && t.url.includes("console.chainbase.com")) || tabs.find((t) => t.type === "page");
  const ws = new WebSocket(page.webSocketDebuggerUrl);
  let id = 0; const pending = new Map();
  const open = new Promise((r) => (ws.onopen = r));
  ws.onmessage = (e) => { const m = JSON.parse(e.data); if (m.id && pending.has(m.id)) { pending.get(m.id)(m); pending.delete(m.id); } };
  function cmd(method, params = {}) {
    return new Promise((res, rej) => { const i = ++id; pending.set(i, res); ws.send(JSON.stringify({ id: i, method, params })); setTimeout(() => { if (pending.has(i)) { pending.delete(i); rej(new Error("timeout " + method)); } }, 30000); });
  }
  const wait = (ms) => new Promise((r) => setTimeout(r, ms));
  await open;
  await cmd("Page.enable"); await cmd("Runtime.enable");
  if (nav) { await cmd("Page.navigate", { url: nav }); await wait(waitMs); }
  const r = await cmd("Runtime.evaluate", { expression: expr, returnByValue: true, awaitPromise: true });
  if (r.result && r.result.exceptionDetails) console.log("EXCEPTION: " + JSON.stringify(r.result.exceptionDetails).slice(0, 800));
  console.log(r.result && r.result.result ? (r.result.result.value !== undefined ? r.result.result.value : JSON.stringify(r.result.result)) : JSON.stringify(r));
  ws.close(); process.exit(0);
}
main().catch((e) => { console.error("ERR:", e.message); process.exit(1); });
