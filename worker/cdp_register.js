// Chainbase 注册专用：填 email → blur 触发校验 → 等密码框 → 填密码 → 提交
// 用法: node cdp_register.js <email> <password>
const BASE = "http://127.0.0.1:9222";
const esc = (s) => s.replace(/\\/g, "\\\\").replace(/'/g, "\\'").replace(/"/g, '\\"');
async function main() {
  const email = process.argv[2];
  const password = process.argv[3];
  const tabs = await (await fetch(BASE + "/json")).json();
  const page = tabs.find((t) => t.type === "page" && t.url && t.url.includes("register")) || tabs.find((t) => t.type === "page");
  const ws = new WebSocket(page.webSocketDebuggerUrl);
  let id = 0; const pending = new Map();
  const open = new Promise((r) => (ws.onopen = r));
  ws.onmessage = (e) => { const m = JSON.parse(e.data); if (m.id && pending.has(m.id)) { pending.get(m.id)(m); pending.delete(m.id); } };
  function cmd(method, params = {}) {
    return new Promise((res, rej) => { const i = ++id; pending.set(i, res); ws.send(JSON.stringify({ id: i, method, params })); setTimeout(() => { if (pending.has(i)) { pending.delete(i); rej(new Error("timeout " + method)); } }, 30000); });
  }
  const wait = (ms) => new Promise((r) => setTimeout(r, ms));
  const gv = (o) => (o && o.result && o.result.result ? o.result.result.value : o && o.result ? o.result : o);
  const setInput = (sel, val) => cmd("Runtime.evaluate", {
    expression: "(() => { const el = document.querySelector('" + sel + "'); if (!el) return 'NO FIELD ' + " + JSON.stringify(sel) + "; el.focus(); const setter = Object.getOwnPropertyDescriptor(window.HTMLInputElement.prototype, 'value').set; setter.call(el, '" + esc(val) + "'); el.dispatchEvent(new Event('input',{bubbles:true})); el.dispatchEvent(new Event('change',{bubbles:true})); return el.value; })()",
    returnByValue: true,
  });

  await open;
  await cmd("Page.enable"); await cmd("Runtime.enable");
  await cmd("Page.navigate", { url: "https://console.chainbase.com/register" });
  await wait(9000);

  console.log("email: " + gv(await setInput('input[name="email"]', email)));
  // blur 触发校验，渲染密码框
  await cmd("Runtime.evaluate", { expression: "(() => { const el = document.querySelector('input[name=\"email\"]'); if (el) { el.blur(); el.dispatchEvent(new Event('blur',{bubbles:true})); } return 'blurred'; })()", returnByValue: true });
  await wait(4000);

  // 等密码框出现
  let passField = null;
  for (let i = 0; i < 6; i++) {
    const chk = await cmd("Runtime.evaluate", { expression: "document.querySelectorAll('input[type=password]').length", returnByValue: true });
    if (gv(chk) === "1") { passField = 'input[type="password"]'; break; }
    await wait(1500);
  }
  if (!passField) {
    console.log("密码框始终未出现，当前输入框: " + gv(await cmd("Runtime.evaluate", { expression: "JSON.stringify(Array.from(document.querySelectorAll('input')).map(i=>i.name+'/'+i.type))", returnByValue: true })));
  } else {
    console.log("password: " + gv(await setInput(passField, password)));
    await wait(1500);
  }

  // 点 continue
  const btnExpr = "(() => { const els = Array.from(document.querySelectorAll('button[type=submit],button')); const el = els.find(e => (e.textContent||'').trim().toLowerCase() === 'continue'); if (!el) return JSON.stringify({err:'NO BTN'}); el.scrollIntoView({block:'center'}); const r = el.getBoundingClientRect(); return JSON.stringify({x:r.x,y:r.y,w:r.width,h:r.height,disabled:el.disabled}); })()";
  const btnStr = gv(await cmd("Runtime.evaluate", { expression: btnExpr, returnByValue: true }));
  let btn = null; try { btn = JSON.parse(btnStr); } catch (e) {}
  console.log("按钮: " + btnStr);
  if (btn && !btn.err) {
    const bx = Math.round(btn.x + btn.w / 2), by = Math.round(btn.y + btn.h / 2);
    await cmd("Input.dispatchMouseEvent", { type: "mouseMoved", x: bx, y: by });
    await cmd("Input.dispatchMouseEvent", { type: "mousePressed", x: bx, y: by, button: "left", clickCount: 1 });
    await cmd("Input.dispatchMouseEvent", { type: "mouseReleased", x: bx, y: by, button: "left", clickCount: 1 });
    await wait(10000);
  }

  const dump = await cmd("Runtime.evaluate", {
    expression: "JSON.stringify({ url: location.href, title: document.title, text: (document.body ? document.body.innerText : '').slice(0,3000), inputs: Array.from(document.querySelectorAll('input')).map(i => i.type + '[' + (i.name||'') + ']'), buttons: Array.from(document.querySelectorAll('a,button')).map(b => (b.textContent||'').trim()).filter(t => t && t.length < 40).filter((v,i,a)=>a.indexOf(v)===i).slice(0,30) }, null, 1)",
    returnByValue: true,
  });
  console.log("=== RESULT ===\n" + (dump.result ? dump.result.result.value : JSON.stringify(dump)));
  ws.close(); process.exit(0);
}
main().catch((e) => { console.error("ERR:", e.message); process.exit(1); });
