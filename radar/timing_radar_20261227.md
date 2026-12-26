# 时机雷达 · 20261227

> 生成：2026-12-26T22:39:48.291Z · 脚本 `timing_radar.mjs`（每周跑一次即可）
> **判定：维持零成本占位（未到加码时点）**

## 五信号

| # | 信号 | 当前 | 判定 |
|---|---|---|---|
| T1 | 自然外部调用（14 天） | natural_total=0（/api/search、/api/agent/*、/api/skill/*，不含 X-Trust-Internal 请求） | NOT_TRIGGERED |
| T2 | 供给周增速 ≥ 1% | uniq_agent 59535 → 59549（+14, 0.02%） | NOT_TRIGGERED |
| T3 | 需求扩张（x402 买家/GMV/集中度） | 基线 2026-12: 付费买家 18100, 月 GMV $1540000, 头部占比 88%, 典型买家 $0.19/月 | NOT_TRIGGERED |
| T4 | 官方标准进展（CAICT / ERC-8004） | CAICT Agent Skills 评估已启动（2026-04，百度通过）；ERC-8004 标准暂无通用信任分接口 | NOT_TRIGGERED |
| T5 | 竞品动作（同方向融资/产品） | t54 Labs / NeuralTrust / x402hub / Operator Labs / TrustAgent：方向不同，无新动作（2026-12-23 判定） | NOT_TRIGGERED |

## 供给：ERC-8004 主网注册（Identity Registry `0x8004a169…a432`）

- 唯一 agent：**59549**（上次 59535，本周 +14，0.02%）
- Registered 事件：59658 · 唯一 owner：10994
- 最新区块：26717231 · 最新时间：2026-12-26 21:33:59（UTC）
- 数据来源：chainbase_sql ethereum.transaction_logs，execution 1f8ff93f8513133d23ae8454315bb46a

## 目录与自然流量

- 目录：total 59536 · shown 713 · with_trust 97 · with_x402 135
- 技能：300（ALLOW 0 / REVIEW 300 / BLOCK 0）· skills_with_wallet 0
- 自然调用（近 14 天，已排除雷达/自测请求）：**0**
  - （每天都 0：仍无外部自然调用）

## 链上卡片统计（本地快照，2026-12-26）

- 可解析 data: agent card：10247（带 name 10236）
- 声明 services：1314 · 声明 x402Support=true：4568
- 口径：来自 chainbase_agents_raw.json 的 data-URI 卡片解析，不是全量；截至快照日

## 人工信号（脚本不自动抓新闻；每周花 5 分钟核对 radar/manual_watch.json）

- 需求（T3）：基线 2026-12 — 付费买家 18100、月 GMV $1540000、头部单一卖家占比 88%、典型买家月花 $0.19；本周有变化：否
- 官方（T4）：CAICT Agent Skills 评估已启动（2026-04，百度通过）；ERC-8004 标准暂无通用信任分接口；本周有变化：否
- 竞品（T5）：t54 Labs / NeuralTrust / x402hub / Operator Labs / TrustAgent：方向不同，无新动作（2026-12-23 判定）；本周有变化：否

## 窗口倒计时

- 2026-12-23 判定竞争空白窗口 ≈ 6–18 个月 → 最晚约 **2028-06-23**（还剩 545 天）
- 窗口是估计值，不是承诺；雷达只负责提示，不替代判断

## 本周动作清单（<15 分钟）

- [ ] 看 T1 是否 > 0：有自然调用 → 找到调用方，人工跟进
- [ ] 看 T2 周增速是否 ≥1%：连续两周 WARM → 可考虑加码
- [ ] 打开 manual_watch.json，把 T3/T4/T5 的 changed 改成本周是否看到新变化
- [ ] 红线自检：本周没写过「认证/可信/担保」、没碰资金池/稳定币/人民币

## 数据来源 & 诚实标注

- T1 来自目录 Worker KV 计数（traffic:YYYY-MM-DD），仅统计 /api/search、/api/agent/*、/api/skill/*，带 `X-Trust-Internal: 1` 的雷达/自测请求不计；KV 写入是免费额度内。
- T2 来自 Chainbase SQL（ethereum.transaction_logs，Registered topic0），每次执行约扣 100 credits；查的是 Ethereum 主网，不是全链。
- T3/T4/T5 是人工信号，脚本不做新闻判断；基线数字来自公开口径（2026-12 x402 统计）。
- 本雷达不宣称「可信/认证」，只做数据面板。
