# 双轨数据面板（20261221 周汇总）

> 生成时间：2026-12-21T14:42:58.303Z（UTC）  
> 诚实标注：TRUST x402 当前 = **mock 结算**（settled=simulated），total_usd 是模拟值非真钱。真钱进账要等 W3-W4 接 Coinbase CDP 真 x402 网关。  
> YIWO 开发者真实信号要等 W3-4 免费档上线后攒，本面板先占位 0。

## TRUST 快腿（x402 信任查询）

| 指标 | 值 |
|---|---|
| x402 后端 | https://trust-x402-backend.yiwo2025.workers.dev |
| 累计查询次数（mock） | 2 |
| 累计 mock 结算（USDC on Base） | $0.01 |
| 结算模式 | simulated（simulated=mock / on-chain=真钱） |
| 收款 EOA | 0xfc370A364B9F026993b17283cd4182898E771c8e（MetaMask，助记词用户自持） |
| 3 种子真闭环 | 已配置 |

### 查钱包进账（每周 30min 验收动作）
1. MetaMask 切 Base 网络 → USDC 余额（当前 mock 阶段预期 $0）
2. https://trust-x402-backend.yiwo2025.workers.dev/ledger 看 settled 字段（simulated=还没接真网关）
3. 生产接入后（W3-W4）settled=on-chain 时，MetaMask USDC 才是真进账

## YIWO 慢腿（互操作工具链）

| 指标 | 值 |
|---|---|
| 静态站在线 | 200 ✅ |
| 地址 | https://yiwo.pages.dev |
| 自定义域 | yiwo.me 走 OSS 迁移线（另一对话框管，本脚本只读标记，不碰） |
| 开发者外部访问（W5+ 攒） | 0（占位） |
| 付费意愿信号（W5+ 攒） | 0（占位） |

## 每周动作清单（<30min）
- [ ] 查 MetaMask Base USDC 余额（mock 阶段=0，正常）
- [ ] 看本面板 TRUST tx_count 是否涨（种子真调用后才会涨）
- [ ] 3 种子 DM 有没有回"seed"（seed_dm_log.json）
- [ ] YIWO 静态站 200 没被挡

## 红线自检
- 不碰 OSS/ECS 迁移线 ✅（本脚本只读 yiwo.pages.dev 200 状态）
- 文案零"认证/可信/担保" ✅（本面板只报数字）
- 数据不出境 ✅（TRUST 数据在 Cloudflare Worker KV，YIWO 纯前端）
- 不碰资金池/稳定币结算/人民币流通 ✅（x402 收款到个人 EOA，P2P 出金手动）


---

## 2026-12-21 补充：破局状态（自验证 + 征信模式）

> **诚实标注**：TRUST x402 仍是 mock 结算（settled=simulated），total_usd 是模拟值非真钱；下面是基于公开数据的自验证/征信分，不是真钱进账。

### TRUST 自验证 + 公开数据算分（征信模式，不依赖种子）
| 指标 | 值 |
|---|---|
| 样本数 | 711 |
| 自验证通过（加 HUMAN_VOUCH 图谱锚点） | 661 |
| 未通过（空壳/证据不足） | 50 |
| 图谱边数（HUMAN_VOUCH） | 661 |
| 区分度（SAFE/REVIEW/BLOCK） | {'SAFE': 67, 'REVIEW': 594, 'BLOCK': 50} |
| 模式 | 卖方不接入也有分（征信模式），接入是优化 |
| 诚实标注 | 基线分=公开属性+自验证；关系图谱分待买方真实 PAY/QUERY 数据增强 |

### 3 种子 DM 回执
| 种子 | 状态 |
|---|---|
| Heyron | 已发，无回执（48h 窗已过） |
| Felix | 已发，无回执（48h 窗已过） |
| Vugola-15-lobster | 已发，无回执（48h 窗已过） |

### 下一步
1. 启动 X DM 备用渠道 @VadimStrizheus（Vugola 创始人）再触达 1 次（最多 2 次）
2. 从 97 个高价值候选中批量触达（不再只押 3 个种子）
3. W3-W4 生产 CDP 网关接入（真钱进账）

### 红线自检（补充）
- 不碰资金池 / 不做稳定币结算 / 人民币不通流 ✅
- 数据不出境（公开链上数据 + Worker KV）✅
- 文案零"认证/可信/担保" ✅（只报分数/数据）
