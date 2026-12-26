// CDP 操作：navigate + 用 Input.dispatchMouseEvent 真实点击 + 读跳转后页面
const BASE = "http://127.0.0.1:9222";
async function main() {
  const target = process.argv[2] || "https://platform.chainbase.com/";
  const clickText = process.argv[3] || "";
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
  const gv = (o) => (o && o.result && o.result.result ? o.result.result.value : o && o.result ? o.result : o);
  await open;
  await cmd("Page.enable"); await cmd("Runtime.enable"); await cmd("Input.enable");
  await cmd("Page.navigate", { url: target }); await wait(9000);
  if (clickText) {
    const boxExpr = "(() => { const els = Array.from(document.querySelectorAll('a,button,[role=button]')); const el = els.find(e => (e.textContent||'').trim().toLowerCase() === '" + clickText.toLowerCase() + "') || els.find(e => (e.textContent||'').trim().toLowerCase().includes('" + clickText.toLowerCase() + "')); if (!el) return null; el.scrollIntoView({block:'center'}); return JSON.stringify({ x: el.getBoundingClientRect().x, y: el.getBoundingClientRect().y, w: el.getBoundingClientRect().width, h: el.getBoundingClientRect().height }); })()";
    const boxRaw = await cmd("Runtime.evaluate", { expression: boxExpr, returnByValue: true });
    const box = JSON.parse(gv(boxRaw) || "null");
    if (!box) { console.log("点击目标未找到: " + clickText); }
    else {
      const cx = Math.round(box.x + box.w / 2), cy = Math.round(box.y + box.h / 2);
      await cmd("Input.dispatchMouseEvent", { type: "mouseMoved", x: cx, y: cy });
      await cmd("Input.dispatchMouseEvent", { type: "mousePressed", x: cx, y: cy, button: "left", clickCount: 1 });
      await cmd("Input.dispatchMouseEvent", { type: "mouseReleased", x: cx, y: cy, button: "left", clickCount: 1 });
      console.log("真实点击: " + clickText + " @ (" + cx + "," + cy + ")");
      await wait(6000);
    }
  }
  const dump = await cmd("Runtime.evaluate", {
    expression: "JSON.stringify({ url: location.href, iframes: Array.from(document.querySelectorAll('iframe')).map(f => f.src).filter(Boolean), googleImgs: Array.from(document.querySelectorAll('img')).map(i => i.src).filter(s => /google|g-\\d|sso|assets\\/google/i.test(s||'')), wideModal: Array.from(document.querySelectorAll('[class*=login i],[class*=auth i],[class*=signup i],[class*=modal i],[class*=portal i],[role=dialog]')).map(c => (c.innerText||'').slice(0,300)).filter(Boolean).slice(0,5), bodyTail: Array.from(document.body.children).slice(-4).map(c => c.tagName + '.' + String(c.className||'').slice(0,50) + ' | ' + (c.innerText||'').slice(0,180)).join('\\n') }, null, 1)",
    returnByValue: true,
  });
  console.log(dump.result ? dump.result.result.value : JSON.stringify(dump));
  ws.close(); process.exit(0);
}
main().catch((e) => { console.error("ERR:", e.message); process.exit(1); });
