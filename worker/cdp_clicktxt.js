// 点击包含指定文本的元素（任意 tag），el.click() 优先，坐标兜底
// 用法: node cdp_clicktxt.js <text> [waitMs]
const BASE = "http://127.0.0.1:9222";
const esc = (s) => s.replace(/\\/g, "\\\\").replace(/'/g, "\\'").replace(/"/g, '\\"');
async function main() {
  const text = process.argv[2];
  const waitMs = parseInt(process.argv[3] || "6000", 10);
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

  const findExpr = "(() => { const all = Array.from(document.querySelectorAll('*')); const el = all.filter(e => (e.textContent||'').trim() === '" + esc(text) + "' && e.children.length === 0).slice(-1)[0] || all.filter(e => (e.textContent||'').includes('" + esc(text) + "') && (e.tagName==='TD'||e.tagName==='SPAN'||e.tagName==='A'||e.tagName==='BUTTON')).slice(0,1)[0]; if (!el) return JSON.stringify({err:'NOT FOUND'}); const r = el.getBoundingClientRect(); return JSON.stringify({tag: el.tagName, cls: String(el.className||'').slice(0,50), x:r.x, y:r.y, w:r.width, h:r.height}); })()";
  const boxStr = gv(await cmd("Runtime.evaluate", { expression: findExpr, returnByValue: true }));
  let box = null; try { box = JSON.parse(boxStr); } catch (e) {}
  console.log("目标: " + boxStr);
  if (box && !box.err) {
    // 真实鼠标点击该元素中心（React 表格行通常监听真实点击）
    const cx = Math.round(box.x + box.w / 2), cy = Math.round(box.y + box.h / 2);
    await cmd("Input.dispatchMouseEvent", { type: "mouseMoved", x: cx, y: cy });
    await cmd("Input.dispatchMouseEvent", { type: "mousePressed", x: cx, y: cy, button: "left", clickCount: 1 });
    await cmd("Input.dispatchMouseEvent", { type: "mouseReleased", x: cx, y: cy, button: "left", clickCount: 1 });
    await wait(waitMs);
  }
  const dump = await cmd("Runtime.evaluate", {
    expression: "JSON.stringify({ url: location.href, title: document.title, text: (document.body ? document.body.innerText : '').slice(0,2500) }, null, 1)",
    returnByValue: true,
  });
  console.log("=== RESULT ===\n" + (dump.result ? dump.result.result.value : JSON.stringify(dump)));
  ws.close(); process.exit(0);
}
main().catch((e) => { console.error("ERR:", e.message); process.exit(1); });
