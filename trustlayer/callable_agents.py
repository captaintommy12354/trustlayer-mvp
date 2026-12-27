"""
TRUST · 可调用 agent 实测与筛选（callable agents）
==================================================
目标：把「目录里有 endpoint 字符串」与「真能调用」分开。
对 clean（真实）代理的 endpoint 做实时探测（GET + 对 MCP 端点加 POST initialize），
按可验证证据分档，输出 `data/callable_agents.json`（灌 KV callable_agents →
Worker /api/agents/callable），并生成 `radar/callable_agents_<date>.md` 证据表。

证据分（仅 clean 代理）：
  +1  有 endpoint
  +2  x402 标记
  +2  ≥2 个不同 reviewer 的反馈
  +1  有名称
  +3  A2A agent card 可达且是合法 JSON（有 name）
  +3  x402 付费墙实测命中（HTTP 402）
  +2  MCP 端点有 JSON-RPC 响应

可调用判定（callable=true）：
  - a2a_agent_card：endpoint 是 A2A 标准卡，200 且 JSON 有 name
  - x402_paywalled：HTTP 402（服务真实存在且要收费）
  - mcp_endpoint：MCP 端点 POST initialize 有 jsonrpc 响应
  - json_api：200 且返回 JSON 对象（非错误体，且键里含 tools/skills/result/agents/data 等）
  - web_service：200 的 HTML 服务页（降一档，标 callable_level="site_only"，不算机器可调用）

用法：python -m trustlayer.callable_agents [--no-probe]
"""
import os
import sys
import json
import time
import ssl
import base64
import collections
import datetime
import urllib.request
import urllib.error
import urllib.parse
from concurrent.futures import ThreadPoolExecutor, as_completed

if hasattr(sys.stdout, "reconfigure"):
    try:
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    except Exception:
        pass

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
DATA = os.path.join(ROOT, "data")
RADAR = os.path.join(ROOT, "radar")

EFFECTIVE_FILE = os.path.join(DATA, "chainbase_agents_effective.json")
FEEDBACK_FILE = os.path.join(DATA, "relations_feedback.json")
OUT_FILE = os.path.join(DATA, "callable_agents.json")
RAW_FILE = os.path.join(DATA, "callable_probe_raw.json")

TIMEOUT = 8
UA = "Mozilla/5.0 (compatible; trust-callable-probe/0.1; +https://trust-directory.yiwo2025.workers.dev)"
SOCIAL = ("x.com", "twitter.com", "t.me", "telegram", "moltbook", "discord")
EXPLORER = ("opensea", "etherscan", "github.com", "gitlab.com")


def load_json(path, default):
    if os.path.exists(path):
        with open(path, encoding="utf-8") as fh:
            return json.load(fh)
    return default


def url_kind(u):
    lu = (u or "").lower()
    host = urllib.parse.urlsplit(lu).netloc
    path = urllib.parse.urlsplit(lu).path
    if ".example." in lu or "agent.example" in host or host.endswith("example.com") or "example.agently.to" in host:
        return "example"
    if "agent-card.json" in lu or "agent.json" in lu or "/a2a/" in lu or host.startswith("a2a."):
        return "a2a_card"
    if any(h in host for h in SOCIAL):
        return "social"
    if any(h in host for h in EXPLORER):
        return "explorer"
    if "/mcp" in path or path.rstrip("/").endswith("/messages") or path.rstrip("/").endswith("/sse"):
        return "mcp"
    return "web"


def fetch(url, method="GET", data=None, headers=None, timeout=TIMEOUT, max_bytes=40000):
    hdrs = {
        "User-Agent": UA,
        "Accept": "application/json, text/event-stream, text/html;q=0.9, */*;q=0.8",
    }
    if headers:
        hdrs.update(headers)
    req = urllib.request.Request(url, data=data, headers=hdrs, method=method)
    ctx = ssl.create_default_context()
    try:
        with urllib.request.urlopen(req, timeout=timeout, context=ctx) as resp:
            body = resp.read(max_bytes)
            return {
                "http_status": resp.status,
                "headers": {k.lower(): v for k, v in resp.headers.items()},
                "body": body.decode("utf-8", "replace"),
                "final_url": resp.geturl(),
            }
    except urllib.error.HTTPError as e:
        try:
            body = e.read(max_bytes).decode("utf-8", "replace")
        except Exception:
            body = ""
        return {
            "http_status": e.code,
            "headers": {k.lower(): v for k, v in (e.headers or {}).items()},
            "body": body,
            "final_url": url,
            "error": "http",
        }
    except Exception as e:
        return {"http_status": 0, "error": str(e)[:200], "headers": {}, "body": "", "final_url": url}


