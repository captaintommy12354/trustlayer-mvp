// 点 New Project（el.click）+ 等 + 读完整文本/弹窗/输入框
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
  const wait = (ms) => new Promise((r) => setTimeout(r, ms));
  const gv = (o) => (o && o.result && o.result.result ? o.result.result.value : o && o.result ? o.result : o);
  await open;
  await cmd("Page.enable"); await cmd("Runtime.enable");
  const click = await cmd("Runtime.evaluate", {
    expression: "(() => { const el = Array.from(document.querySelectorAll('button')).find(b => (b.textContent||'').trim().toLowerCase() === 'new project'); if (!el) return 'NO BTN'; el.click(); return 'clicked'; })()",
    returnByValue: true,
  });
  console.log("click: " + gv(click));
  await wait(4000);
  const dump = await cmd("Runtime.evaluate", {
    expression: "JSON.stringify({ url: location.href, text: document.body ? document.body.innerText.slice(0,2500) : '', inputs: Array.from(document.querySelectorAll('input')).map(i => i.type + '[' + (i.name||'') + ']' + (i.placeholder ? '~' + i.placeholder : '')), dialogs: Array.from(document.querySelectorAll('[role=dialog],.semi-modal,[class*=modal i],[class*=drawer i]')).map(d => (d.innerText||'').slice(0,300)).filter(Boolean) }, null, 1)",
    returnByValue: true,
  });
  console.log(dump.result ? dump.result.result.value : JSON.stringify(dump));
  ws.close(); process.exit(0);
}
main().catch((e) => { console.error("ERR:", e.message); process.exit(1); });
