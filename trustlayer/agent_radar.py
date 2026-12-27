"""
TRUST 异动监控雷达（真实 vs 刷量 · 多维对比 · 历史滚动基线）
============================================================
目标：长期监控「真实(clean) / 待复核(suspect) / 刷量(confirmed_sybil)」三类代理
在注册量、质量、反馈等维度上的变化，用「近 3 日 vs 前 28 日基线」的对比
发现异动，并把异动翻译成「机会线索（假设，需人工验证）」。

数据来源（全部为仓库内已采集的真实数据）：
  data/chainbase_agents_full.json   ERC-8004 Registered 代理（含 block_time / owner / name / endpoint / x402）
  data/relations_feedback.json      ERC-8004 NewFeedback 反馈（含 block_time / dst / src）
  sybil_filter.analyze()            重新计算 owner 级 verdict（clean / suspect / confirmed_sybil）
历史序列直接由每条记录的 block_time 回填（覆盖 2026-01 至今），不依赖多份快照。

输出：
  radar/agent_radar_YYYYMMDD.md      中文雷达报告（当日）
  radar/agent_radar_state.json       当日完整指标 + 警报 + 机会线索
  radar/agent_radar_series.json      全历史逐日序列
  radar/agent_radar_history.jsonl    每日一行（按 date upsert，供长期对比）
  data/radar_latest.json             紧凑版（灌 KV radar_latest → Worker /api/radar/latest）

用法：python -m trustlayer.agent_radar
"""
import os
import sys
import json
import collections
import datetime
import statistics

if hasattr(sys.stdout, "reconfigure"):
    try:
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    except Exception:
        pass

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
DATA = os.path.join(ROOT, "data")
RADAR = os.path.join(ROOT, "radar")

AGENTS_FILE = os.path.join(DATA, "chainbase_agents_full.json")
FEEDBACK_FILE = os.path.join(DATA, "relations_feedback.json")
STATE_FILE = os.path.join(RADAR, "agent_radar_state.json")
HISTORY_FILE = os.path.join(RADAR, "agent_radar_history.jsonl")
SERIES_FILE = os.path.join(RADAR, "agent_radar_series.json")
LATEST_FILE = os.path.join(DATA, "radar_latest.json")

SHORT = 3      # 短窗口（天）
BASE = 28      # 基线窗口（天）

try:
    from trustlayer.sybil_filter import analyze
except Exception:  # 直接执行脚本时
    from sybil_filter import analyze


def load_json(path, default):
    if os.path.exists(path):
        with open(path, encoding="utf-8") as fh:
            return json.load(fh)
    return default


def new_day():
    return collections.OrderedDict([
        ("new_total", 0), ("new_clean", 0), ("new_suspect", 0), ("new_sybil", 0),
        ("clean_named", 0), ("clean_ep", 0), ("clean_x402", 0),
        ("sybil_named", 0), ("sybil_ep", 0), ("sybil_x402", 0),
        ("new_owners", 0),
        ("fb_total", 0), ("fb_clean", 0), ("fb_suspect", 0), ("fb_sybil", 0),
        ("fb_clean_reviewers", 0),
    ])