def parse_json(body):
    s = (body or "").lstrip()
    if not s or s[0] not in "{[":
        return None
    try:
        return json.loads(s)
    except Exception:
        # SSE 等格式：找第一行 data:
        for line in s.splitlines():
            if line.startswith("data:"):
                try:
                    return json.loads(line[5:].strip())
                except Exception:
                    pass
        return None


def is_error_json(j):
    if isinstance(j, dict):
        if j.get("error") and not (j.get("name") or j.get("tools") or j.get("skills") or j.get("agents") or j.get("data") or j.get("result")):
            return True
    return False


def parse_all_json(body):
    out = []
    s = (body or "").strip()
    if not s:
        return out
    try:
        out.append(json.loads(s))
        return out
    except Exception:
        pass
    for line in s.splitlines():
        if line.startswith("data:"):
            try:
                out.append(json.loads(line[5:].strip()))
            except Exception:
                pass
    return out


def mcp_enrich(ep, init_resp):
    """从 initialize 响应取 serverInfo，并用 Mcp-Session-Id 调 tools/list。返回 (server_info, tools, note)。"""
    info = {}
    tools = []
    note = ""
    objs = parse_all_json(init_resp.get("body"))
    res = next((o.get("result") for o in objs if isinstance(o, dict) and isinstance(o.get("result"), dict)), None)
    if res:
        si = res.get("serverInfo") or {}
        info = {"name": si.get("name"), "version": si.get("version"), "description": (si.get("description") or "")[:300]}
    sid = (init_resp.get("headers") or {}).get("mcp-session-id")
    hdr = {"Content-Type": "application/json", "Accept": "application/json, text/event-stream"}
    if sid:
        hdr["Mcp-Session-Id"] = sid
    r = fetch(ep, "POST", data=json.dumps({"jsonrpc": "2.0", "id": 2, "method": "tools/list", "params": {}}).encode(), headers=hdr, max_bytes=400000)
    objs2 = parse_all_json(r.get("body"))
    tl = next((o.get("result", {}).get("tools") for o in objs2 if isinstance(o, dict) and isinstance(o.get("result"), dict) and "tools" in o.get("result", {})), None)
    if tl:
        for t in tl[:20]:
            tools.append({
                "name": t.get("name"),
                "description": (t.get("description") or "")[:240],
                "required": (t.get("inputSchema") or {}).get("required") or [],
                "props": list(((t.get("inputSchema") or {}).get("properties") or {}).keys())[:12],
            })
    else:
        note = f"tools/list HTTP {r.get('http_status')}"
    return info, tools, note


def x402_enrich(pr):
    """解析 x402 402 响应的 payment-required 头（base64 JSON）或 JSON 体，取价格与入参/出参样例。"""
    hdr = pr.get("headers") or {}
    raw = hdr.get("payment-required") or hdr.get("x-payment-required") or ""
    info = None
    if raw:
        for cand in (raw,):
            try:
                info = json.loads(base64.b64decode(cand + "=" * (-len(cand) % 4)).decode("utf-8", "replace"))
                break
            except Exception:
                try:
                    info = json.loads(cand)
                    break
                except Exception:
                    pass
    if info is None:
        j = parse_json(pr.get("body"))
        if isinstance(j, dict) and ("accepts" in j or j.get("x402Version")):
            info = j
    body_info = parse_json(pr.get("body"))
    if isinstance(body_info, dict) and ("accepts" in body_info or body_info.get("x402Version")):
        info = body_info
    if not isinstance(info, dict):
        return None
    accepts = info.get("accepts") or []
    prices = []
    for a in accepts[:8]:
        if not isinstance(a, dict):
            continue
        extra = a.get("extra") or {}
        amt = a.get("amount")
        try:
            price = round(int(amt) / 1e6, 6)
        except Exception:
            price = None
        prices.append({
            "network": a.get("network"), "scheme": a.get("scheme"), "amount_atomic": amt,
            "asset": a.get("asset"), "asset_name": extra.get("name"), "price_usd": price,
        })
    first = accepts[0] if accepts and isinstance(accepts[0], dict) else {}
    oschema = first.get("outputSchema") or {}
    out_example = (oschema.get("output") or {}).get("example")
    out_keys = list(out_example.keys())[:15] if isinstance(out_example, dict) else None
    desc = (info.get("error") if isinstance(info.get("error"), str) else "") or ""
    out = {
        "x402Version": info.get("x402Version"),
        "accepts_count": len(accepts),
        "prices": prices,
        "input_example": oschema.get("input"),
        "output_example_keys": out_keys,
        "description": ((info.get("resource") or {}).get("description") or None) if isinstance(info.get("resource"), dict) else None,
    }
    out["output_example"] = out_example
    return out


