"""
M0 30 天验证闸口（全模型唯一不可逆死亡点的验证器）
==================================================
蓝军 6 角度对抗后，全模型唯一"不可逆死亡点"= 冷启动选错种子。
这个脚本就是 90 天 W2-W3 的验证闸口：

输入：
  seeds.json  —— 候选种子名单（agent 编号 + 30 天调用量 + 收入证据）
  30 天调用量 —— 真实=链上 ERC-8004 流水 / x402 结算日志（生产版跑 BigQuery），
                 demo 版用 mock 数据演示判定逻辑。

判定（对应 v7 止损触发器 M0）：
  50% 种子 月调用 > 10 次  → 通过（扩 200 个）
  否则                    → 止损（剔除低调用种子，换名单）
  任一发现是刷量假账号      → 立即剔除 + 保证金 enforcement 加严

运行：python -m trustlayer.m0_verify  （或见 run_m0.py）
"""
import json
import os
from typing import Dict, List

# ---- 判定阈值（对应 v7）----
CALL_THRESHOLD = 10        # 月调用 >10 次才算"真实活跃"
PASS_RATIO = 0.5           # 50% 种子达标才通过
REVENUE_EVIDENCE_KEYS = ("token_mcap", "subscription_revenue", "contract_deployed",
                         "organic_users", "stripe_mrr")


def load_seeds(path: str) -> List[Dict]:
    with open(path, "r", encoding="utf-8") as f:
        return json.load(f)


def is_bullshit(seed: Dict) -> bool:
    """刷量嫌疑：0 收入证据 + 调用量异常高 + 自买自卖标记。"""
    has_revenue = any(seed.get(k) for k in REVENUE_EVIDENCE_KEYS)
    return (seed.get("self_trade", False) or
            (seed.get("calls_30d", 0) > 500 and not has_revenue))


def verify(seeds: List[Dict]) -> Dict:
    # 刷量嫌疑先剔（Moltbook 99% 假号死因：0 收入 + 异常高调用 + 自买自卖）
    flagged = [s for s in seeds if is_bullshit(s)]
    active = [s for s in seeds if s not in flagged]
    # "真实活跃" = 30 天调用 > 阈值（且已剔除刷量）
    losers = [s for s in active if s.get("calls_30d", 0) > CALL_THRESHOLD]

    ratio = (len(losers) / len(active)) if active else 0.0
    passed = ratio >= PASS_RATIO
    return {
        "total_candidates": len(seeds),
        "flagged_bullshit": [s.get("agent_id") for s in flagged],
        "genuine_active": len(losers),
        "pass_ratio": round(ratio, 3),
        "passed_M0": passed,
        "verdict": ("通过 → 扩到 200 个真实 agent" if passed
                    else "止损 → 剔除低调用种子，用链上数据重筛 30 候选换名单"),
        "stop_loss_action": (
            "换种子名单（BigQuery 扫 ERC-8004 流水重筛）" if not passed
            else "无（继续 W5-W8 扩 100）"),
        "bullshit_action": "立即剔除 + 保证金 enforcement 加严" if flagged else "无",
    }


def run(path: str = None) -> Dict:
    if path is None:
        path = os.path.join(os.path.dirname(__file__), "..", "seeds_template.json")
    path = os.path.normpath(path)
    if not os.path.exists(path):
        raise FileNotFoundError(f"找不到种子名单：{path}（先填 seeds_template.json）")
    return verify(load_seeds(path))


if __name__ == "__main__":
    import sys
    result = run(sys.argv[1] if len(sys.argv) > 1 else None)
    print(json.dumps(result, ensure_ascii=False, indent=2))