def build_daily(agents, feedback, stats):
    """由 block_time 回填逐日序列。status 取 owner 级 verdict。"""
    def verdict_of(owner):
        return stats.get(owner or "", {}).get("verdict", "clean")

    days = {}
    first_seen_owner = {}
    for a in agents:
        d = (a.get("block_time") or "")[:10]
        if not d:
            continue
        o = a.get("owner") or ""
        if o and (o not in first_seen_owner or d < first_seen_owner[o]):
            first_seen_owner[o] = d
    for o, d in first_seen_owner.items():
        days.setdefault(d, new_day())["new_owners"] += 1

    for a in agents:
        d = (a.get("block_time") or "")[:10]
        if not d:
            continue
        v = verdict_of(a.get("owner") or "")
        key = {"clean": "clean", "suspect": "suspect", "confirmed_sybil": "sybil"}.get(v, "clean")
        rec = days.setdefault(d, new_day())
        rec["new_total"] += 1
        rec["new_" + key] += 1
        if key in ("clean", "sybil"):
            if a.get("name"):
                rec[key + "_named"] += 1
            if a.get("endpoint"):
                rec[key + "_ep"] += 1
            if a.get("x402"):
                rec[key + "_x402"] += 1

    id2owner = {str(a.get("agent_id")): (a.get("owner") or "") for a in agents}
    clean_reviewers = collections.defaultdict(set)
    for x in feedback:
        d = (x.get("block_time") or "")[:10]
        if not d:
            continue
        o = id2owner.get(str(x.get("dst")))
        if o is None:
            continue
        v = verdict_of(o)
        key = {"clean": "clean", "suspect": "suspect", "confirmed_sybil": "sybil"}.get(v, "clean")
        rec = days.setdefault(d, new_day())
        rec["fb_total"] += 1
        rec["fb_" + key] += 1
        if key == "clean":
            clean_reviewers[d].add(x.get("src") or "")
    for d, s in clean_reviewers.items():
        days.setdefault(d, new_day())["fb_clean_reviewers"] = len(s)

    if not days:
        return []

    d0 = datetime.date.fromisoformat(min(days))
    d1 = datetime.date.fromisoformat(max(days))
    out = []
    cur = d0
    while cur <= d1:
        ds = cur.isoformat()
        rec = days.get(ds, new_day())
        row = {"date": ds}
        row.update(rec)
        out.append(row)
        cur += datetime.timedelta(days=1)
    return out


METRICS = [
    ("new_total", "新增注册（总）"),
    ("new_clean", "新增真实（clean）"),
    ("new_sybil", "新增刷量（confirmed_sybil）"),
    ("new_suspect", "新增待复核（suspect）"),
    ("new_owners", "新增 owner"),
    ("clean_named", "新增真实·有名称"),
    ("clean_ep", "新增真实·有 endpoint"),
    ("clean_x402", "新增真实·x402"),
    ("sybil_named", "新增刷量·有名称"),
    ("fb_total", "新增反馈（总）"),
    ("fb_clean", "新增反馈→真实"),
    ("fb_sybil", "新增反馈→刷量"),
]


def window_stats(days, key, window=SHORT, base=BASE):
    vals = [d.get(key, 0) for d in days]
    if not vals:
        return {}
    short = vals[-window:]
    baseline = vals[-(window + base):-window] if len(vals) > window else []
    if not baseline:
        baseline = vals[:-window] or vals
    wavg = sum(short) / len(short) if short else 0.0
    bmean = sum(baseline) / len(baseline) if baseline else 0.0
    bstd = statistics.pstdev(baseline) if len(baseline) > 1 else 0.0
    flag = None
    if bmean <= 0:
        if wavg >= 3:
            flag = "SURGE"
    else:
        if wavg >= 2.5 * bmean and (wavg - bmean) >= 3:
            flag = "SURGE"
        elif bmean >= 5 and wavg <= 0.4 * bmean:
            flag = "DROP"
    return {
        "last": vals[-1],
        "window3_avg": round(wavg, 2),
        "base28_avg": round(bmean, 2),
        "base28_std": round(bstd, 2),
        "ratio": round(wavg / bmean, 2) if bmean > 0 else None,
        "z": round((wavg - bmean) / bstd, 2) if bstd > 0 else None,
        "flag": flag,
    }


def compute_alerts(days):
    out = []
    for key, label in METRICS:
        ws = window_stats(days, key)
        rec = {"metric": key, "label": label}
        rec.update(ws)
        out.append(rec)
    return out


def flags_of(alerts):
    return {a["metric"]: a["flag"] for a in alerts if a.get("flag")}