def assess(a, pr, kind, fb_reviewers):
    status = pr.get("http_status", 0)
    body = pr.get("body", "") or ""
    j = parse_json(body)
    res = {
        "reachable": status != 0,
        "http_status": status,
        "callable": False,
        "callable_level": None,
        "call_kind": None,
        "note": "",
        "card": None,
    }
    # 1) x402 付费墙（402 是最硬的「服务真实存在且要收费」证据）
    if status == 402:
        res.update(callable=True, callable_level="machine", call_kind="x402_paywalled",
                   note="HTTP 402 payment required（x402 付费墙实测命中）")
        return res
    # 2) A2A 标准卡
    if kind == "a2a_card" and status == 200 and isinstance(j, dict) and j.get("name"):
        res.update(callable=True, callable_level="machine", call_kind="a2a_agent_card",
                   note="A2A agent card 可达且为合法 JSON")
        card = {
            "name": j.get("name"),
            "description": (j.get("description") or "")[:400],
            "url": j.get("url"),
            "provider": j.get("provider"),
            "skills": [s.get("name") if isinstance(s, dict) else str(s) for s in (j.get("skills") or [])][:12],
            "capabilities": j.get("capabilities"),
        }
        res["card"] = card
        return res
    # 3) MCP 端点：POST initialize 由调用方补充（见 mcp_response 字段）
    mcp = pr.get("mcp") or {}
    if kind == "mcp" and mcp.get("has_jsonrpc"):
        res.update(callable=True, callable_level="machine", call_kind="mcp_endpoint",
                   note=f"MCP 端点 POST initialize 返回 JSON-RPC（HTTP {mcp.get('http_status')}）")
        return res
    # 4) JSON API（200 且 JSON 有内容）
    if status == 200 and isinstance(j, (dict, list)) and not is_error_json(j):
        if isinstance(j, dict) and any(k in j for k in ("tools", "skills", "agents", "data", "result", "items", "items")):
            res.update(callable=True, callable_level="machine", call_kind="json_api",
                       note="JSON API 可达且返回结构化数据")
            return res
    # 5) 网页服务（不是机器可调用，但服务页真实存在）
    if status == 200 and ("text/html" in (pr.get("headers", {}).get("content-type", "") or "")) and kind in ("web",):
        res.update(callable_level="site_only", call_kind="web_service",
                   note="服务网页可达（HTML，不算机器可调用）")
        return res
    if status == 0:
        res["note"] = (pr.get("error") or "unreachable")[:160]
    else:
        res["note"] = f"HTTP {status}"
    return res


