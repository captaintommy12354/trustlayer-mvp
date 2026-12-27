"""
TRUST · Callable Brief（一页纸）生成器
======================================
输入一个需求（中文/英文都行），从已实测的 clean 代理（data/callable_agents.json）里匹配
「机器可调用」的候选，输出一页纸：能做什么、怎么调用（可直接复制的 curl）、多少钱、
实测证据、reviewer 数、以及我们的探测耗时（省时间的量化）。

用法：
  python -m trustlayer.callable_brief "ENS 注册"
  python -m trustlayer.callable_brief "token security scan" --top 3
  python -m trustlayer.callable_brief --json "ENS 注册"
  python -m trustlayer.callable_brief "ENS 注册" --save "radar/briefs/20261228_ens.md"
"""
import os
import re
import sys
import json
import datetime

if hasattr(sys.stdout, "reconfigure"):
    try:
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    except Exception:
        pass

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
DATA = os.path.join(ROOT, "data")
OUT_FILE = os.path.join(DATA, "callable_agents.json")

STOP = set("the and for with that this from your you are can need want a an to of in on is it my me i we or by be as at how what get make use using via all any some please help which one have has do does".split())

KIND_LABEL = {
    "mcp_endpoint": "MCP endpoint (JSON-RPC 2.0) — tools/list returned",
    "a2a_agent_card": "A2A agent card (JSON) — standard discovery card",
    "x402_paywalled": "x402 paywalled endpoint — HTTP 402 observed, price decoded from payment-required",
    "json_api": "JSON API — HTTP 200 structured JSON",
}


def tokenize_need(s):
    out = []
    for w in re.split(r"[^a-z0-9\u4e00-\u9fff]+", (s or "").lower()):
        if len(w) < 2:
            continue
        if re.fullmatch(r"[\u4e00-\u9fff]+", w) and len(w) > 2:
            for i in range(len(w) - 1):
                bg = w[i:i + 2]
                if bg not in out:
                    out.append(bg)
        elif w not in STOP and w not in out:
            out.append(w)
    return out[:12]


def term_hits(term, hay):
    if re.fullmatch(r"[a-z0-9]+", term) and len(term) <= 4:
        return re.search(r"(^|[^a-z0-9])" + re.escape(term) + r"([^a-z0-9]|$)", hay) is not None
    return term in hay


def rank(agents, need):
    terms = tokenize_need(need)
    scored = []
    for a in agents:
        if not a.get("callable"):
            continue
        hay = " ".join([a.get("name") or "", a.get("capability") or "", " ".join(a.get("needs") or [])]).lower()
        hit = [t for t in terms if term_hits(t, hay)]
        if hit:
            scored.append({"agent": a, "score": len(hit), "terms": hit, "of": len(terms)})
    scored.sort(key=lambda x: (-x["score"], -(x["agent"].get("fb_reviewers") or 0), x["agent"].get("name") or ""))
    return terms, scored


def _q(s):
    """单引号 bash 安全转义"""
    return "'" + (s or "").replace("'", "'\\''") + "'"


def _one_line(s, n=240):
    return re.sub(r"\s+", " ", s or "").strip()[:n]


