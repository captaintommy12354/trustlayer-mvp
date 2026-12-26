// CDP 稳健操作：按 URL 选 tab + 按 name 填值 + 点提交按钮 + 读结果
// 用法: node cdp_fill.js <url> <email> <password>
const BASE = "http://127.0.0.1:9222";
const esc = (s) => s.replace(/\\/g, "\\\\").replace(/'/g, "\\'").replace(/"/g, '\\"');
async function main() {
  const target = process.argv[2];
  const email = process.argv[3] || "";
  const password = process.argv[4] || "";

  // 选 tab：优先 URL 含 target 的 page，否则第一个 page
  const tabs = await (await fetch(BASE + "/json")).json();
  let page = tabs.find((t) => t.type === "page" && t.url && t.url.includes("register"));
  if (!page) page = tabs.find((t) => t.type === "page");
  if (!page) { console.error("NO PAGE TAB"); process.exit(1); }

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

  if (target) { await cmd("Page.navigate", { url: target }); await wait(9000); }

  // 按 name 填值（React 原生 setter + input/change），找不到 name 时按 type 兜底
  function fill(name, val, typeFallback) {
    const sel = typeFallback ? "input[name=\"" + esc(name) + "\"],input[type=\"" + esc(typeFallback) + "\"]" : "input[name=\"" + esc(name) + "\"]";
    const expr = "(() => { const el = document.querySelector('" + sel + "'); if (!el) return 'NO FIELD ' + " + JSON.stringify(name) + "; el.focus(); const setter = Object.getOwnPropertyDescriptor(window.HTMLInputElement.prototype, 'value').set; setter.call(el, '" + esc(val) + "'); el.dispatchEvent(new Event('input',{bubbles:true})); el.dispatchEvent(new Event('change',{bubbles:true})); return el.value; })()";
    return cmd("Runtime.evaluate", { expression: expr, returnByValue: true });
  }
  console.log("email: " + gv(await fill("email", email)));
  await wait(800);
  console.log("password: " + gv(await fill("password", password, "password")));
  await wait(1500);

  // 点 continue 按钮（真实坐标）
  const btnExpr = "(() => { const els = Array.from(document.querySelectorAll('button[type=submit],button')); const el = els.find(e => (e.textContent||'').trim().toLowerCase() === 'continue'); if (!el) return JSON.stringify({err:'NO BTN'}); el.scrollIntoView({block:'center'}); const r = el.getBoundingClientRect(); return JSON.stringify({x:r.x,y:r.y,w:r.width,h:r.height,disabled:el.disabled,aria:el.getAttribute('aria-disabled')}); })()";
  const btnRaw = await cmd("Runtime.evaluate", { expression: btnExpr, returnByValue: true });
  const btnStr = gv(btnRaw);
  console.log("按钮: " + btnStr);
  let btn = null;
  try { btn = JSON.parse(btnStr); } catch (e) {}
  if (btn && !btn.err) {
    const bx = Math.round(btn.x + btn.w / 2), by = Math.round(btn.y + btn.h / 2);
    await cmd("Input.dispatchMouseEvent", { type: "mouseMoved", x: bx, y: by });
    await cmd("Input.dispatchMouseEvent", { type: "mousePressed", x: bx, y: by, button: "left", clickCount: 1 });
    await cmd("Input.dispatchMouseEvent", { type: "mouseReleased", x: bx, y: by, button: "left", clickCount: 1 });
    await wait(9000);
  }

  const dump = await cmd("Runtime.evaluate", {
    expression: "JSON.stringify({ url: location.href, title: document.title, text: (document.body ? document.body.innerText : '').slice(0,3000), inputs: Array.from(document.querySelectorAll('input')).map(i => i.type + '[' + (i.name||'') + ']' + (i.value ? '=' + i.value.slice(0,10) : '')), buttons: Array.from(document.querySelectorAll('a,button')).map(b => (b.textContent||'').trim()).filter(t => t && t.length < 40).filter((v,i,a)=>a.indexOf(v)===i).slice(0,30) }, null, 1)",
    returnByValue: true,
  });
  console.log("=== RESULT ===\n" + (dump.result ? dump.result.result.value : JSON.stringify(dump)));
  ws.close(); process.exit(0);
}
main().catch((e) => { console.error("ERR:", e.message); process.exit(1); });
