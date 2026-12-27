"""
每日刷量监控日志（Daily Sybil Monitor）
=======================================
在每日采集完成后运行：重算 owner 级证据，对照上一次状态产出「今日刷量日报」，
并把每日一行记录追加到 data/sybil_monitor_log.jsonl（形成时序资产）。

用法：
  python -m trustlayer.daily_sybil_monitor          # 计算 + 落盘（同日重跑会覆盖当天记录）

产物：
  data/sybil_monitor_latest.md    当日可读日报
  data/sybil_monitor_log.jsonl    每日一行（时序日志）
  data/sybil_monitor_state.json   上一次快照状态（用于计算 delta）
  data/sybil_report.json          sybil_filter 的完整审计明细（由本脚本一并刷新）
"""
import json
import os
import sys
from datetime import datetime, timezone

if hasattr(sys.stdout, "reconfigure"):
    try:
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    except Exception:
        pass

from trustlayer import sybil_filter as sf

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
DATA = os.path.join(ROOT, "data")

AGENTS_FILE = os.path.join(DATA, "chainbase_agents_full.json")
FEEDBACK_FILE = os.path.join(DATA, "relations_feedback.json")
REPORT_FILE = os.path.join(DATA, "sybil_report.json")
EFFECTIVE_FILE = os.path.join(DATA, "chainbase_agents_effective.json")
LOG_FILE = os.path.join(DATA, "sybil_monitor_log.jsonl")
LATEST_MD = os.path.join(DATA, "sybil_monitor_latest.md")
STATE_FILE = os.path.join(DATA, "sybil_monitor_state.json")


def _load(path, default):
    try:
        with open(path, encoding="utf-8") as fh:
            return json.load(fh)
    except FileNotFoundError:
        return default


def _save(path, obj, compact=False):
    tmp = path + ".tmp"
    with open(tmp, "w", encoding="utf-8") as fh:
        if compact:
            json.dump(obj, fh, ensure_ascii=False, separators=(",", ":"))
        else:
            json.dump(obj, fh, ensure_ascii=False, indent=1)
    os.replace(tmp, path)


