// 读指定文本元素的 outerHTML / href / onclick（不点击）
// 用法: node cdp_read.js <text>
const BASE = "http://127.0.0.1:9222";
const esc = (s) => s.replace(/\\/g, "\\\\").replace(/'/g, "\\'").replace(/"/g, '\\"');
async function main() {
  const text = process.argv[2];
  const tabs = await (await fetch(BASE + "/json")).json();
  const page = tabs.find((t) => t.type === "page") || tabs.find((t) => t.type === "page");
  const ws = new WebSocket(page.webSocketDebuggerUrl);
  let id = 0; const pending = new Map();
  const open = new Promise((r) => (ws.onopen = r));
  ws.onmessage = (e) => { const m = JSON.parse(e.data); if (m.id && pending.has(m.id)) { pending.get(m.id)(m); pending.delete(m.id); } };
  function cmd(method, params = {}) {
    return new Promise((res, rej) => { const i = ++id; pending.set(i, res); ws.send(JSON.stringify({ id: i, method, params })); setTimeout(() => { if (pending.has(i)) { pending.delete(i); rej(new Error("timeout " + method)); } }, 30000); });
  }
  const wait = (ms) => new Promise((r) => setTimeout(r, ms));
  const gv = (o) => (o && o.result && o.result.result ? o.result.result.value : o && o.result ? o.result : o);
  await open;
  await cmd("Page.enable"); await cmd("Runtime.enable");
  const expr = "(() => { const els = Array.from(document.querySelectorAll('a,button,[role=link],[role=button]')); const el = els.find(e => (e.textContent||'').trim().toLowerCase().includes('" + esc(text.toLowerCase()) + "')); if (!el) return 'NOT FOUND ' + " + JSON.stringify(text) + "; return JSON.stringify({ tag: el.tagName, href: el.getAttribute('href')||'', onclick: el.getAttribute('onclick')||'', html: el.outerHTML.slice(0,300), rect: JSON.stringify(el.getBoundingClientRect()) }); })()";
  const r = await cmd("Runtime.evaluate", { expression: expr, returnByValue: true });
  console.log(gv(r));
  ws.close(); process.exit(0);
}
main().catch((e) => { console.error("ERR:", e.message); process.exit(1); });
