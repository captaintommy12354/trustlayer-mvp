"""
技能/MCP 元数据采集器（子系统 A：数据采集）
================================================
从公开来源采集技能/ MCP 服务器元数据，建立"技能 -> 开发者钱包 -> 使用 agent"三方映射。

当前来源：
1. MCP Registry 官方 REST API（https://registry.modelcontextprotocol.io/v0/servers）
   - 用 version=latest 只取每个 server 的最新版本，cursor 分页（每页最多 100）
   - 字段：name(publisher/server)、title、description、version、websiteUrl、
     remotes（远程 endpoint）、packages（npm/pypi 等）、repository、_meta 官方状态
2. ClawHub/OpenClaw 技能市场（预留：官方未公开稳定 API 时返回空，不阻塞主流）

钱包映射说明（实测 2026-12-27）：
- MCP Registry 记录不含钱包地址字段（全量扫描 0 条 0x 地址）
- 尝试用 server 域名与 ERC-8004 agent endpoint 域名做关联（排除 github.com 等通用域名），
  300 条样本匹配 0 条 → 钱包映射保持空，wallet_source="not_available"
- 待后续来源（ClawHub 等）有钱包字段时再补

产出：data/skill_index_*.json（紧凑 JSON，可直接入 KV 或目录皮）
设计原则：只读公开数据，不碰资金，不篡改来源；采集失败不中断主流程。
"""
import sys
import os
import json
import argparse
import hashlib
import time
import urllib.request
import urllib.parse
from datetime import datetime, timezone
from typing import Dict, List, Optional

if hasattr(sys.stdout, "reconfigure"):
    try:
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    except Exception:
        pass

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
DATA = os.path.join(ROOT, "data")
OUT_FILE = os.path.join(DATA, "skill_index_latest.json")
AGENTS_FILE = os.path.join(DATA, "chainbase_agents_full.json")

REGISTRY_BASE = "https://registry.modelcontextprotocol.io/v0/servers"
REGISTRY_UA = "trust-skill-collector/1.0 (lightweight static review prototype)"
PAGE_SIZE = 100

# 通用域名：不属于某个发布者的专属域名，不能拿来做 agent 域名关联
GENERIC_HOSTS = {
    "github.com", "www.github.com", "raw.githubusercontent.com", "gist.github.com",
    "gitlab.com", "www.gitlab.com", "x.com", "twitter.com", "t.me",
    "opensea.io", "discord.gg", "discord.com", "youtube.com", "www.youtube.com",
    "linkedin.com", "www.linkedin.com", "npmjs.com", "www.npmjs.com",
    "pypi.org", "pypi.com", "hub.docker.com", "docker.com",
}


def now_iso() -> str:
    return datetime.now(timezone.utc).isoformat()


def sha_short(s: str) -> str:
    return hashlib.sha256(s.encode("utf-8")).hexdigest()[:16]


def load_json(path: str, default):
    if os.path.exists(path):
        try:
            with open(path, encoding="utf-8") as fh:
                return json.load(fh)
        except Exception:
            pass
    return default


def _host(url: str) -> str:
    try:
        return (urllib.parse.urlparse(url).netloc or "").lower()
    except Exception:
        return ""


def _http_get_json(url: str, timeout: int = 40, retries: int = 2) -> dict:
    last = None
    for i in range(retries + 1):
        try:
            req = urllib.request.Request(url, headers={"User-Agent": REGISTRY_UA, "Accept": "application/json"})
            with urllib.request.urlopen(req, timeout=timeout) as r:
                return json.loads(r.read().decode("utf-8"))
        except Exception as e:  # noqa: BLE001
            last = e
            if i < retries:
                time.sleep(1.5 * (i + 1))
    raise last  # type: ignore[misc]


def _repo_url(server: Dict) -> str:
    repo = server.get("repository")
    if isinstance(repo, dict):
        return repo.get("url") or ""
    if isinstance(repo, str):
        return repo
    return ""


