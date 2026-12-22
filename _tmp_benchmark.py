"""生成公开标杆案例报告（宣传用，被动发现，保护优势）"""
import io, sys, os, json
sys.stdout = io.TextIOWrapper(sys.stdout.buffer, encoding="utf-8", errors="replace")
HERE = os.path.dirname(os.path.abspath(__file__))
DATA = os.path.join(HERE, "data")

sv = json.load(open(os.path.join(DATA, "self_verification.json"), encoding="utf-8"))
agents = json.load(open(os.path.join(DATA, "agents.json"), encoding="utf-8"))

verified = [r for r in sv["results"] if r["verified"]]
verified.sort(key=lambda x: -x["public_baseline"])
top = verified[:30]

lines = ["# TRUST 公开标杆案例（Top30，可验证）", ""]
lines.append("> 公开报告：从 711 个已采集 agent 中，按自验证通过 + 公开数据基线分排序，Top30。")
lines.append("> **每个分可解释、证据可复核**：分基于公开链上数据（ERC-8004/x402/ENS/端点/技能）+ 真人自验证，非黑盒。")
lines.append("> 这不是「认证/可信/担保」，只是**可验证的查询数据**。买方可自行用链上证据复核。")
lines.append("")
lines.append("| # | agent | TrustRank | 风险 | 依据（公开可复核） |")
lines.append("|---|---|---|---|---|")
for i, r in enumerate(top, 1):
    ev = "、".join(r["evidence"]).replace("|", "\\|")
    lines.append(f"| {i} | {r['name'][:28]} | {r['public_baseline']} | {r['risk_level']} | {ev} |")
lines.append("")
lines.append("## 怎么验证（公信力根基）")
lines.append("- 分可解释：每个分带理由（谁背书、真付过钱吗、投诉率）")
lines.append("- 链上可复核：证据（x402、ENS、端点）来自 ERC-8004 主网，可用 BigQuery 复查")
lines.append("- 查询 API：https://trust-x402-backend.yiwo2025.workers.dev/health（mock 阶段，前 30 次免费）")
lines.append("")
lines.append("## 定位（被动发现，不硬广）")
lines.append("- 买方（x402 调用方/人类管理者）看本报告 → 反向找查询 API")
lines.append("- 种子接入时，其 Agent Card 挂「信任查询端点」（协议级发现）")
lines.append("- 不群发宣传、不买量、不夸大「认证/可信/担保」")

out = os.path.join(HERE, "20261221 TRUST公开标杆案例Top30-梁涛.md")
with open(out, "w", encoding="utf-8") as fh:
    fh.write("\n".join(lines))
print(f"已生成标杆案例报告：{out}（Top30）")
print(f"自验证通过数：{sv['verified']}，取 Top30")