def main():
    agents = _load(AGENTS_FILE, [])
    feedback = _load(FEEDBACK_FILE, [])
    if not agents:
        print("缺少", AGENTS_FILE)
        return 1

    stats, summary = sf.analyze(agents, feedback)
    now = datetime.now(timezone.utc)
    today = now.strftime("%Y-%m-%d")

    prev = _load(STATE_FILE, {})
    prev_max_id = int(prev.get("max_agent_id") or -1)
    prev_verdicts = prev.get("owner_verdicts") or {}
    prev_summary = prev.get("summary") or {}

    max_id = max((int(a.get("agent_id") or 0) for a in agents), default=0)
    if prev_max_id < 0:
        new_agents = []  # 首次运行不报 delta
    else:
        new_agents = [a for a in agents if int(a.get("agent_id") or 0) > prev_max_id]

    new_ids = {str(a.get("agent_id")) for a in new_agents}
    new_owner_set = {a.get("owner") for a in new_agents}
    new_confirmed = [o for o in new_owner_set if stats.get(o, {}).get("verdict") == "confirmed_sybil"]
    new_suspect = [o for o in new_owner_set if stats.get(o, {}).get("verdict") == "suspect"]
    verdict_changed = [
        {"owner": o, "from": prev_verdicts.get(o), "to": stats[o]["verdict"], "agent_count": stats[o]["agent_count"]}
        for o in stats
        if prev_verdicts and prev_verdicts.get(o) != stats[o]["verdict"]
    ]

    ranked = sorted(stats.values(), key=lambda s: -s["agent_count"])
    top = [
        {k: s[k] for k in ("owner", "verdict", "agent_count", "name_rate", "endpoint_rate",
                           "max_per_min", "feedback_count", "unique_reviewers",
                           "top_reviewer_share", "signals")}
        for s in ranked[:10]
    ]

    new_confirmed_agents = sum(stats[o]["agent_count"] for o in new_confirmed)
    new_agents_confirmed = sum(1 for a in new_agents
                               if stats.get(a.get("owner"), {}).get("verdict") == "confirmed_sybil")
    new_agents_suspect = sum(1 for a in new_agents
                             if stats.get(a.get("owner"), {}).get("verdict") == "suspect")

    record = {
        "date": today,
        "generated_at": now.isoformat(),
        "totals": {
            "agents": summary["agent_total"],
            "owners": summary["owner_total"],
            "feedback": summary["feedback_total"],
            "confirmed_sybil_agents": summary["excluded_agents"],
            "confirmed_sybil_owners": summary["owners_by_verdict"].get("confirmed_sybil", 0),
            "suspect_agents": summary["agents_by_verdict"].get("suspect", 0),
            "suspect_owners": summary["owners_by_verdict"].get("suspect", 0),
            "clean_agents": summary["agents_by_verdict"].get("clean", 0),
            "effective_agents": summary["effective_agents"],
            "brush_rate": summary["brush_rate"],
        },
        "delta": {
            "new_agents": len(new_agents),
            "new_agents_confirmed": new_agents_confirmed,
            "new_agents_suspect": new_agents_suspect,
            "new_owners": len(new_owner_set),
            "new_confirmed_owners": new_confirmed,
            "new_confirmed_owners_agents": new_confirmed_agents,
            "new_suspect_owners": new_suspect,
            "verdict_changed": verdict_changed,
            "agents_delta_vs_prev": summary["agent_total"] - int(prev_summary.get("agent_total") or summary["agent_total"]),
            "confirmed_agents_delta_vs_prev": summary["excluded_agents"] - int(prev_summary.get("excluded_agents") or summary["excluded_agents"]),
        },
        "top_clusters": top,
        "alerts": [],
    }

    if int(record["delta"]["agents_delta_vs_prev"] or 0) != len(new_agents) and prev_max_id >= 0:
        record["alerts"].append(
            f"agent_id 增量({len(new_agents)}) 与总数增量({record['delta']['agents_delta_vs_prev']}) 不一致，需核查是否有更早 id 的补录/回填")
    if new_confirmed:
        record["alerts"].append(f"新增 confirmed_sybil owner {len(new_confirmed)} 个（涉及 {new_confirmed_agents} 个代理）")
    if new_agents_confirmed > 500:
        record["alerts"].append(f"当日新增 {new_agents_confirmed} 个 confirmed 刷量代理（>500）")
    if prev_summary and summary["agent_total"]:
        drift = abs(summary["brush_rate"] - float(prev_summary.get("brush_rate") or summary["brush_rate"]))
        if drift >= 0.02:
            record["alerts"].append(f"刷量率较上次变化 {drift:.1%}（阈值 2%）")

    # 追加/覆盖当日日志行
    lines = []
    if os.path.exists(LOG_FILE):
        with open(LOG_FILE, encoding="utf-8") as fh:
            lines = [ln for ln in fh.read().splitlines() if ln.strip()]
    lines = [ln for ln in lines if json.loads(ln).get("date") != today]
    lines.append(json.dumps(record, ensure_ascii=False, separators=(",", ":")))
    lines.sort(key=lambda ln: json.loads(ln).get("date", ""))
    with open(LOG_FILE, "w", encoding="utf-8") as fh:
        fh.write("\n".join(lines) + "\n")

    # 可读日报
    t = record["totals"]
    d = record["delta"]
    md = []
    md.append(f"# TRUST 刷量监控日报 {today}")
    md.append("")
    md.append(f"生成时间（UTC）：{record['generated_at']}")
    md.append("")
    md.append("## 一、总量")
    md.append("")
    md.append(f"- 链上注册代理：**{t['agents']}**（独立 owner {t['owners']}）")
    md.append(f"- confirmed_sybil：**{t['confirmed_sybil_agents']}** 个代理 / {t['confirmed_sybil_owners']} 个 owner（刷量率 {t['brush_rate']:.1%}）")
    md.append(f"- suspect（保留打标）：{t['suspect_agents']} 个代理 / {t['suspect_owners']} 个 owner")
    md.append(f"- 有效代理（clean + suspect）：**{t['effective_agents']}**")
    md.append(f"- 反馈总数：{t['feedback']}")
    md.append("")
    md.append("## 二、今日变化")
    md.append("")
    md.append(f"- 新增代理：{d['new_agents']}（其中 confirmed {d['new_agents_confirmed']}，suspect {d['new_agents_suspect']}）")
    md.append(f"- 新增 owner：{d['new_owners']}")
    md.append(f"- 新增 confirmed_sybil owner：{len(d['new_confirmed_owners'])} 个")
    if d["new_confirmed_owners"]:
        for o in d["new_confirmed_owners"]:
            s = stats[o]
            md.append(f"  - `{o}`：代理 {s['agent_count']}，单分钟峰值 {s['max_per_min']}，信号 {', '.join(s['signals'])}")
    if d["verdict_changed"]:
        md.append(f"- 判定变化：{len(d['verdict_changed'])} 个 owner")
        for v in d["verdict_changed"]:
            md.append(f"  - `{v['owner']}`：{v['from']} → {v['to']}（{v['agent_count']} 个代理）")
    else:
        md.append("- 判定变化：无")
    md.append("")
    md.append("## 三、Top 10 owner 集中度")
    md.append("")
    md.append("| owner | 判定 | 代理数 | 单分钟峰值 | 名称率 | endpoint率 | 反馈数 | reviewer 数 | 单一占比 | 信号 |")
    md.append("|---|---|---:|---:|---:|---:|---:|---:|---:|---|")
    for s in top:
        md.append(
            f"| `{s['owner'][:10]}…` | {s['verdict']} | {s['agent_count']} | {s['max_per_min']} | "
            f"{s['name_rate']:.1%} | {s['endpoint_rate']:.1%} | {s['feedback_count']} | "
            f"{s['unique_reviewers']} | {s['top_reviewer_share']:.1%} | {', '.join(s['signals'])} |"
        )
    md.append("")
    md.append("## 四、告警")
    md.append("")
    if record["alerts"]:
        for a in record["alerts"]:
            md.append(f"- ⚠️ {a}")
    else:
        md.append("- 无")
    md.append("")
    md.append("## 五、口径说明")
    md.append("")
    md.append("- 判定规则见 `trustlayer/sybil_filter.py`（阈值集中在 THRESHOLDS，可审计、可校准）。")
    md.append("- confirmed_sybil 才从有效代理中排除；suspect 保留并打标 `sybil_status`，不误伤批量发布平台等边界个体。")
    md.append("- 完整 owner 明细见 `data/sybil_report.json`；时序日志见 `data/sybil_monitor_log.jsonl`。")
    md.append("")
    with open(LATEST_MD, "w", encoding="utf-8") as fh:
        fh.write("\n".join(md))

    # 刷新 sybil_report / effective（保持与 sybil_filter 输出一致）
    confirmed = {o for o, s in stats.items() if s["verdict"] == "confirmed_sybil"}
    effective = [dict(a, sybil_status=stats.get(a.get("owner", ""), {}).get("verdict", "clean"))
                 for a in agents if a.get("owner") not in confirmed]
    _save(EFFECTIVE_FILE, effective, compact=True)
    report = _load(REPORT_FILE, {})
    report.update({
        "generated_at": now.isoformat(),
        "summary": summary,
        "confirmed_owners": [s for s in ranked if s["verdict"] == "confirmed_sybil"],
        "suspect_owners": [s for s in ranked if s["verdict"] == "suspect"],
    })
    report.setdefault("thresholds", sf.THRESHOLDS)
    _save(REPORT_FILE, report)

    # 保存状态
    state = {
        "date": today,
        "generated_at": now.isoformat(),
        "max_agent_id": max_id,
        "summary": {"agent_total": summary["agent_total"], "excluded_agents": summary["excluded_agents"],
                    "brush_rate": summary["brush_rate"]},
        "owner_verdicts": {o: s["verdict"] for o, s in stats.items()},
    }
    _save(STATE_FILE, state, compact=True)

    print(f"每日刷量监控完成 {today}：总代理 {t['agents']}，confirmed {t['confirmed_sybil_agents']}（刷量率 {t['brush_rate']:.1%}），有效 {t['effective_agents']}")
    print(f"  今日新增 {d['new_agents']}，新增 confirmed owner {len(d['new_confirmed_owners'])}，判定变化 {len(d['verdict_changed'])}")
    for a in record["alerts"]:
        print("  ⚠️", a)
    print("  日报：", LATEST_MD)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