def normalize_mcp_server(entry: Dict) -> Optional[Dict]:
    """把 MCP Registry 的 server.json 条目归一化为通用技能记录。"""
    rec = entry.get("server") if isinstance(entry.get("server"), dict) else entry
    name = rec.get("name") or rec.get("id") or ""
    if not name:
        return None
    publisher = name.split("/")[0] if "/" in name else ""
    description = rec.get("description") or ""
    version = rec.get("version") or ""
    website = rec.get("websiteUrl") or ""
    repo = _repo_url(rec)

    endpoints: List[str] = []
    remote_types: List[str] = []
    for r in rec.get("remotes") or []:
        if isinstance(r, dict):
            u = r.get("url") or ""
            t = r.get("type") or ""
            if u:
                endpoints.append(u)
            if t:
                remote_types.append(t)
        elif isinstance(r, str) and r:
            endpoints.append(r)

    packages: List[str] = []
    for p in rec.get("packages") or []:
        if not isinstance(p, dict):
            continue
        ident = p.get("identifier") or p.get("name") or ""
        reg = p.get("registryType") or p.get("registry_name") or p.get("registryName") or ""
        if ident:
            packages.append(f"{reg}:{ident}" if reg else ident)

    meta = entry.get("_meta") or {}
    official = meta.get("io.modelcontextprotocol.registry/official") or {}
    wallet = (entry.get("wallet") or rec.get("wallet") or "") if isinstance(entry, dict) else ""

    return {
        "skill_id": f"mcp:{sha_short(name + '|' + publisher)}",
        "name": rec.get("title") or name,
        "server_name": name,
        "publisher": publisher,
        "description": description[:500],
        "wallet": wallet,
        "wallet_source": "registry" if wallet else "not_available",
        "version": version,
        "website_url": website,
        "repository": repo,
        "endpoints": endpoints,
        "remote_types": remote_types,
        "packages": packages,
        "capabilities": [],
        "source": "mcp_registry",
        "status": official.get("status") or "",
        "is_latest": bool(official.get("isLatest", True)),
        "published_at": official.get("publishedAt") or "",
        "updated_at": official.get("updatedAt") or "",
        "collected_at": now_iso(),
        "registered_on_chain": False,
        "linked_agents": [],
        "risk_level": "UNKNOWN",
    }


def collect_mcp_registry(limit: int = 0) -> List[Dict]:
    """
    从官方 MCP Registry REST API 采集最新版本 MCP server。
    GET /v0/servers?version=latest&limit=100&cursor=...（cursor 翻页，直到无 nextCursor）
    limit=0 表示翻完所有页；>0 表示最多采集 limit 条。
    """
    results: List[Dict] = []
    seen = set()
    cursor = ""
    page = 0
    while True:
        params = {"version": "latest", "limit": str(PAGE_SIZE)}
        if cursor:
            params["cursor"] = cursor
        url = REGISTRY_BASE + "?" + urllib.parse.urlencode(params)
        try:
            data = _http_get_json(url)
        except Exception as e:  # noqa: BLE001
            print(f"  [mcp_registry] page {page + 1} 抓取失败：{e}")
            break
        page += 1
        records = data.get("servers") or []
        added = 0
        for rec in records:
            s = normalize_mcp_server(rec)
            if not s or s["skill_id"] in seen:
                continue
            seen.add(s["skill_id"])
            results.append(s)
            added += 1
        cursor = (data.get("metadata") or {}).get("nextCursor") or ""
        print(f"  [mcp_registry] page {page}: 返回 {len(records)} 条，新增 {added}，累计 {len(results)}")
        if not cursor or (limit and len(results) >= limit):
            break
        time.sleep(0.2)
    if limit and len(results) > limit:
        results = results[:limit]
    print(f"  [mcp_registry] 采集完成，条目数：{len(results)}（来源：{REGISTRY_BASE}，version=latest）")
    return results


def collect_clawhub(limit: int = 0) -> List[Dict]:
    """ClawHub/OpenClaw 技能市场采集（预留：官方未公开稳定 API 时返回空）。"""
    print("  [clawhub] 采集完成，条目数：0（预留，官方 API 未公开）")
    return []