def probe_one(a, fb_reviewers):
    t0 = time.time()
    ep = (a.get("endpoint") or "").strip()
    kind = url_kind(ep)
    pr = fetch(ep, "GET")
    mcp_info, mcp_tools, mcp_note = {}, [], ""
    if kind == "mcp":
        payload = json.dumps({
            "jsonrpc": "2.0", "id": 1, "method": "initialize",
            "params": {"protocolVersion": "2025-03-26", "capabilities": {},
                       "clientInfo": {"name": "trust-callable-probe", "version": "0.1"}},
        }).encode("utf-8")
        mcp = fetch(ep, "POST", data=payload, headers={"Content-Type": "application/json", "Accept": "application/json, text/event-stream"})
        mbody = mcp.get("body") or ""
        pr["mcp"] = {
            "http_status": mcp.get("http_status", 0),
            "has_jsonrpc": ("jsonrpc" in mbody) or ("initialize" in mbody and "result" in mbody),
            "snippet": mbody[:400],
            "error": mcp.get("error"),
        }
        if pr["mcp"]["has_jsonrpc"]:
            try:
                mcp_info, mcp_tools, mcp_note = mcp_enrich(ep, mcp)
            except Exception as e:
                mcp_note = str(e)[:120]
    res = assess(a, pr, kind, fb_reviewers)
    if res.get("call_kind") == "x402_paywalled":
        res["paywall"] = x402_enrich(pr)
    if res.get("call_kind") == "mcp_endpoint":
        res["mcp_server"] = mcp_info
        res["mcp_tools"] = mcp_tools
        res["mcp_note"] = mcp_note
    if res.get("call_kind") == "json_api":
        j = parse_json(pr.get("body"))
        obj = None
        if isinstance(j, dict):
            if isinstance(j.get("data"), list) and j["data"] and isinstance(j["data"][0], dict):
                obj = j["data"][0]
            else:
                obj = j
        if isinstance(obj, dict):
            res["json_summary"] = {
                "name": obj.get("name") or obj.get("title"),
                "description": ((obj.get("description") or "")[:400] or None),
                "keys": list(obj.keys())[:20],
            }
    return {
        "agent_id": str(a.get("agent_id", "")),
        "name": a.get("name") or "",
        "owner": a.get("owner") or "",
        "endpoint": ep,
        "url_kind": kind,
        "x402": bool(a.get("x402")),
        "fb_reviewers": fb_reviewers,
        "fb_count": a.get("_fb_count", 0),
        "block_time": a.get("block_time") or "",
        "sybil_status": a.get("sybil_status"),
        **res,
        "probe_error": pr.get("error"),
        "final_url": pr.get("final_url"),
        "probe_ms": int((time.time() - t0) * 1000),
    }


NEED_TAGS = {
    "25255": ["price", "oracle", "crypto price", "价格", "预言机", "行情", "redstone", "a2a"],
    "10841": ["on-chain data", "blockchain data", "analysis", "report", "链上数据", "数据分析", "报告", "mcp", "8004clawd"],
    "13427": ["x account", "twitter", "bot detection", "authenticity", "账号", "机器人", "真实性"],
    "22691": ["x402", "payment", "fractal", "generative"],
    "14438": ["perpetuals", "trading", "hyperliquid", "永续", "交易", "butler", "butlerliquid"],
    "32965": ["marketing", "ai employee", "营销", "buyer", "workagnt"],
    "15137": ["token", "verification", "risk", "security", "验证", "代币", "风险", "wachai"],
    "26433": ["ens", "registration", "register", "domain", "域名", "注册"],
    "29402": ["ens", "name", "search", "valuation", "marketplace", "域名", "估值", "namewhisper"],
    "25485": ["token", "security", "scan", "audit", "honeypot", "rug", "contract", "代币", "安全", "扫描", "蜜罐", "合约"],
    "25503": ["trade", "swap", "bridge", "transaction", "交易", "兑换", "跨链"],
}


def capability_text(r):
    parts = []
    card = r.get("card") or {}
    if card:
        parts += [card.get("name") or "", card.get("description") or ""]
    ms = r.get("mcp_server") or {}
    if ms:
        parts += [ms.get("name") or "", ms.get("description") or ""]
    for t in (r.get("mcp_tools") or []):
        parts.append(f"{t.get('name')}: {t.get('description') or ''}")
    pw = r.get("paywall") or {}
    if pw:
        parts.append(pw.get("description") or "")
        if pw.get("input_example"):
            parts.append(json.dumps(pw["input_example"], ensure_ascii=False)[:400])
    js = r.get("json_summary") or {}
    if js:
        parts += [js.get("name") or "", js.get("description") or ""]
    return " | ".join(p for p in parts if p)[:1500]


def tag_result(r):
    """补 needs / capability / price_display 字段（对已有输出文件也可后处理）。"""
    r["needs"] = NEED_TAGS.get(str(r.get("agent_id")), [])
    r["capability"] = capability_text(r)
    pw = r.get("paywall") or {}
    prices = [p.get("price_usd") for p in (pw.get("prices") or []) if p.get("price_usd") is not None]
    if prices:
        r["price_display"] = f"${min(prices):.2f}–${max(prices):.2f} / call (x402 USDC)"
    elif r.get("call_kind") == "x402_paywalled":
        r["price_display"] = "x402 paid (price not decoded)"
    else:
        r["price_display"] = "free/unknown"
    return r


