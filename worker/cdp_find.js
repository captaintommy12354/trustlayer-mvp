// 找包含指定文本的元素，输出 tag/class/html/href/onclick
// 用法: node cdp_find.js <text>
const BASE = "http://127.0.0.1:9222";
const esc = (s) => s.replace(/\\/g, "\\\\").replace(/'/g, "\\'").replace(/"/g, '\\"');
async function main() {
  const text = process.argv[2];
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
  const expr = "(() => { const all = Array.from(document.querySelectorAll('tr,td,a,button,[class*=project i],[class*=row i],[role=row],[role=button]')); const matches = all.filter(e => (e.textContent||'').includes('" + esc(text) + "')).slice(0,8); return JSON.stringify(matches.map(e => ({ tag: e.tagName, cls: String(e.className||'').slice(0,70), html: e.outerHTML.slice(0,300), href: e.getAttribute ? (e.getAttribute('href')||'') : '', role: e.getAttribute ? (e.getAttribute('role')||'') : '' })), null, 1); })()";
  const r = await cmd("Runtime.evaluate", { expression: expr, returnByValue: true });
  console.log(r.result ? r.result.result.value : JSON.stringify(r));
  ws.close(); process.exit(0);
}
main().catch((e) => { console.error("ERR:", e.message); process.exit(1); });