PATTERNS = {
    "dual_up": ("双线同升", "真实(clean)与刷量(confirmed_sybil)新增同时放量（近3日均 ≥ 基线 2.5 倍）→ 可能是生态风口打开；也可能是刷量跟着热度走。先查驱动事件（新协议/新活动/空投），再决定是否加码。"),
    "real_up": ("真实供给升温", "真实新增 clean 放量、刷量没跟上 → 真实需求/供给在起来；扩目录覆盖、扩可搜子集、扩种子触达。"),
    "sybil_up": ("刷量升温", "新增注册几乎全来自 confirmed_sybil → 总量上升不等于需求上升，说明有人在批量占位/刷量。当下可售点是清洗数据、防刷查询、刷量监控。"),
    "real_drop": ("真实供给降温", "真实新增 clean 跌破基线 → 风口未到，维持低成本占位，不要加码。"),
    "quality_up": ("真实质量升温", "新增真实里带 endpoint 的代理明显增多 → 真实可调用供给增加，可搜子集有机会扩大。"),
    "fb_clean_up": ("真实反馈升温", "流向真实代理的反馈放量 → 反馈类信任信号开始有数据，可考虑加权/产品化。"),
}


def detect_patterns(flags):
    out = []
    c = flags.get("new_clean")
    s = flags.get("new_sybil")
    if c == "SURGE" and s == "SURGE":
        out.append({"code": "dual_up", "name": PATTERNS["dual_up"][0], "detail": PATTERNS["dual_up"][1]})
    elif c == "SURGE":
        out.append({"code": "real_up", "name": PATTERNS["real_up"][0], "detail": PATTERNS["real_up"][1]})
    elif s == "SURGE":
        out.append({"code": "sybil_up", "name": PATTERNS["sybil_up"][0], "detail": PATTERNS["sybil_up"][1]})
    if c == "DROP":
        out.append({"code": "real_drop", "name": PATTERNS["real_drop"][0], "detail": PATTERNS["real_drop"][1]})
    if flags.get("clean_ep") == "SURGE":
        out.append({"code": "quality_up", "name": PATTERNS["quality_up"][0], "detail": PATTERNS["quality_up"][1]})
    if flags.get("fb_clean") == "SURGE":
        out.append({"code": "fb_clean_up", "name": PATTERNS["fb_clean_up"][0], "detail": PATTERNS["fb_clean_up"][1]})
    return out


OPPORTUNITY_HINTS = {
    "dual_up": [
        "真实与刷量同升：可能是风口打开的信号 → 先做驱动归因（新协议/新活动/空投/新链），确认后再投入研发或推广。",
        "双线同升时总量数字最容易被拿来吹泡沫：对外仍只报有效代理数。",
    ],
    "real_up": [
        "真实供给升温 → 目录可搜子集（有 endpoint 的 clean 代理）值得扩，种子触达名单可加。",
    ],
    "sybil_up": [
        "刷量升温 → Clean Data / 有效目录 与 刷量监控 的价值在上升：先找 1 个愿意付费的消费者验证，再做定价。",
        "不要用总注册数讲增长：总注册 65,594 里 68.7% 是 confirmed_sybil，对外口径统一用有效代理 20,530。",
    ],
    "real_drop": [
        "真实供给降温 → 维持零成本占位，不要加码；把注意力放回付费验证。",
    ],
    "quality_up": [
        "可见 endpoint 的真实代理在增多 → 可搜子集（当前 251）值得同步刷新与展示。",
    ],
    "fb_clean_up": [
        "真实反馈开始出现 → 反馈作为 TRUST 维度值得加权重；可看 tag1 分布找热门需求。",
    ],
}


def build_opportunities(patterns, alerts, days):
    """把异动翻译成「机会线索（假设）」。"""
    out = []
    for p in patterns:
        for h in OPPORTUNITY_HINTS.get(p["code"], []):
            out.append({"from": p["code"], "hint": h})
    # 反馈几乎全部流向刷量：长期存在的结构性事实，不只是异动
    last = days[-1] if days else {}
    fb_c = sum(d.get("fb_clean", 0) for d in days[-30:])
    fb_t = sum(d.get("fb_total", 0) for d in days[-30:])
    if fb_t >= 100 and fb_c / max(fb_t, 1) < 0.05:
        out.append({"from": "structure", "hint": f"近 30 天反馈 {fb_t} 条里只有 {fb_c} 条流向真实代理（{fb_c/max(fb_t,1):.2%}）→ 反馈数据被刷量占据，真实 agent 几乎没有 feedback；真实评价/信誉数据是空白市。可做：面向真实 agent 的评价入口（而非又一个刷量聚合器）。"})
    return out


