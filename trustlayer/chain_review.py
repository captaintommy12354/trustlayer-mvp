"""
链条细分 + 自动复盘机制（process & outcome both tracked）
============================================================
把整条 部署→种子→回执→调用→结算→M0 链条拆成可监控节点。
每次跑完自动复盘、标注每个环节状态、给出下一步动作。
用法：python -m trustlayer.chain_review
产出：chain_review.json（同目录）+ 终端打印摘要
"""
import json
import os
import sys
import io
from datetime import datetime, timezone, timedelta

# 强制 UTF-8 输出，避免 Windows 默认 cp1252 报错
if hasattr(sys.stdout, "reconfigure"):
    try:
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    except Exception:
        pass

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
SEED_LOG = os.path.join(ROOT, "seed_dm_log.json")
OUTPUT = os.path.join(ROOT, "chain_review.json")

# 48h 观察窗口：以最早发出的 Gmail 邮件为锚点
OBSERVATION_HOURS = 48


def now_utc():
    return datetime.now(timezone.utc)


def load_seed_log():
    if not os.path.exists(SEED_LOG):
        return None
    with open(SEED_LOG, "r", encoding="utf-8") as f:
        return json.load(f)


def check_seed_log():
    """链条节点 ①：种子 3/3 是否发出 + 48h 回执状态"""
    log = load_seed_log()
    if not log:
        return {"node": "seeds_sent", "status": "unknown", "detail": "seed_dm_log.json 不存在"}
    seeds = log.get("seeds", [])
    sent = [s["name"] for s in seeds if s.get("sent")]
    pending = [s["name"] for s in seeds if not s.get("sent")]
    all_sent = len(pending) == 0 and len(sent) == len(seeds)
    # 取最早 sent_at 作为观察窗口锚点
    sent_at = [s["sent_at"] for s in seeds if s.get("sent_at")]
    anchor = min(sent_at) if sent_at else None
    anchor_dt = datetime.fromisoformat(anchor.replace("Z", "+00:00")) if anchor else None
    window_end = anchor_dt + timedelta(hours=OBSERVATION_HOURS) if anchor_dt else None
    in_window = (window_end is not None and now_utc() < window_end)
    # 回执状态：seed_dm_log.json 里每条种子的 replied 字段
    replied = [s["name"] for s in seeds if s.get("replied")]
    not_replied = [s["name"] for s in seeds if s.get("sent") and not s.get("replied")]
    # 节点状态判定
    if not all_sent:
        status = "degraded"
    elif replied:
        status = "ok"
    elif in_window:
        status = "ok"          # 观察期内，等回执，正常
    else:
        status = "degraded"    # 窗口已过且无人回执，需介入
    if not in_window and not_replied:
        next_action = "观察窗口已过且无回执 → 启动 X DM 备用渠道（@VadimStrizheus）再触达 1 次（最多 2 次）"
    elif in_window and not_replied:
        next_action = "48h 观察期内，等待回执 → 暂不发 X DM 备用渠道"
    elif replied:
        next_action = f"已有回执（{replied}）→ 发对接文档 + 填 seeds_template.json（替换 mock 调用量为真实数据）"
    else:
        next_action = "检查 Gmail 是否有 'seed' 回执"
    return {
        "node": "seeds_sent",
        "status": status,
        "all_sent": all_sent,
        "sent": sent,
        "pending": pending,
        "replied": replied,
        "not_replied": not_replied,
        "observation_window_end": window_end.isoformat() if window_end else None,
        "in_window": in_window,
        "next_action": next_action,
    }


def check_backend_health(health_data):
    """链条节点 ②：x402 后端在线 + mock 结算状态"""
    error = health_data.get("error")
    online = (health_data.get("status") == 200)
    note = str(health_data.get("note", ""))
    mock = ("simulated" in note) or ("mock" in note) or ("mock" in str(health_data.get("service", "")))
    tx = health_data.get("tx_count")
    return {
        "node": "backend_online",
        "status": "ok" if online and tx is not None else "degraded",
        "online": online,
        "mock_settlement": mock,
        "tx_count": tx,
        "total_usd": health_data.get("total_usd"),
        "detail": "mock 阶段：settled=simulated 属正常，真钱需等 W3-W4 CDP 接入" if mock else "生产阶段",
        "error": error,
    }


def check_m0(m0_result):
    """链条节点 ③：M0 闸口判定（唯一不可逆死亡点验证器）"""
    return {
        "node": "m0_gate",
        "status": "passed" if m0_result.get("passed_M0") else "stop_loss",
        "passed_M0": m0_result.get("passed_M0"),
        "pass_ratio": m0_result.get("pass_ratio"),
        "genuine_active": m0_result.get("genuine_active"),
        "flagged": m0_result.get("flagged_bullshit"),
        "verdict": m0_result.get("verdict"),
    }


def build_chain_report(health, m0):
    now = now_utc().isoformat()
    nodes = {
        "seeds_sent": check_seed_log(),
        "backend_online": check_backend_health(health),
        "m0_gate": check_m0(m0),
    }
    # 整体链条状态：任一下游节点失败则阻断后续
    statuses = [n["status"] for n in nodes.values()]
    chain_ok = all(s in ("ok", "passed") for s in statuses)
    next_actions = []
    for n in nodes.values():
        if "next_action" in n and n.get("next_action"):
            next_actions.append(f"[{n['node']}] {n['next_action']}")
        if n["status"] == "stop_loss":
            next_actions.append(f"[m0_gate] 止损触发 → 换种子名单（BigQuery 重筛）")
    return {
        "generated_at": now,
        "chain_ok": chain_ok,
        "nodes": nodes,
        "next_actions": next_actions,
        "review_rule": "每次面板更新前跑一次本脚本；任一节点 degraded/down/stop_loss 时立即介入，不等到 30 天窗口结束",
    }


def main():
    # 1) 拉后端 health（用 urllib，不依赖 requests）
    import urllib.request
    try:
        req = urllib.request.Request(
            "https://trust-x402-backend.yiwo2025.workers.dev/health",
            headers={"User-Agent": "trust-mvp-health-check/1.0"}
        )
        with urllib.request.urlopen(req, timeout=15) as r:
            health = json.loads(r.read().decode("utf-8"))
    except Exception as e:
        health = {"status": 0, "error": f"{type(e).__name__}: {e}"}

    # 2) 跑 M0
    sys.path.insert(0, ROOT)
    from trustlayer.m0_verify import run as run_m0
    m0 = run_m0(os.path.join(ROOT, "seeds_template.json"))

    report = build_chain_report(health, m0)
    with open(OUTPUT, "w", encoding="utf-8") as f:
        json.dump(report, f, ensure_ascii=False, indent=2)

    # 终端摘要
    print("=" * 60)
    print(f"链条复盘 @ {report['generated_at']}")
    print(f"整体：{'✅ 全链路正常' if report['chain_ok'] else '⚠️ 有节点需介入'}")
    for name, n in report["nodes"].items():
        detail = n.get("detail") or n.get("verdict") or n.get("status")
        print(f"  [{name}] {n['status']:<10} {detail}")
    print("-" * 60)
    print("下一步动作：")
    for a in report["next_actions"]:
        print(f"  • {a}")
    print("=" * 60)
    print(f"已写入 {OUTPUT}")
    return report


if __name__ == "__main__":
    main()
