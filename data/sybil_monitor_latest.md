# TRUST 刷量监控日报 2026-12-31

生成时间（UTC）：2026-12-31T12:54:38.132953+00:00

## 一、总量

- 链上注册代理：**66073**（独立 owner 10998）
- confirmed_sybil：**45541** 个代理 / 24 个 owner（刷量率 68.9%）
- suspect（保留打标）：892 个代理 / 3 个 owner
- 有效代理（clean + suspect）：**20532**
- 反馈总数：38557

## 二、今日变化

- 新增代理：221（其中 confirmed 220，suspect 0）
- 新增 owner：3
- 新增 confirmed_sybil owner：2 个
  - `0x461a76074596f080dfba414532ab51280611b8e6`：代理 62，单分钟峰值 40，信号 S1_burst, S3_empty
  - `0xde152afb7db5373f34876e1499fbd893a82dd336`：代理 25562，单分钟峰值 300，信号 S1_burst, S2_scale, S3_empty, S4_selfreview
- 判定变化：1 个 owner
  - `0xbc2cad6b5f83068d07d23f4b37b2b833375ea7e1`：None → clean（1 个代理）

## 三、Top 10 owner 集中度

| owner | 判定 | 代理数 | 单分钟峰值 | 名称率 | endpoint率 | 反馈数 | reviewer 数 | 单一占比 | 信号 |
|---|---|---:|---:|---:|---:|---:|---:|---:|---|
| `0xde152afb…` | confirmed_sybil | 25562 | 300 | 2.7% | 2.1% | 34973 | 14 | 99.8% | S1_burst, S2_scale, S3_empty, S4_selfreview |
| `0xd5d6d96f…` | confirmed_sybil | 9989 | 500 | 0.0% | 0.0% | 246 | 6 | 91.1% | S1_burst, S2_scale, S3_empty, S4_selfreview |
| `0xafe3f3ad…` | confirmed_sybil | 1638 | 50 | 0.0% | 0.0% | 0 | 0 | 0.0% | S1_burst, S2_scale, S3_empty |
| `0x671cf64e…` | confirmed_sybil | 1256 | 2 | 0.0% | 0.0% | 10 | 7 | 20.0% | S2_scale, S3_empty |
| `0x5f297b81…` | confirmed_sybil | 779 | 131 | 0.0% | 0.0% | 22 | 2 | 95.5% | S1_burst, S3_empty |
| `0x4ebac33d…` | confirmed_sybil | 639 | 142 | 0.0% | 0.0% | 27 | 2 | 96.3% | S1_burst, S3_empty |
| `0x7f107106…` | confirmed_sybil | 616 | 77 | 0.0% | 0.0% | 20 | 2 | 90.0% | S1_burst, S3_empty |
| `0x2782f7d6…` | confirmed_sybil | 569 | 138 | 0.0% | 0.0% | 19 | 3 | 79.0% | S1_burst, S3_empty |
| `0x6b0b1c8b…` | suspect | 501 | 256 | 100.0% | 0.0% | 26 | 4 | 84.6% | S1_burst |
| `0x2da521cf…` | confirmed_sybil | 495 | 99 | 0.0% | 0.0% | 13 | 2 | 84.6% | S1_burst, S3_empty |

## 四、告警

- ⚠️ 新增 confirmed_sybil owner 2 个（涉及 25624 个代理）

## 五、口径说明

- 判定规则见 `trustlayer/sybil_filter.py`（阈值集中在 THRESHOLDS，可审计、可校准）。
- confirmed_sybil 才从有效代理中排除；suspect 保留并打标 `sybil_status`，不误伤批量发布平台等边界个体。
- 完整 owner 明细见 `data/sybil_report.json`；时序日志见 `data/sybil_monitor_log.jsonl`。