def build_comparison(agents, feedback, stats):
    def verdict_of(owner):
        return stats.get(owner or "", {}).get("verdict", "clean")

    by_st = {"clean": [], "suspect": [], "confirmed_sybil": []}
    owner_sets = {"clean": set(), "suspect": set(), "confirmed_sybil": set()}
    for a in agents:
        v = verdict_of(a.get("owner") or "")
        by_st[v].append(a)
        owner_sets[v].add(a.get("owner") or "")
    id2o = {str(a.get("agent_id")): (a.get("owner") or "") for a in agents}
    fb = {"clean": [], "suspect": [], "confirmed_sybil": []}
    for x in feedback:
        o = id2o.get(str(x.get("dst")))
        if o is None:
            continue
        fb[verdict_of(o)].append(x)

    n_all = len(agents) or 1
    out = {}
    for v in ("clean", "suspect", "confirmed_sybil"):
        ags = by_st[v]
        n = len(ags)
        fbs = fb[v]
        rev = collections.Counter(x.get("src") for x in fbs)
        top_share = round(rev.most_common(1)[0][1] / len(fbs), 4) if fbs else 0.0
        owners = [s for o, s in stats.items() if s.get("verdict") == v]
        out[v] = {
            "agents": n,
            "share_pct": round(n / n_all * 100, 1),
            "owners": len(owner_sets[v]),
            "name_rate_pct": round(sum(1 for a in ags if a.get("name")) / n * 100, 1) if n else 0.0,
            "endpoint_rate_pct": round(sum(1 for a in ags if a.get("endpoint")) / n * 100, 1) if n else 0.0,
            "x402_rate_pct": round(sum(1 for a in ags if a.get("x402")) / n * 100, 1) if n else 0.0,
            "feedback_received": len(fbs),
            "feedback_per_100_agents": round(len(fbs) / n * 100, 1) if n else 0.0,
            "distinct_reviewers": len(rev),
            "top_reviewer_share_pct": round(top_share * 100, 1),
            "owner_max_per_min": max((s.get("max_per_min", 0) for s in owners), default=0),
            "owners_burst_ge20": sum(1 for s in owners if s.get("max_per_min", 0) >= 20),
            "agents_per_owner_max": max((s.get("agent_count", 0) for s in owners), default=0),
        }
    return out


def build_weekly(days):
    def total(rows, key):
        return sum(d.get(key, 0) for d in rows)
    last7 = days[-7:]
    prev7 = days[-14:-7]
    keys = ["new_total", "new_clean", "new_sybil", "clean_ep", "clean_x402", "fb_total", "fb_clean", "fb_sybil"]
    return {
        "last7": {k: total(last7, k) for k in keys},
        "prev7": {k: total(prev7, k) for k in keys},
    }


def headline_of(patterns, alerts, days):
    last = days[-1] if days else {}
    codes = [p["code"] for p in patterns]
    if "dual_up" in codes:
        return "真实与刷量同时放量（双线同升）→ 可能是风口打开，先查驱动事件再决定投入"
    if "real_up" in codes:
        return "真实供给升温（clean 放量）→ 可扩目录与触达"
    if "sybil_up" in codes:
        return f"刷量升温、真实供给没跟上：最新一天新增 {last.get('new_total', 0)} 个注册里 confirmed_sybil 占 {last.get('new_sybil', 0)} 个 → 总量是假象，清洗/监控价值在上升"
    if "real_drop" in codes:
        return "真实供给降温 → 维持低成本占位，不要加码"
    return "无显著异动：近 3 日均值在 28 天基线内"