def how_to_call(a):
    kind = a.get("call_kind")
    ep = a.get("endpoint") or ""
    lines = []
    if kind == "mcp_endpoint":
        init = {"jsonrpc": "2.0", "id": 1, "method": "initialize", "params": {"protocolVersion": "2025-03-26", "capabilities": {}, "clientInfo": {"name": "your-agent", "version": "1.0"}}}
        lines.append("```bash")
        lines.append(f"curl -s -X POST {_q(ep)} \\")
        lines.append('  -H "Content-Type: application/json" -H "Accept: application/json, text/event-stream" \\')
        lines.append("  -d " + _q(json.dumps(init)))
        lines.append("# -> JSON-RPC result (serverInfo, capabilities). If response has header Mcp-Session-Id, send it on the next call:")
        lines.append(f"curl -s -X POST {_q(ep)} -H \"Content-Type: application/json\" -H \"Accept: application/json, text/event-stream\" -H \"Mcp-Session-Id: <sid>\" \\")
        lines.append("  -d " + _q(json.dumps({"jsonrpc": "2.0", "id": 2, "method": "tools/list", "params": {}})))
        lines.append("# -> result.tools[] = {name, description, inputSchema}")
        lines.append("```")
        for t in (a.get("mcp_tools") or []):
            req = ", ".join(t.get("required") or []) or "-"
            props = ", ".join(t.get("props") or []) or "-"
            lines.append(f"- `{t.get('name')}` — required: {req}; fields: {props}. {_one_line(t.get('description'), 160)}")
    elif kind == "a2a_agent_card":
        card = a.get("card") or {}
        call_url = card.get("url") or ep
        lines.append("```bash")
        lines.append(f"curl -s {_q(ep)}   # -> agent card JSON (name, description, capabilities)")
        lines.append("# A2A message/send (standard shape; NOT exercised by our probe):")
        msg = {"jsonrpc": "2.0", "id": 1, "method": "message/send", "params": {"message": {"role": "user", "parts": [{"kind": "text", "text": "<your request>"}]}}}
        lines.append(f"curl -s -X POST {_q(call_url)} -H \"Content-Type: application/json\" -d " + _q(json.dumps(msg)))
        lines.append("```")
        skills = card.get("skills") or []
        if skills:
            lines.append(f"- card skills: {', '.join(str(s) for s in skills[:12])}")
        caps = card.get("capabilities")
        if isinstance(caps, dict) and caps:
            lines.append("- card capabilities: " + "; ".join(f"{k}: {str(v)[:120]}" for k, v in list(caps.items())[:6]))
    elif kind == "x402_paywalled":
        pw = a.get("paywall") or {}
        prices = pw.get("prices") or []
        inp = pw.get("input_example")
        lines.append("How x402 works here (HTTP 402 observed; the PAID call was NOT exercised):")
        lines.append("```bash")
        lines.append(f"curl -s -i -X POST {_q(ep)} -H \"Content-Type: application/json\" -d '<input JSON below>'")
        lines.append("# -> HTTP/1.1 402 Payment Required, header payment-required (base64 JSON: accepts[]=network, asset, amount, payTo)")
        lines.append("# 2) pay with any x402 client (e.g. x402-fetch / x402 SDK) on one of the listed networks, then retry with the X-PAYMENT header it produces.")
        lines.append("```")
        if isinstance(inp, dict) and inp:
            body = inp.get("body") if isinstance(inp.get("body"), dict) else inp
            lines.append("- input example: `" + json.dumps(body, ensure_ascii=False)[:500] + "`")
        if pw.get("output_example_keys"):
            lines.append("- output example keys: " + ", ".join(pw["output_example_keys"]))
        nets = []
        for p in prices:
            if isinstance(p, dict) and p.get("network") and p["network"] not in nets:
                nets.append(p["network"])
        if nets:
            lines.append("- accepted networks: " + ", ".join(nets[:8]) + (f" (+{len(nets)-8} more)" if len(nets) > 8 else ""))
        if not prices:
            lines.append("- price: endpoint answered 402 but payment terms could not be decoded (no schema, no price).")
    elif kind == "json_api":
        js = a.get("json_summary") or {}
        lines.append("```bash")
        lines.append(f"curl -s {_q(ep)}   # -> JSON object with keys: {', '.join(js.get('keys') or [])}")
        lines.append("```")
    else:
        lines.append(f"GET {ep}")
    return lines


