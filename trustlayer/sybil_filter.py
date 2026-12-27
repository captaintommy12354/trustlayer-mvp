"""
ERC-8004 刷量/空壳注册识别与有效代理过滤
=========================================
目的：把"链上注册数"与"有效代理数"分开，避免空壳批量注册污染目录与口碑分。

设计原则（可证伪、不误伤）：
- 只做 owner 级机械行为证据判定，不做主观"意图"推断；所有阈值与命中信号落盘可审计。
- 分三档：confirmed_sybil（排除）/ suspect（保留但打标）/ clean。
- 只有"机械批量"与"空壳/单一评价者闭环"同时成立才进入 confirmed；
  仅有批量但填了名称的（可能是批量发布平台）只进 suspect，不排除。

信号定义（基于 chainbase_agents_full.json + relations_feedback.json）：
  S1_burst      : 同一 owner 单分钟注册 >= 20 个（人类不可能的操作频率）
  S2_scale      : 同一 owner 注册 >= 1000 个
  S3_empty      : 名称率 < 5% 且 endpoint 率 < 5%（无身份、无服务）
  S4_selfreview : 反馈 >= 100 条且单一 reviewer 占比 >= 85%（自评/互评闭环）

判定：
  confirmed_sybil = ((S1 or S2) and S3) or (S1 and S4)
  suspect         = 未 confirmed 且 (S1 or S2 or (agent_count>=100 and S3) or S4)
  clean           = 其余

用法：python -m trustlayer.sybil_filter
"""
import os, sys, json, collections, datetime, hashlib

if hasattr(sys.stdout, "reconfigure"):
    try:
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    except Exception:
        pass

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
DATA = os.path.join(ROOT, "data")

AGENTS_FILE = os.path.join(DATA, "chainbase_agents_full.json")
FEEDBACK_FILE = os.path.join(DATA, "relations_feedback.json")
EFFECTIVE_FILE = os.path.join(DATA, "chainbase_agents_effective.json")
REPORT_FILE = os.path.join(DATA, "sybil_report.json")
OWNER_INDEX_FILE = os.path.join(DATA, "sybil_owner_index.json")   # 灌 KV sybil_owner_index → Worker /api/sybil/check

# 阈值集中定义，便于日后按实测校准
THRESHOLDS = {
    "S1_burst_per_min": 20,
    "S2_scale_agents": 1000,
    "S3_max_name_rate": 0.05,
    "S3_max_endpoint_rate": 0.05,
    "S4_min_feedback": 100,
    "S4_min_top_reviewer_share": 0.85,
    "suspect_min_agents_for_empty": 100,
}


def parse_ts(s):
    try:
        return datetime.datetime.strptime(s, "%Y-%m-%d %H:%M:%S")
    except Exception:
        return None


def load_json(path, default):
    if os.path.exists(path):
        with open(path, encoding="utf-8") as fh:
            return json.load(fh)
    return default