def upsert_history(record):
    rows = []
    if os.path.exists(HISTORY_FILE):
        for line in open(HISTORY_FILE, encoding="utf-8"):
            line = line.strip()
            if not line:
                continue
            try:
                rows.append(json.loads(line))
            except Exception:
                continue
    rows = [r for r in rows if r.get("date") != record.get("date")]
    rows.append(record)
    rows.sort(key=lambda r: r.get("date", ""))
    with open(HISTORY_FILE, "w", encoding="utf-8") as fh:
        for r in rows:
            fh.write(json.dumps(r, ensure_ascii=False, separators=(",", ":")) + "\n")
    return rows


def render_markdown(state, days):
    L = []
    L.append(f"# TRUST 异动监控雷达 · {state['date']}")
    L.append("")
    L.append(f"- 生成时间（UTC）：{state['generated_at']}")
    L.append(f"- 数据截至（最新一条注册记录时间）：{state['data_as_of']}")
    L.append(f"- 口径：真实 = clean，待复核 = suspect，刷量 = confirmed_sybil（owner 级启发式规则，见 `trustlayer/sybil_filter.py`）")
    L.append(f"- 一句话：**{state['headline']}**")
    L.append("")
    L.append("## 一、异动警报（近 3 日 vs 前 28 日基线）")
    L.append("")
    L.append("| 级别 | 指标 | 最新一天 | 近3日均 | 28日基线均值 | 倍数 | z |")
    L.append("|---|---|---:|---:|---:|---:|---:|")
    for a in state["alerts"]:
        if not a.get("flag"):
            continue
        lvl = "🔺 SURGE" if a["flag"] == "SURGE" else "🔻 DROP"
        ratio = "—" if a.get("ratio") is None else f"{a['ratio']}x"
        z = "—" if a.get("z") is None else f"{a['z']}"
        L.append(f"| {lvl} | {a['label']} | {a['last']} | {a['window3_avg']} | {a['base28_avg']} | {ratio} | {z} |")
    if not any(a.get("flag") for a in state["alerts"]):
        L.append("| — | 无显著异动 | — | — | — | — | — |")
    L.append("")
    if state.get("stale_metrics"):
        L.append(f"> 注：反馈数据截至 {state.get('data_as_of_feedback')}（早于注册快照 {state['date']}），反馈类指标标 STALE、不参与异动判定。")
        L.append("")
    L.append("全部指标（含未触发）：")
    L.append("")
    L.append("| 指标 | 最新一天 | 近3日均 | 28日基线均值 | 倍数 | z | 状态 |")
    L.append("|---|---:|---:|---:|---:|---:|---|")
    for a in state["alerts"]:
        ratio = "—" if a.get("ratio") is None else f"{a['ratio']}x"
        z = "—" if a.get("z") is None else f"{a['z']}"
        status = a.get("flag") or ("STALE" if a.get("stale") else "正常")
        L.append(f"| {a['label']} | {a['last']} | {a['window3_avg']} | {a['base28_avg']} | {ratio} | {z} | {status} |")
    L.append("")
    L.append("## 二、模式判定")
    L.append("")
    if state["patterns"]:
        for p in state["patterns"]:
            L.append(f"- **{p['name']}**（`{p['code']}`）：{p['detail']}")
    else:
        L.append("- 无模式触发")
    L.append("")
    L.append("## 三、真实 vs 刷量：全量维度对比（累计）")
    L.append("")
    c = state["comparison"]
    cols = [("clean", "真实 clean"), ("suspect", "待复核 suspect"), ("confirmed_sybil", "刷量 confirmed")]
    L.append("| 维度 | " + " | ".join(x[1] for x in cols) + " |")
    L.append("|---|" + "---:|" * len(cols))
    rows = [
        ("代理数", "agents", "int"),
        ("占比 %", "share_pct", "raw"),
        ("owner 数", "owners", "int"),
        ("有名称率 %", "name_rate_pct", "raw"),
        ("有 endpoint 率 %", "endpoint_rate_pct", "raw"),
        ("x402 率 %", "x402_rate_pct", "raw"),
        ("收到反馈数", "feedback_received", "int"),
        ("每 100 代理反馈数", "feedback_per_100_agents", "raw"),
        ("不同 reviewer 数", "distinct_reviewers", "int"),
        ("头部 reviewer 占比 %", "top_reviewer_share_pct", "raw"),
        ("单 owner 单分钟峰值注册", "owner_max_per_min", "int"),
        ("≥20/分钟 的 owner 数", "owners_burst_ge20", "int"),
        ("单 owner 最多代理数", "agents_per_owner_max", "int"),
    ]
    for label, key, kind in rows:
        vals = []
        for v, _ in cols:
            x = c.get(v, {}).get(key, "—")
            if kind == "int" and isinstance(x, (int, float)):
                vals.append(f"{int(x):,}")
            else:
                vals.append(str(x))
        L.append(f"| {label} | " + " | ".join(vals) + " |")
    L.append("")
    L.append("## 四、近 14 天趋势")
    L.append("")
    L.append("| 日期 | 新增注册 | 新增真实 | 新增待复核 | 新增刷量 | 真实·有 endpoint | 真实·x402 | 反馈→真实 | 反馈→刷量 |")
    L.append("|---|---:|---:|---:|---:|---:|---:|---:|---:|")
    for d in days[-14:]:
        L.append(f"| {d['date']} | {d['new_total']} | {d['new_clean']} | {d['new_suspect']} | {d['new_sybil']} | {d['clean_ep']} | {d['clean_x402']} | {d['fb_clean']} | {d['fb_sybil']} |")
    L.append("")
    w = state["weekly"]
    L.append("周对比（近 7 天 vs 前 7 天）：")
    L.append("")
    L.append("| 指标 | 近7天 | 前7天 |")
    L.append("|---|---:|---:|")
    for k, lab in [("new_total", "新增注册"), ("new_clean", "新增真实"), ("new_sybil", "新增刷量"), ("clean_ep", "真实·有 endpoint"), ("clean_x402", "真实·x402"), ("fb_total", "反馈总"), ("fb_clean", "反馈→真实"), ("fb_sybil", "反馈→刷量")]:
        L.append(f"| {lab} | {w['last7'].get(k, 0)} | {w['prev7'].get(k, 0)} |")
    if state.get("stale_metrics"):
        L.append("")
        L.append(f"> 反馈类行数据截至 {state.get('data_as_of_feedback')}：近 7 天为 0 是快照未更新，不代表真实降温。")
    L.append("")
    L.append("## 五、机会线索（假设，需人工验证）")
    L.append("")
    if state["opportunities"]:
        for o in state["opportunities"]:
            L.append(f"- {o['hint']}")
    else:
        L.append("- 暂无异动带来的新线索")
    L.append("")
    L.append("## 六、方法与边界")
    L.append("")
    L.append(f"- 历史序列由每条记录的 `block_time` 回填（{days[0]['date']} → {days[-1]['date']}，共 {len(days)} 天）；此后每日由 GitHub Actions 追加 `radar/agent_radar_history.jsonl`。")
    L.append(f"- 基线 = 前 {BASE} 天日均（不含近 {SHORT} 天）；异动 = 近 {SHORT} 日均 ≥ 基线 2.5 倍且绝对增量 ≥ 3（SURGE），或基线 ≥ 5 且跌到 ≤ 0.4 倍（DROP）。基线为 0 时，近 3 日均 ≥ 3 也算 SURGE。")
    L.append("- 最新一天可能是不完整的一天（取决于快照时刻），看趋势时以近 3 日均为主。")
    L.append("- 真实/刷量为 owner 级启发式标签，不是链上事实；`suspect` 保留不排除。")
    L.append("- 「机会线索」是由异动触发的假设，不是已验证的商业结论。")
    L.append("")
    return "\n".join(L)