def brief_markdown(need, data, scored, top):
    agents = data.get("agents") or []
    summ = data.get("summary") or {}
    timing = summ.get("timing") or {}
    gen = data.get("generated_at") or ""
    n_call = summ.get("callable") or 0
    n_probed = summ.get("probed") or 0
    rate = (n_call / n_probed * 100) if n_probed else 0
    out = []
    out.append(f"# TRUST Callable Brief — need: \"{need}\"")
    out.append("")
    out.append(f"_Generated {datetime.datetime.now(datetime.timezone.utc).strftime('%Y-%m-%d %H:%M UTC')} · probe data {gen[:16]}Z · source: data/callable_agents.json_")
    out.append("")
    out.append(f"**{len(scored)} matched candidate(s)** among the **{n_call} machine-callable** endpoints we measured out of **{n_probed}** clean ERC-8004 agent endpoints with an endpoint URL (hit rate {rate:.1f}%).")
    out.append("")
    out.append(f"Probe cost: {timing.get('wall_s', '?')}s wall for all {n_probed} endpoints (16 threads; avg {timing.get('avg_probe_ms', '?')} ms, median {timing.get('median_probe_ms', '?')} ms per endpoint).")
    out.append("")
    if not scored:
        out.append("No callable agent matched these terms. Try different words (e.g. English keywords), or list all: `/api/agents/callable?kind=all`.")
        out.append("")
        out.append("What was NOT verified: paid calls, output quality, auth requirements, uptime, rate limits. `callable` = we got a machine-readable response (A2A card / MCP JSON-RPC / 402 payment terms / structured JSON).")
        return "\n".join(out) + "\n"
    for i, s in enumerate(scored[:top], 1):
        a = s["agent"]
        out.append(f"## Match #{i} — {a.get('name') or '(no name)'} · agent_id {a.get('agent_id')} · {a.get('call_kind')}")
        out.append("")
        out.append(f"- **match**: {s['score']}/{s['of']} terms — {', '.join('`' + t + '`' for t in s['terms'])}")
        out.append(f"- **endpoint**: {a.get('endpoint')}")
        out.append(f"- **how it answers**: {KIND_LABEL.get(a.get('call_kind'), a.get('call_kind'))}")
        out.append(f"- **price**: {a.get('price_display') or 'free/unknown'}")
        out.append(f"- **reviewers**: {a.get('fb_reviewers', 0)} distinct, {a.get('fb_count', 0)} feedback entries (0 = no evidence yet, not necessarily bad)")
        out.append(f"- **probe**: HTTP {a.get('http_status')} · {a.get('probe_ms', '?')} ms · {a.get('note') or ''}")
        out.append(f"- **what it does**: {_one_line(a.get('capability'), 400) or '(no description in probe)'}")
        out.append("")
        out.append("### How to call")
        out.append("")
        out.extend(how_to_call(a))
        out.append("")
    out.append("---")
    out.append("")
    out.append("## Time this saves — measured part vs assumed part")
    out.append("")
    out.append(f"- **Measured**: {n_probed} endpoints probed in {timing.get('wall_s', '?')}s wall clock (avg {timing.get('avg_probe_ms', '?')} ms each), giving {n_call} machine-callable ({rate:.1f}%).")
    out.append("- **Assumed** (not measured): finding a candidate in a directory by hand + fetching it + deciding whether it is really an API / MCP / 402 paywall / HTML page takes a person roughly 2–5 minutes per candidate.")
    if n_probed and n_call:
        exp = n_probed / n_call
        out.append(f"- **Implication**: picking randomly from the {n_probed} endpoints, you'd inspect about {exp:.0f} endpoints before hitting one machine-callable — roughly {exp * 2:.0f}–{exp * 5:.0f} minutes by hand under the assumption above.")
    out.append("- **Caveat**: this is a keyword match over probe output, not an end-to-end quality grade. We have not paid for a call, checked auth, or rated the response. Treat it as a shortlist, not a recommendation.")
    out.append("- Full evidence & every measured field: https://trust-directory.yiwo2025.workers.dev/api/agents/callable?need=<same need>")
    out.append("")
    return "\n".join(out)


def main(argv=None):
    argv = list(sys.argv[1:] if argv is None else argv)
    as_json = "--json" in argv
    save = None
    top = 3
    if "--top" in argv:
        i = argv.index("--top")
        top = max(1, int(argv[i + 1]))
        del argv[i:i + 2]
    if "--save" in argv:
        i = argv.index("--save")
        save = argv[i + 1]
        del argv[i:i + 2]
    argv = [x for x in argv if x != "--json"]
    if not argv:
        print("usage: python -m trustlayer.callable_brief \"<need>\" [--top N] [--json] [--save path]")
        return 1
    need = " ".join(argv).strip()
    if not os.path.exists(OUT_FILE):
        print("缺少", OUT_FILE)
        return 1
    with open(OUT_FILE, encoding="utf-8") as fh:
        data = json.load(fh)
    terms, scored = rank(data.get("agents") or [], need)
    if as_json:
        print(json.dumps({
            "need": need, "terms": terms, "count": len(scored),
            "matches": [{
                "agent_id": s["agent"].get("agent_id"), "name": s["agent"].get("name"),
                "call_kind": s["agent"].get("call_kind"), "endpoint": s["agent"].get("endpoint"),
                "price_display": s["agent"].get("price_display"), "score": s["score"], "terms": s["terms"],
                "fb_reviewers": s["agent"].get("fb_reviewers"), "probe_ms": s["agent"].get("probe_ms"),
            } for s in scored[:top]],
        }, ensure_ascii=False, indent=1))
        return 0
    md = brief_markdown(need, data, scored, top)
    if save:
        path = save if os.path.isabs(save) else os.path.join(ROOT, save)
        os.makedirs(os.path.dirname(path), exist_ok=True)
        with open(path, "w", encoding="utf-8") as fh:
            fh.write(md)
        print("wrote", path)
    else:
        print(md)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