def main():
    no_probe = "--no-probe" in sys.argv
    agents = load_json(EFFECTIVE_FILE, [])
    feedback = load_json(FEEDBACK_FILE, [])
    if not agents:
        print("缺少", EFFECTIVE_FILE)
        return 1

    clean = [a for a in agents if a.get("sybil_status") == "clean"]
    rev_by_dst = collections.defaultdict(set)
    cnt_by_dst = collections.Counter()
    for x in feedback:
        d = str(x.get("dst"))
        rev_by_dst[d].add(x.get("src"))
        cnt_by_dst[d] += 1

    with_ep = [a for a in clean if (a.get("endpoint") or "").strip()]
    print(f"clean={len(clean)}  with_endpoint={len(with_ep)}")

    results = []
    if no_probe:
        print("--no-probe：不探测，跳过")
        return 1

    t0 = time.time()
    with ThreadPoolExecutor(max_workers=16) as ex:
        futs = {}
        for a in with_ep:
            aid = str(a.get("agent_id"))
            a["_fb_count"] = cnt_by_dst.get(aid, 0)
            futs[ex.submit(probe_one, a, len(rev_by_dst.get(aid, set())))] = a
        done = 0
        for fut in as_completed(futs):
            done += 1
            try:
                results.append(fut.result())
            except Exception as e:
                print("probe failed:", e)
            if done % 40 == 0:
                print(f"  probed {done}/{len(with_ep)} ({time.time()-t0:.0f}s)")

    results.sort(key=lambda r: (-int(r["callable"]), -r["fb_reviewers"], -int(r["x402"]), r["name"]))
    with open(RAW_FILE, "w", encoding="utf-8") as fh:
        json.dump(results, fh, ensure_ascii=False, indent=1)

    by_kind = collections.Counter(r["url_kind"] for r in results)
    by_call = collections.Counter((r.get("call_kind") or r["url_kind"]) if r["callable"] or r.get("callable_level") else "not_callable" for r in results)
    reachable = sum(1 for r in results if r["reachable"])
    callable_n = sum(1 for r in results if r["callable"])

    generated_at = datetime.datetime.now(datetime.timezone.utc).isoformat()
    wall_s = round(time.time() - t0, 1)
    ms = sorted(int(r.get("probe_ms") or 0) for r in results)
    timing = {
        "wall_s": wall_s,
        "avg_probe_ms": int(sum(ms) / len(ms)) if ms else 0,
        "median_probe_ms": ms[len(ms) // 2] if ms else 0,
        "max_probe_ms": ms[-1] if ms else 0,
        "workers": 16,
    }
    for r in results:
        tag_result(r)
    out = {
        "generated_at": generated_at,
        "summary": {
            "clean_agents": len(clean),
            "clean_with_endpoint": len(with_ep),
            "probed": len(results),
            "reachable": reachable,
            "callable": callable_n,
            "callable_by_kind": dict(collections.Counter(r["call_kind"] for r in results if r["callable"])),
            "url_kinds": dict(by_kind),
            "level_counts": dict(by_call),
            "timing": timing,
        },
        "method": "GET each clean endpoint (8s timeout); MCP endpoints also POST JSON-RPC initialize; callable = a2a card JSON | HTTP 402 | MCP JSON-RPC | structured JSON API. site_only = HTML page only.",
        "note": "真实可调用 ≠ 已付费验证；callable 只说明端点有机器可读响应。启发式过滤，非认证。",
        "agents": results,
    }
    with open(OUT_FILE, "w", encoding="utf-8") as fh:
        json.dump(out, fh, ensure_ascii=False, separators=(",", ":"))

    print("=" * 60)
    print(f"probed {len(results)} in {time.time()-t0:.0f}s  reachable={reachable}  callable={callable_n}")
    print("callable_by_kind:", out["summary"]["callable_by_kind"])
    print("url_kinds:", dict(by_kind))
    print("level_counts:", dict(by_call))
    print("timing:", timing)

    # 时序历史（每天一条，供看「真能调用」是否在衰减 / 新出现）
    hist_path = os.path.join(RADAR, "callable_history.json")
    hist = load_json(hist_path, [])
    if not isinstance(hist, list):
        hist = []
    hist.append({
        "date": generated_at[:10], "generated_at": generated_at,
        "probed": len(results), "reachable": reachable, "callable": callable_n,
        "callable_by_kind": out["summary"]["callable_by_kind"], "wall_s": wall_s,
    })
    with open(hist_path, "w", encoding="utf-8") as fh:
        json.dump(hist[-120:], fh, ensure_ascii=False, indent=1)
    print("wrote", OUT_FILE)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