def main():
    agents = load_json(AGENTS_FILE, [])
    feedback = load_json(FEEDBACK_FILE, [])
    if not agents:
        print("缺少", AGENTS_FILE)
        return 1

    print("重新计算 owner 级 verdict ...")
    stats, summary = analyze(agents, feedback)
    print("   ", summary)

    days = build_daily(agents, feedback, stats)
    if not days:
        print("没有可用的 block_time 数据")
        return 1

    date = days[-1]["date"]
    data_as_of = max((a.get("block_time") or "") for a in agents)
    generated_at = datetime.datetime.now(datetime.timezone.utc).isoformat()

    fb_as_of = max((x.get("block_time") or "") for x in feedback) if feedback else ""
    stale_metrics = set()
    if fb_as_of[:10] < date:
        # 反馈快照落后于注册快照：反馈维度的「近 3 天为 0」是数据缺失，不是真的降温
        stale_metrics = {"fb_total", "fb_clean", "fb_sybil", "fb_clean_reviewers"}

    alerts = compute_alerts(days)
    for a in alerts:
        if a["metric"] in stale_metrics:
            a["flag"] = None
            a["stale"] = True
    flags = flags_of(alerts)
    patterns = detect_patterns(flags)
    opportunities = build_opportunities(patterns, alerts, days)
    comparison = build_comparison(agents, feedback, stats)
    weekly = build_weekly(days)
    headline = headline_of(patterns, alerts, days)

    state = {
        "date": date,
        "generated_at": generated_at,
        "data_as_of": data_as_of,
        "data_as_of_feedback": fb_as_of,
        "stale_metrics": sorted(stale_metrics),
        "headline": headline,
        "totals": summary,
        "comparison": comparison,
        "alerts": alerts,
        "flags": flags,
        "patterns": patterns,
        "opportunities": opportunities,
        "weekly": weekly,
        "window": {"short_days": SHORT, "base_days": BASE},
    }

    os.makedirs(RADAR, exist_ok=True)
    with open(STATE_FILE, "w", encoding="utf-8") as fh:
        json.dump(state, fh, ensure_ascii=False, indent=2)

    series = {"generated_at": generated_at, "days": days}
    with open(SERIES_FILE, "w", encoding="utf-8") as fh:
        json.dump(series, fh, ensure_ascii=False, separators=(",", ":"))

    md = render_markdown(state, days)
    md_path = os.path.join(RADAR, f"agent_radar_{date.replace('-', '')}.md")
    with open(md_path, "w", encoding="utf-8") as fh:
        fh.write(md)

    latest = {
        "date": date,
        "generated_at": generated_at,
        "data_as_of": data_as_of,
        "data_as_of_feedback": fb_as_of,
        "stale_metrics": sorted(stale_metrics),
        "headline": headline,
        "totals": summary,
        "comparison": comparison,
        "alerts": [a for a in alerts if a.get("flag")],
        "patterns": patterns,
        "opportunities": opportunities,
        "weekly": weekly,
        "window": {"short_days": SHORT, "base_days": BASE},
        "series": days,
        "note": "启发式监控指标，非投资建议；异动=近3日均 vs 前28日基线",
    }
    with open(LATEST_FILE, "w", encoding="utf-8") as fh:
        json.dump(latest, fh, ensure_ascii=False, separators=(",", ":"))

    hist_record = {
        "date": date,
        "generated_at": generated_at,
        "totals": {
            "raw": summary.get("agent_total"), "clean": summary.get("agents_by_verdict", {}).get("clean"),
            "suspect": summary.get("agents_by_verdict", {}).get("suspect"),
            "confirmed": summary.get("agents_by_verdict", {}).get("confirmed_sybil"),
            "effective": summary.get("effective_agents"), "brush_rate": summary.get("brush_rate"),
        },
        "last_day": {"new_clean": days[-1]["new_clean"], "new_sybil": days[-1]["new_sybil"], "new_total": days[-1]["new_total"]},
        "window3": {a["metric"]: a["window3_avg"] for a in alerts},
        "flags": flags,
        "headline": headline,
    }
    upsert_history(hist_record)

    print("=" * 60)
    print(f"异动监控雷达 {date}  {headline}")
    for a in alerts:
        if a.get("flag"):
            print(f"  [{a['flag']}] {a['label']}: last={a['last']} 3d_avg={a['window3_avg']} base28={a['base28_avg']} ratio={a['ratio']} z={a['z']}")
    for p in patterns:
        print(f"  模式 {p['name']}")
    print("  报告：", md_path)
    print("  KV 紧凑版：", LATEST_FILE)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
