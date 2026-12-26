# TRUST M0 · Chainbase 链上直查结果（20261226 · 实测校准「9 万」）

> 一人公司 · 0 资本 · 红线：不碰资金池/稳定币/人民币；数据不出境；文案零「认证/可信/担保」；只读不写；key 只本地备份不 push。

## 一、结论（口径校准）

**实测对象**：ERC-8004 Identity Registry `0x8004a169fb4a3325136eb29fa0ceb6d2e539a432`（Ethereum 主网）
**事件**：`Registered(uint256 indexed agentId, string agentURI, address indexed owner)`，topic0 = `0xca52e62c367d81bb2e328eb795f7c7ba24afb478408a26c0e201d155c449bc4a`
**时间**：2026-12-26 18:14 UTC 之前（链上 max block 26,716,239，区块时间 2026-12-26 18:14:23 UTC）

| 指标 | 实测值 |
|---|---|
| Registered 事件数 | **59,644 条** |
| 唯一 agentId | **59,535 个** |
| 唯一 owner | 10,994 个 |
| 区块范围 | 24,339,925 → 26,716,239 |
| 时间范围 | 2026-01-29 10:31:11 → 2026-12-26 18:14:23 UTC |
| ERC-721 Transfer(from=0x0) mint 数 | 59,644 笔 / 59,535 个唯一 tokenId（与 Registered 完全一致 ✓） |

**口径差异说明**：59,644 − 59,535 = 109，来自 **109 个 agentId 在同一笔交易内被重复 emit 2 次**（owner 相同、tx_hash 相同、区块相邻），不是 109 个新 agent。
**「9 万」的修正**：`9 万+` 是 QuickNode/第三方跨链口径或旧数据。**Ethereum 主网全量截止本次实测为 59,535 个唯一 agent（59,644 次注册）**。截至 2026-12-26，以太坊主网没有 9 万。其他链未取得可核实的全量数据（Base 先前用两个 RPC 的 eth_getCode = 0x 无代码；Chainbase 的 base.transaction_logs 全表扫描 160s 超时，未得结论）。

## 二、数据质量（链上原始字段）

- agentURI（ABI 编码字符串，`topic1`=agentId、`topic2`=owner、`data`=agentURI）
  - 按事件：空 URI 20,172 条；非空 39,472 条（33,157 个不同 URI）
  - 按唯一 agent：https 25,379 / http 13 / data: 10,313 / ipfs 1,103 / 其他 2,655 / 空 20,072
- `data:` URI 是内嵌 agent card（base64 JSON）：可解析 10,247 张，带 `name` 10,246 个；带 `services`（可提取真实 endpoint）1,314 张；`x402Support=true` 4,568 个。
- 归一化后可提取的真实 endpoint：**702 个 agent**；带 name：**12,401 个**。
- 结论：链上注册≠可调用服务。约 2 万条完全没 URI，大量是批量注册的壳；**真正可展示的过筛量远小于注册总量**。

## 三、灌入目录皮（KV）结果

- KV 值文件：`data/kv_directory_latest.json` **20.08MB**（< 25MB 限制），压缩后 gzip ≈ 2.3MB
- 合并：原快照 711 + Chainbase 新增 58,825 = **59,536** 条（去重后）。快照 711 与链上重叠 710，仅 1 个（agent_id 22665）不在本次链上数据里。
- 灌入命令（wrangler 4.176 正确语法，旧版 `kv:put` 已废弃）：
  ```
  wrangler kv key put directory_latest --path data/kv_directory_latest.json --namespace-id 78f91701eef84fe986bce0dac0b85bf0 --remote
  ```
- **验证（线上 Worker 实读 KV）**：
  - `/health` → `{"status":"ok","service":"TRUST directory皮","total":59536,"shown":713}`
  - `/api/stats` → `total_agents: 59536, shown_agents: 713, hidden_agents: 58823, with_endpoint: 713, with_x402: 135, with_trust: 97`
  - `/api/search?q=Vardominator` 命中新数据（agent_id 22666，name Vardominator，endpoint https://www.moltbook.com/u/Vardominator）
  - `/api/agent/22666` 返回 owner / tx_hash / block_time / source=chainbase_ethereum_direct / chain=ethereum / registered_on_chain=true
  - `/api/agent/12619`（无 endpoint 被筛）→ `agent not found`（符合 `screenAgents` 设计）

