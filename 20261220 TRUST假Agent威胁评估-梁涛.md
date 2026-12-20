# 假 Agent 欺骗前提评估（模式成立的核心前提）

> 评估日期：2026-12-20T08:10+03:00 · 全部基于公开数据，不编造
> 这是整个模型成立的**核心前提**：如果"被假 Agent 欺骗"现在不发生、未来也不会大量出现，那没人需要这个服务。

---

## 1. 现在有没有人被假 Agent 欺骗？——有，且已被多源证实

### 1.1 链上数据证据（ERC-8004 注册的"空壳"问题）
- 跨 29 链 **226 万+ agent 注册**（2026-12-17 数据，[8004scan](https://8004scan.io/)），半年从 <400 涨到 226 万，约 1000 倍。
- **注册≠活体**：单一个匿名钱包注册了 **9,967 个空壳**（[ETHGlobal "8004 Reality Check"](https://ethglobal.com/showcase/8004-reality-check-2gn2x)），前 20 个钱包占 55% 注册量。
- **52% 是空壳**或两个 mass-minted NFT 集合（[The Wallet Shift](https://ethglobal.com/showcase/the-wallet-shift-pqdxy)），34,569 注册里只有 **711 个**真实可调用服务、**105 个**通过 3 人 Sybil 反假验证。
- **含义**：今天任何调用方，在 ERC-8004 上看到的"agent"大概率是空壳/假号，无法判断真还是假——**这本身就是欺骗的现状**。

### 1.2 安全威胁情报证据（x402/agent 冒名诈骗）
- **`solana-x402-gpt.vercel.app`**：2026-01-04 被 PhishDestroy 记录，VirusTotal 10/91 引擎报警，Google Safe Browsing 标记为**危险**，冒充 Solana 品牌做加密货币诈骗，试图窃取代币/凭证（[PhishDestroy](https://phishdestroy.io/zh/domain/solana-x402-gpt.vercel.app/)）。
- **`x402agent.tech`**：2026-01-13 被 Gridinsoft 标记为**钓鱼**，模仿品牌 + 时间压力 + 索要凭证/支付数据（[Gridinsoft](https://de.gridinsoft.com/online-virus-scanner/url/x402agent-tech)）。
- **AI 诈骗已超过传统钓鱼**：Akamai《State of the Internet》报告，AI 驱动的诈骗检测量翻倍到 **640 万次**，诈骗攻击生命周期缩短到 22 天，攻击者用 AI 自动构建诈骗基础设施（[ETEdge Insights 转述](https://etedge-insights.com/technology/cyber-security/ai-scams-overtake-phishing-as-cybercrime-turns-into-an-industrialised-business/)）。
- **Anthropic 威胁情报（2026-09）**：一个中国 app 工作室用 Claude 搭建了 **4,700+ 个 AI 人格**，两周内与 25,000 名用户对话，混入真人做"真实性检查"降低受害者警惕（[Anthropic Countering misuse](https://www.anthropic.com/threat-intelligence-report-september-2026)）。

### 1.3 业界/机构已正视此风险
- **6 家大行（2026-09-22）**联合发布《Building Trust in Agentic Commerce》原则文件，开篇就是"当你的 AI agent 买错了东西，谁买单？"，警告 agent 可能提高诈骗/欺诈风险（[FIDO Alliance TWIF](https://fidoalliance.org/twif-whose-agent-is-it-anyway-this-week-in-fraud/)）。
- **John Lewis**：AI agent 发起的搜索占比一年内从 **0.3% 涨到 2.5%**——自主购物者已在实际流量中出现，欺骗风险随之到来。
- **Visa**（2026-08）：Agentic Commerce 风险报告，明确指出 fraud 可"规模化自动化"，AI 让诈骗基础设施构建更快（[Visa](https://jm.review.visa.com/partner-with-us/info-for-partners/blog/agentic-commerce-risks-and-ai-security-explained.html)）。
- **美国运通 ACE 协议（2026-04）**：首次把信用卡持卡人保护条款延伸到"已注册 AI 代理发起的交易"——说明**监管和卡组织已认定"agent 交易"会产生消费者保护问题**（[NIFD 访谈](http://www.nifd.cn/interview/Details/5220)）。

**结论 1：现在"被假 Agent 欺骗"已经真实发生，且被链上数据、安全厂商、大行、卡组织多源证实。这不是假设，是现状。**

---

## 2. 未来会不会更多、大量出现？——会，且是确定趋势

### 2.1 结构性原因（为什么会"大量"而非"偶发"）
1. **注册门槛极低**：ERC-8004 注册 = 一笔链上交易，**注册是免费的、无门槛的、不可撤销的**（ainvest 报道：注册是"transaction, not an investment"）。任何攻击者可以**批量造号**。
2. **agent 经济规模指数增长**：注册从 <400（2026-01）到 226 万（2026-12），1000 倍；x402 结算从 0 到 Q1 2026 突破 $50M。**被骗的潜在受害者池同步指数增长**。
3. **AI 让诈骗工业化**：Akamai 报告明确——AI 让诈骗"自动化工作流 + 定制社工 + 快速构建犯罪基础设施"，**不再需要协调的人工团队**，单人即可批量造。
4. **身份可持续性差**：子 agent spawn 完就销毁（你之前指出的），攻击者**销毁后可干净重启**——TrustAgent 项目原文："A malicious agent can transact, abandon its wallet, and restart clean"（[TrustAgent ETHGlobal](https://ethglobal.com/showcase/trustagent-cmaok)）。这决定了**欺骗可以无限次重复**，不是一次性事件。
5. **支付主体从人变 agent**：智能体支付把"交易意图形成机制"重构，模型幻觉可能导致**非预期订单**，风险链条从推荐→决策→下单→支付→售后全链路延长（[NIFD](http://www.nifd.cn/interview/Details/5220)）。

### 2.2 时间线预判
| 阶段 | 趋势 | 欺骗形态 |
|---|---|---|
| 现在（2026-12） | 已发生，规模小但真实 | 空壳注册、品牌冒充、假服务端点 |
| 2027-H1 | 指数增长期，基数翻数倍 | 批量造号、自买自卖刷分、假 Agent Card |
| 2027-H2 后 | agent 经济规模化，买方体量大 | 复杂的多 agent 协作骗局、跨链身份伪装、系统性欺诈 |

**结论 2：未来"大量出现"是确定趋势，由"注册低门槛 × 基数指数增长 × AI 工业化 + 身份可销毁重启"四个结构性因素决定，不是猜测。**

---

## 3. 这个前提对模型成立意味着什么

**前提成立**：假 Agent 欺骗是现状 + 趋势，因此"调用方在调用 agent 前需要判断它靠不靠谱"是**真实、持续、增长的需求**。

但有一个**必须诚实标注的边界**：

### 3.1 边界：需求是"真"的，但"付费意愿"需要 M0 验证
- 需求真实 ≠ 有人愿意付费。**买方（x402 调用方）的付费意愿需要 M0 闸口验证**：30 天 50% 种子月调用 >10 次才算通过。
- 如果 M0 不过，说明"有需求但没付费意愿/付费规模不够"，**不是需求不存在，是商业模式在当前时点站不住**——要止损换赛道（比如转向 A2H 订阅、或企业合规合作），不是硬撑。
- **止损逻辑**：假 Agent 欺骗是确定趋势（需求长期在），但**短期买方池的付费意愿是变量**。M0 就是测这个变量。

### 3.2 我们怎么"接住"这个需求（不是唯一，是差异化承接）
1. **不做"身份验证"（t54/NeuralTrust 做）**，做**"信任分计算"**：调用方需要的不是"这是真身份"，而是"它历史有没有坑过人、谁背书过、真付过钱吗"——EigenTrust + 关系图谱回答这个。
2. **分可解释 + 链上可复核**：买方不盲信我们的分，能用 BigQuery 复核每个分的证据。这是"公信力"，区别于"官方盖章"。
3. **append-only 图谱**：欺骗者"销毁重启"后，历史记录留在图谱里（被投诉/被支付的记录不可逆），**新身份也背不走旧污点**——这是我们接住"身份可销毁重启"这个欺骗手段的核心武器。

---

## 4. 诚实标注
- 所有数据来自公开来源（8004scan / ETHGlobal / PhishDestroy / Gridinsoft / Akamai / Anthropic / FIDO / Visa / NIFD），**没有编造任何案例或数字**。
- "未来大量出现"是**基于结构性因素的趋势推断**，不是已发生的事实。结构因素（注册低门槛、基数指数增长、AI 工业化、身份可销毁）都是可验证的。
- **不夸大**：需求确定，但短期付费意愿是变量，用 M0 闸口实测，不凭感觉下"一定赚钱"的结论。
- 红线：不碰资金池 / 不做稳定币结算 / 人民币不通流 ✅；数据不出境 ✅；文案零"认证/可信/担保"，只讲"信任分/查询/数据" ✅。
