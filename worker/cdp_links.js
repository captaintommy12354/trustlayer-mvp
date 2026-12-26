// 读当前页面所有链接 + 导航项，找 API key / settings 入口
const BASE = "http://127.0.0.1:9222";
async function main() {
  const tabs = await (await fetch(BASE + "/json")).json();
  const page = tabs.find((t) => t.type === "page" && t.url && t.url.includes("console.chainbase.com")) || tabs.find((t) => t.type === "page");
  const ws = new WebSocket(page.webSocketDebuggerUrl);
  let id = 0; const pending = new Map();
  const open = new Promise((r) => (ws.onopen = r));
  ws.onmessage = (e) => { const m = JSON.parse(e.data); if (m.id && pending.has(m.id)) { pending.get(m.id)(m); pending.delete(m.id); } };
  function cmd(method, params = {}) {
    return new Promise((res, rej) => { const i = ++id; pending.set(i, res); ws.send(JSON.stringify({ id: i, method, params })); setTimeout(() => { if (pending.has(i)) { pending.delete(i); rej(new Error("timeout " + method)); } }, 30000); });
  }
  await open;
  await cmd("Page.enable"); await cmd("Runtime.enable");
  const expr = "JSON.stringify({ url: location.href, links: Array.from(document.querySelectorAll('a[href]')).map(a => (a.textContent||'').trim().slice(0,30) + ' => ' + a.href).filter((v,i,arr) => arr.indexOf(v) === i).slice(0,60), navText: Array.from(document.querySelectorAll('nav a, nav button, [class*=nav] a')).map(a => (a.textContent||'').trim()).filter(Boolean).slice(0,40) }, null, 1)";
  const r = await cmd("Runtime.evaluate", { expression: expr, returnByValue: true });
  console.log(r.result ? r.result.result.value : JSON.stringify(r));
  ws.close(); process.exit(0);
}
main().catch((e) => { console.error("ERR:", e.message); process.exit(1); });