def sha256_file(path):
    h = hashlib.sha256()
    with open(path, "rb") as fh:
        for chunk in iter(lambda: fh.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def analyze(agents, feedback=None):
    """返回 (owner_stats_dict, summary_dict)。"""
    by_owner = collections.defaultdict(list)
    id2owner = {}
    for a in agents:
        o = a.get("owner") or ""
        by_owner[o].append(a)
        id2owner[str(a.get("agent_id"))] = o

    fb_own = collections.defaultdict(list)
    for x in (feedback or []):
        o = id2owner.get(str(x.get("dst")))
        if o:
            fb_own[o].append(x)

    t = THRESHOLDS
    stats = {}
    for owner, ags in by_owner.items():
        n = len(ags)
        ts = sorted(x for x in (parse_ts(a.get("block_time", "")) for a in ags) if x)
        mins = collections.Counter(x.strftime("%Y-%m-%d %H:%M") for x in ts)
        secs = collections.Counter(x.strftime("%Y-%m-%d %H:%M:%S") for x in ts)
        max_per_min = max(mins.values()) if mins else 0
        max_per_sec = max(secs.values()) if secs else 0
        name_rate = sum(1 for a in ags if a.get("name")) / n
        endpoint_rate = sum(1 for a in ags if a.get("endpoint")) / n
        fbs = fb_own.get(owner, [])
        reviewers = collections.Counter(x.get("src") for x in fbs)
        top_reviewer_share = reviewers.most_common(1)[0][1] / len(fbs) if fbs else 0.0

        sig = {
            "S1_burst": max_per_min >= t["S1_burst_per_min"],
            "S2_scale": n >= t["S2_scale_agents"],
            "S3_empty": name_rate < t["S3_max_name_rate"] and endpoint_rate < t["S3_max_endpoint_rate"],
            "S4_selfreview": len(fbs) >= t["S4_min_feedback"] and top_reviewer_share >= t["S4_min_top_reviewer_share"],
        }
        if ((sig["S1_burst"] or sig["S2_scale"]) and sig["S3_empty"]) or (sig["S1_burst"] and sig["S4_selfreview"]):
            verdict = "confirmed_sybil"
        elif sig["S1_burst"] or sig["S2_scale"] or (n >= t["suspect_min_agents_for_empty"] and sig["S3_empty"]) or sig["S4_selfreview"]:
            verdict = "suspect"
        else:
            verdict = "clean"

        stats[owner] = {
            "owner": owner,
            "agent_count": n,
            "name_rate": round(name_rate, 4),
            "endpoint_rate": round(endpoint_rate, 4),
            "max_per_min": max_per_min,
            "max_per_sec": max_per_sec,
            "distinct_minutes": len(mins),
            "first_seen": ts[0].strftime("%Y-%m-%d %H:%M:%S") if ts else "",
            "last_seen": ts[-1].strftime("%Y-%m-%d %H:%M:%S") if ts else "",
            "feedback_count": len(fbs),
            "unique_reviewers": len(reviewers),
            "top_reviewer_share": round(top_reviewer_share, 4),
            "top_reviewer": reviewers.most_common(1)[0][0] if reviewers else "",
            "signals": [k for k, v in sig.items() if v],
            "verdict": verdict,
        }

    counts = collections.Counter(s["verdict"] for s in stats.values())
    agents_by_verdict = collections.Counter()
    for owner, s in stats.items():
        agents_by_verdict[s["verdict"]] += s["agent_count"]
    summary = {
        "owner_total": len(stats),
        "agent_total": len(agents),
        "owners_by_verdict": dict(counts),
        "agents_by_verdict": dict(agents_by_verdict),
        "effective_agents": agents_by_verdict["clean"] + agents_by_verdict["suspect"],
        "excluded_agents": agents_by_verdict["confirmed_sybil"],
        "brush_rate": round(agents_by_verdict["confirmed_sybil"] / len(agents), 4) if agents else 0.0,
        "feedback_total": len(feedback or []),
    }
    return stats, summary


def owner_evidence(s):
    """给单个代理记录挂的 owner 级证据摘要（只读、可审计）。"""
    return {
        "owner_agent_count": s.get("agent_count", 0),
        "owner_max_per_min": s.get("max_per_min", 0),
        "owner_unique_reviewers": s.get("unique_reviewers", 0),
        "owner_top_reviewer_share": s.get("top_reviewer_share", 0.0),
        "owner_feedback_count": s.get("feedback_count", 0),
    }


def main():
    agents = load_json(AGENTS_FILE, [])
    feedback = load_json(FEEDBACK_FILE, [])
    if not agents:
        print("缺少", AGENTS_FILE)
        return 1
    stats, summary = analyze(agents, feedback)

    confirmed = {o for o, s in stats.items() if s["verdict"] == "confirmed_sybil"}
    effective = []
    for a in agents:
        if a.get("owner") in confirmed:
            continue
        st = stats.get(a.get("owner", ""), {})
        effective.append(dict(a, sybil_status=st.get("verdict", "clean"),
                              sybil_evidence=owner_evidence(st)))

    with open(EFFECTIVE_FILE, "w", encoding="utf-8") as fh:
        json.dump(effective, fh, ensure_ascii=False, separators=(",", ":"))

    ranked = sorted(stats.values(), key=lambda s: -s["agent_count"])
    report = {
        "generated_at": datetime.datetime.now(datetime.timezone.utc).isoformat(),
        "inputs": {
            "agents_file": os.path.basename(AGENTS_FILE),
            "agents_sha256": sha256_file(AGENTS_FILE),
            "feedback_file": os.path.basename(FEEDBACK_FILE),
            "feedback_sha256": sha256_file(FEEDBACK_FILE) if os.path.exists(FEEDBACK_FILE) else "",
        },
        "thresholds": THRESHOLDS,
        "summary": summary,
        "confirmed_owners": [s for s in ranked if s["verdict"] == "confirmed_sybil"],
        "suspect_owners": [s for s in ranked if s["verdict"] == "suspect"],
    }
    with open(REPORT_FILE, "w", encoding="utf-8") as fh:
        json.dump(report, fh, ensure_ascii=False, indent=2)

    # 小体积 owner 索引（只含 flagged 的 owner）→ 灌 KV sybil_owner_index → Worker /api/sybil/check
    flagged = {}
    for o, s in stats.items():
        if s["verdict"] == "clean":
            continue
        flagged[o] = {
            "verdict": s["verdict"],
            "agent_count": s["agent_count"],
            "name_rate": round(s["name_rate"], 4),
            "endpoint_rate": round(s["endpoint_rate"], 4),
            "max_per_min": s["max_per_min"],
            "max_per_sec": s["max_per_sec"],
            "feedback_count": s["feedback_count"],
            "unique_reviewers": s["unique_reviewers"],
            "top_reviewer_share": round(s["top_reviewer_share"], 4),
            "signals": s.get("signals", []),
        }
    owner_index = {
        "generated_at": report["generated_at"],
        "thresholds": THRESHOLDS,
        "summary": summary,
        "flagged": flagged,
        "note": "启发式规则标签（owner 级，非链上事实）；未列出 = 未命中当前规则阈值，不代表绝对安全。",
    }
    with open(OWNER_INDEX_FILE, "w", encoding="utf-8") as fh:
        json.dump(owner_index, fh, ensure_ascii=False, indent=2)

    print("=" * 60)
    print("ERC-8004 刷量识别（证据驱动 / 可审计）")
    print("=" * 60)
    print(f"  原始注册：{summary['agent_total']}  独立 owner：{summary['owner_total']}")
    print(f"  confirmed_sybil：{len(confirmed)} 个 owner / {summary['excluded_agents']} 个代理（{summary['brush_rate']:.1%}）")
    print(f"  suspect（保留打标）：{len(report['suspect_owners'])} 个 owner / {summary['agents_by_verdict'].get('suspect',0)} 个代理")
    print(f"  有效代理：{summary['effective_agents']}（clean {summary['agents_by_verdict'].get('clean',0)} + suspect {summary['agents_by_verdict'].get('suspect',0)}）")
    print(f"  明细报告：{REPORT_FILE}")
    print(f"  有效数据：{EFFECTIVE_FILE}")
    print(f"  owner 索引（KV sybil_owner_index）：{OWNER_INDEX_FILE}（{len(flagged)} 个 flagged owner）")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
