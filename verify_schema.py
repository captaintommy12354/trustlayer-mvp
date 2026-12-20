"""双轨共用资产自校验：schema v0.1 + Heyron 样例 + Ajv 等价校验（jsonschema 库）"""
import json, sys, io, os
from pathlib import Path
sys.stdout = io.TextIOWrapper(sys.stdout.buffer, encoding="utf-8", errors="replace")
from jsonschema import validate, Draft202012Validator

base = Path(__file__).resolve().parent
schema = json.load(open(base / "agent_capability.schema.json", encoding="utf-8"))
Draft202012Validator.check_schema(schema)
print("[1] schema v0.1 自身通过 Draft 2020-12 元校验（Ajv 等价，YIWO 裁定5复用不重造）")

sample = json.load(open(base / "sample_heyron_capability.json", encoding="utf-8"))
validate(sample, schema)
print("[2] Heyron 样例通过 schema 校验（identity/protocol_adapters 三态/trust_signals 隔离）")

sample2 = json.loads(json.dumps(sample))
sample2["trust_signals"]["trust_rank"] = 72.5
validate(sample2, schema)
print("[3] trust_rank 数字回填通过（TRUST 侧写入合法，YIWO 不产生此值）")

bad = json.loads(json.dumps(sample))
bad.pop("agent_id")
try:
    validate(bad, schema)
    print("[4] [FAIL] 缺 agent_id 未报错")
    sys.exit(1)
except Exception as e:
    print(f"[4] 缺 agent_id 正确报错（required 约束生效）: {e.message[:50]}")

# 双轨衔接点验证：YIWO 填充的 protocol_adapters + TRUST 回填的 trust_rank 能在同一对象共存
assert sample2["capabilities"]["protocol_adapters"]["mcp_tools"]["status"] == "approximate"
assert sample2["trust_signals"]["trust_rank"] == 72.5
print("[5] 双轨衔接点确认：YIWO 适配器数据 与 TRUST 信任分 在同一 agent_capability 对象共存不冲突")
print("ALL PASS — 中间表示 schema v0.1 可用于 W2 Generator Demo 与 TRUST 摄入层")