**两个数字要分开说（文案红线：不夸大为 9 万、不把隐藏量说成可展示量）**：
- `total_agents` = **59,536**：链上注册索引量（自建链上直查，摆脱 The Wallet Shift 单一依赖）
- `shown_agents` = **713**：过筛查（`require_endpoint` 真实服务端点 + 证据）后才在目录展示的量
- `hidden_agents` = **58,823**（空 URI / ipfs / 只有 agentURI 没有可提取 endpoint 等）

## 四、方法与复现（脚本在 worker/，key 不入库）

- 凭据：`worker/.chainbase.env`（CHAINBASE_API_KEY，**已 gitignore**；`worker/.cb_cookies.json` 同）
- 控制台 API：`worker/cb_api.js`（`login`：username=邮箱 + **MD5(密码)**；`exportkey`：作 v2/projects 取 secret_key）
- SQL API（新版 Alpha，异步）：
  1. `POST https://api.chainbase.com/api/v1/query/execute` body `{"sql": "..."}`（Header `X-API-KEY`）
  2. `GET /api/v1/execution/{execution_id}/status` 轮询到 `FINISHED`
  3. `GET /api/v1/execution/{execution_id}/results`
  - 限制：单查询 160s 超时、最多 100k 行；按 `block_number` 区间分段可避开超时（分段后 chunk1 执行仅 3s）。
  - 旧版 `api.chainbase.online/v1/dw/query` 已 404，别用。
  - 429 是限流不是没额度（credits_used 当时为 0），退避 20s 重试即可。
- 查询与执行 ID（均已 FINISHED）：
  - topic0 分组 `b343c74f2fcc76ba9bf455d9e4be11a3`：Registered 59644 / Transfer 78158（Transfer 含 mint+转移，不能当注册数）
  - 去重校验 `7c584dbaa845dfb454bddd0a8a192b20`：cnt 59644 / uniq_agent 59535 / uniq_owner 10994
  - mint 校验 `e8c83e61ac5f98bf1f8fe5a2f33f989a`：mint_cnt 59644 / uniq_minted_token 59535
  - URI 质量 `7db3a92c3ac113449db6decdde8d3cf5`：empty 20172 / non_empty 39472 / uniq uri 33157
  - 全量 4 段：`0d65f0bda27629b8b9b91e096d959f58`（24,339,925–24,500,000 → 25,564）
    `1b6729e07d7344572dfee3dae1d8b63e`（24,500,001–25,500,000 → 10,968）
    `87ff21ddd53be9b9c0387332a5459280`（25,500,001–26,000,000 → 14,352）
    `ad061aaf66cc4c6225bc048999e2a422`（26,000,001–26,716,239 → 8,760）
    → 合计 59,644 ✓
- 处理脚本：`worker/build_chainbase_agents.js`（合并去重+ABI 解码 → data/chainbase_agents_raw.json）
  → `worker/normalize_chainbase_agents.js`（归一化精简 → data/chainbase_agents_full.json，59,535）
  → `python -m trustlayer.directory_seeder`（已改为优先读 chainbase_agents_full.json）
- 成本：credits 已用 **1,600 / 200,000**（16 次执行 × 100，含失败/超时也计费），剩余 198,400。免费额度内。

## 五、下一步（按优先级）

1. **更新对外文案口径**：从「9 万+」改为「Ethereum 主网实测 59,535 个唯一注册 agent（59,644 次注册，截至 12-26）」；说「索引 59,536 / 过筛可展示 713」两个数，不混。
2. 若要用满「9 万」：需枚举其他 EVM 链的 ERC-8004 部署地址（地址可能不同，需先查官方 deployments），不是直接拿 9 万。
3. 数据扩皮下一步：从 25,379 个 https agentURI 中抓取 agent card 提取真实 endpoint（可把 shown 从 713 扩大），但要控制请求量/合规。
4. 商业验证仍是主线（CDP 收第一条真金）；BigQuery 1/1 重置已不再必需（Chainbase 已给出实测）。
