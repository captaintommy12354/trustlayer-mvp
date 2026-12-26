// CDP 客户端：直连本机 Chrome 9222，导航 + 读页面文字（不依赖 DSH 配置）
const BASE = "http://127.0.0.1:9222";
const TARGET = process.argv[2] || "https://console.chainbase.com";

async function main() {
  const tabs = await (await fetch(BASE + "/json")).json();
  let page = tabs.find((t) => t.type === "page");
  if (!page) {
    // 新开一个 page target
    const created = await (await fetch(BASE + "/json/new?about:blank", { method: "PUT" })).json();
    page = created;
  }
  const ws = new WebSocket(page.webSocketDebuggerUrl);
  let id = 0;
  const pending = new Map();
  const open = new Promise((res) => (ws.onopen = res));
  ws.onmessage = (e) => {
    const m = JSON.parse(e.data);
    if (m.id && pending.has(m.id)) { pending.get(m.id)(m); pending.delete(m.id); }
  };
  function cmd(method, params = {}) {
    return new Promise((resolve, reject) => {
      const i = ++id; pending.set(i, resolve);
      ws.send(JSON.stringify({ id: i, method, params }));
      setTimeout(() => { if (pending.has(i)) { pending.delete(i); reject(new Error("timeout " + method)); } }, 30000);
    });
  }
  await open;
  await cmd("Page.enable");
  await cmd("Runtime.enable");
  await cmd("Page.navigate", { url: TARGET });
  await new Promise((r) => setTimeout(r, 12000));
  const title = await cmd("Runtime.evaluate", { expression: "document.title", returnByValue: true });
  const href = await cmd("Runtime.evaluate", { expression: "location.href", returnByValue: true });
  const htmlLen = await cmd("Runtime.evaluate", { expression: "document.documentElement ? document.documentElement.innerHTML.length : 0", returnByValue: true });
  const text = await cmd("Runtime.evaluate", { expression: "document.body ? document.body.innerText.slice(0, 3000) : '(no body)'", returnByValue: true });
  const inputs = await cmd("Runtime.evaluate", {
    expression: "Array.from(document.querySelectorAll('input')).map(e => e.type + '[' + (e.name||'') + ']' + (e.id?'@'+e.id:'') + (e.placeholder?' ph~'+e.placeholder:'')).join('\\n') + '\\n--- BUTTONS ---\\n' + Array.from(document.querySelectorAll('button,[role=button],a')).map(e => (e.textContent||e.innerText||'').trim()).filter(t => t && t.length < 40 && /sign|log|google|email|account|register|continue|create|start|verify/i.test(t)).filter((v,i,arr)=>arr.indexOf(v)===i).join('\\n')",
    returnByValue: true,
  });
  const gv = (o) => (o && o.result && o.result.result ? o.result.result.value : o && o.result ? o.result : o);
  console.log("=== TITLE ===\n" + gv(title));
  console.log("=== URL ===\n" + gv(href));
  console.log("=== HTML LEN ===\n" + gv(htmlLen));
  console.log("=== TEXT (前2500) ===\n" + gv(text));
  console.log("=== 输入框/按钮 ===\n" + gv(inputs));
  ws.close();
  process.exit(0);
}
main().catch((e) => { console.error("ERR:", e.message); process.exit(1); });
