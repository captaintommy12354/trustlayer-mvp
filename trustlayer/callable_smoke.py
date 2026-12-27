"""callable_smoke.py — 对 3 个实测为 mcp_endpoint 的 agent 做「只读 tool 真调一次」的冒烟。

只调用只读工具（查询/报告），不涉及任何写操作、不付款、不注册。
输出 data/callable_smoke.json，并把结果摘要打印出来。

用法：python -m trustlayer.callable_smoke
"""
import datetime
import json
import os
import time

from trustlayer.callable_agents import fetch, parse_all_json

BASE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DATA = os.path.join(BASE, "data")

# (agent_id, tool, args) — 都是只读 / 不花钱的调用
CALLS = [
    ("26433", "checkAvailability", {"name": "trustlayer-probe-20261228.eth"}),
    ("26433", "getRegistrationPrice", {"name": "trustlayer-probe-20261228.eth", "years": 1}),
    ("29402", "search_ens_names", {"query": "ai agent"}),
    ("10841", "generate_report", {"topic": "What is ERC-8004?"}),
]

HDR = {"Content-Type": "application/json", "Accept": "application/json, text/event-stream"}


def call_tool(ep, tool, args):
    t0 = time.time()
    init = {"jsonrpc": "2.0", "id": 1, "method": "initialize",
            "params": {"protocolVersion": "2025-03-26", "capabilities": {},
                       "clientInfo": {"name": "trust-callable-smoke", "version": "0.1"}}}
    r0 = fetch(ep, "POST", data=json.dumps(init).encode(), headers=HDR, timeout=20, max_bytes=200000)
    sid = (r0.get("headers") or {}).get("mcp-session-id")
    hdr = dict(HDR)
    if sid:
        hdr["Mcp-Session-Id"] = sid
    if r0.get("http_status") == 200:
        # some servers want the initialized notification; ignore errors on it
        fetch(ep, "POST", data=json.dumps({"jsonrpc": "2.0", "method": "notifications/initialized"}).encode(),
              headers=hdr, timeout=10, max_bytes=1000)
    body = {"jsonrpc": "2.0", "id": 3, "method": "tools/call",
            "params": {"name": tool, "arguments": args}}
    r = fetch(ep, "POST", data=json.dumps(body).encode(), headers=hdr, timeout=90, max_bytes=400000)
    ms = int((time.time() - t0) * 1000)
    objs = parse_all_json(r.get("body"))
    out = {"http_status": r.get("http_status"), "http_error": r.get("error"), "ms": ms, "raw_len": len(r.get("body") or "")}
    msg = None
    for o in reversed(objs):
        if isinstance(o, dict) and ("result" in o or "error" in o):
            msg = o
            break
    if msg is None:
        out.update({"ok": False, "error": "no JSON-RPC response in body (first 300 chars): " + (r.get("body") or "")[:300]})
        return out
    if "error" in msg:
        out.update({"ok": False, "error": json.dumps(msg["error"], ensure_ascii=False)[:600]})
        return out
    res = msg.get("result") or {}
    is_error = bool(res.get("isError"))
    texts = []
    for c in (res.get("content") or []):
        if isinstance(c, dict) and c.get("type") == "text":
            texts.append(c.get("text") or "")
    text = "\n".join(texts)
    out.update({"ok": not is_error, "isError": is_error, "result_preview": text[:1200], "result_len": len(text)})
    if isinstance(res.get("structuredContent"), (dict, list)):
        out["structured_preview"] = json.dumps(res["structuredContent"], ensure_ascii=False)[:1200]
    return out


def main():
    agents = json.load(open(os.path.join(DATA, "callable_agents.json"), encoding="utf-8")).get("agents", [])
    by_id = {str(a.get("agent_id")): a for a in agents}
    results = []
    for aid, tool, args in CALLS:
        a = by_id.get(aid) or {}
        ep = a.get("endpoint")
        if not ep:
            continue
        rec = {"agent_id": aid, "name": a.get("name"), "endpoint": ep, "tool": tool, "args": args}
        try:
            rec.update(call_tool(ep, tool, args))
        except Exception as e:  # noqa: BLE001
            rec.update({"ok": False, "error": str(e)[:300]})
        results.append(rec)
        print(aid, tool, "->", rec.get("ok"), rec.get("http_status"), rec.get("ms"), (rec.get("result_preview") or rec.get("error") or "")[:300].replace("\n", " "))
    out = {
        "generated_at": datetime.datetime.now(datetime.timezone.utc).isoformat(),
        "method": "MCP JSON-RPC over HTTP: initialize -> notifications/initialized -> tools/call (read-only tools only; no payment, no writes)",
        "note": "a tool call that returns a result is stronger than tools/list: it proves the server executes the tool for an anonymous caller at this moment. Not a quality or safety review.",
        "calls": results,
    }
    p = os.path.join(DATA, "callable_smoke.json")
    with open(p, "w", encoding="utf-8") as fh:
        json.dump(out, fh, ensure_ascii=False, indent=1)
    print("wrote", p)


if __name__ == "__main__":
    main()