def link_wallets(skills: List[Dict], agents_file: str = AGENTS_FILE) -> Dict[str, int]:
    """
    尝试用 server 域名与 ERC-8004 agent endpoint 域名做关联，把 agent 的 owner 作为钱包。
    - 只做域名精确匹配，排除通用域名（github.com 等）
    - 命中：写 linked_agents / wallet / wallet_source="agent_domain_match" / registered_on_chain=True
    返回 {"matched": n, "agents_with_endpoint": n, "distinct_hosts": n}
    """
    agents = load_json(agents_file, [])
    host_map: Dict[str, List[Dict]] = {}
    with_ep = 0
    for a in agents:
        ep = (a.get("endpoint") or "").strip()
        if not ep:
            continue
        with_ep += 1
        h = _host(ep)
        if h and h not in GENERIC_HOSTS:
            host_map.setdefault(h, []).append(a)

    matched = 0
    for s in skills:
        urls = [s.get("website_url") or ""] + list(s.get("endpoints") or [])
        repo = s.get("repository") or ""
        if repo:
            urls.append(repo)
        hs = {_host(u) for u in urls if u}
        hs -= GENERIC_HOSTS
        cand = [a for h in hs if h in host_map for a in host_map[h]]
        if not cand:
            continue
        agents_ids = sorted({str(a.get("agent_id")) for a in cand if a.get("agent_id")})
        owners = sorted({(a.get("owner") or "").lower() for a in cand if a.get("owner")})
        if not agents_ids:
            continue
        matched += 1
        s["linked_agents"] = agents_ids[:20]
        if owners:
            s["wallet"] = owners[0]
            s["wallet_source"] = "agent_domain_match"
            s["registered_on_chain"] = True
    return {"matched": matched, "agents_with_endpoint": with_ep, "distinct_hosts": len(host_map)}


def merge_into_index(new_skills: List[Dict], reset: bool = False) -> List[Dict]:
    """合并新采集数据到已有索引：按 skill_id 去重，新数据覆盖非空字段。"""
    existing = [] if reset else load_json(OUT_FILE, [])
    by_id = {s["skill_id"]: dict(s) for s in existing if s.get("skill_id")}
    for s in new_skills:
        sid = s.get("skill_id")
        if not sid:
            continue
        if sid in by_id:
            old = by_id[sid]
            merged = dict(old)
            for k, v in s.items():
                if v not in (None, "", [], {}):
                    merged[k] = v
            merged["collected_at"] = now_iso()
            by_id[sid] = merged
        else:
            by_id[sid] = s
    merged_list = list(by_id.values())
    with open(OUT_FILE, "w", encoding="utf-8") as fh:
        json.dump(merged_list, fh, ensure_ascii=False, separators=(",", ":"))
    return merged_list


def main():
    parser = argparse.ArgumentParser(description="技能/MCP 元数据采集器")
    parser.add_argument("--limit", type=int, default=300, help="单源最大采集数（0=翻完所有页）")
    parser.add_argument("--source", choices=["mcp", "clawhub", "all"], default="all", help="采集来源")
    parser.add_argument("--reset", action="store_true", help="清空旧索引（含测试占位数据）后重建")
    args = parser.parse_args()

    all_skills: List[Dict] = []
    if args.source in ("mcp", "all"):
        all_skills.extend(collect_mcp_registry(args.limit))
    if args.source in ("clawhub", "all"):
        all_skills.extend(collect_clawhub(args.limit))

    stats = link_wallets(all_skills)
    print(f"  [wallet_map] 域名匹配 {stats['matched']} 条；agent 有 endpoint {stats['agents_with_endpoint']} 个 / 非通用域名 {stats['distinct_hosts']} 个")

    merged = merge_into_index(all_skills, reset=args.reset)
    print("=" * 56)
    print("技能/MCP 元数据采集（子系统 A）")
    print("=" * 56)
    print(f"  本次采集：{len(all_skills)} 条")
    print(f"  合并后索引：{len(merged)} 条")
    print(f"  产出文件：{OUT_FILE}")
    return merged


if __name__ == "__main__":
    main()
