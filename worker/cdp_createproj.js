// 填项目弹窗（Name/Description）+ 点 Create，读结果（含 API Key）
// 用法: node cdp_createproj.js <name> <description>
const BASE = "http://127.0.0.1:9222";
const esc = (s) => s.replace(/\\/g, "\\\\").replace(/'/g, "\\'").replace(/"/g, '\\"');
async function main() {
  const name = process.argv[2] || "trust-erc8004";
  const desc = process.argv[3] || "ERC-8004 agent registration query";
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

  // 填弹窗内两个 input（按 placeholder 区分）
  const fillExpr = "(() => { const inputs = Array.from(document.querySelectorAll('input')); const nameEl = inputs.find(i => (i.placeholder||'').toLowerCase().includes('my first project')) || inputs[0]; const descEl = inputs.find(i => (i.placeholder||'').toLowerCase() === 'optional') || inputs[1]; const setter = Object.getOwnPropertyDescriptor(window.HTMLInputElement.prototype, 'value').set; if (nameEl) { nameEl.focus(); setter.call(nameEl, '" + esc(name) + "'); nameEl.dispatchEvent(new Event('input',{bubbles:true})); nameEl.dispatchEvent(new Event('change',{bubbles:true})); } if (descEl) { descEl.focus(); setter.call(descEl, '" + esc(desc) + "'); descEl.dispatchEvent(new Event('input',{bubbles:true})); descEl.dispatchEvent(new Event('change',{bubbles:true})); } return JSON.stringify({ name: nameEl ? nameEl.value : null, desc: descEl ? descEl.value : null }); })()";
  console.log("填值: " + gv(await cmd("Runtime.evaluate", { expression: fillExpr, returnByValue: true })));
  await wait(1500);

  // 点 Create（el.click，更可靠）
  const btnExpr = "(() => { const els = Array.from(document.querySelectorAll('button')); const el = els.find(e => (e.textContent||'').trim().toLowerCase() === 'create'); if (!el) return 'NO BTN'; el.click(); return 'clicked'; })()";
  console.log("按钮: " + gv(await cmd("Runtime.evaluate", { expression: btnExpr, returnByValue: true })));
  await wait(9000);

  const dump = await cmd("Runtime.evaluate", {
    expression: "JSON.stringify({ url: location.href, title: document.title, text: (document.body ? document.body.innerText : '').slice(0,3000) }, null, 1)",
    returnByValue: true,
  });
  console.log("=== RESULT ===\n" + (dump.result ? dump.result.result.value : JSON.stringify(dump)));
  ws.close(); process.exit(0);
}
main().catch((e) => { console.error("ERR:", e.message); process.exit(1); });
