// CDP 读当前页面结构化 JSON（url + 全部链接 + 输入框 + 弹窗 + 认证按钮）
const BASE = "http://127.0.0.1:9222";
async function main() {
  const target = process.argv[2] || "";
  const tabs = await (await fetch(BASE + "/json")).json();
  let page = tabs.find((t) => t.type === "page" && t.url && t.url.includes("console.chainbase.com")) || tabs.find((t) => t.type === "page");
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
  if (target) { await cmd("Page.navigate", { url: target }); await wait(9000); }
  const dump = await cmd("Runtime.evaluate", {
    expression: "JSON.stringify({ url: location.href, title: document.title, text: (document.body ? document.body.innerText : '').slice(0,2500), inputs: Array.from(document.querySelectorAll('input')).map(i => i.type + '[' + (i.name||'') + ']' + (i.placeholder ? ' ~' + i.placeholder : '')), buttons: Array.from(document.querySelectorAll('a,button')).map(b => (b.textContent||'').trim()).filter(t => t && t.length < 40).filter((v,i,a)=>a.indexOf(v)===i).slice(0,30) }, null, 1)",
    returnByValue: true,
  });
  console.log(dump.result ? dump.result.result.value : JSON.stringify(dump));
  ws.close(); process.exit(0);
}
main().catch((e) => { console.error("ERR:", e.message); process.exit(1); });
