# TRUST M0 · 链上直查结果（20261226 · 修正版）

> 一人公司 · 0 资本 · 周<5h · 红线：不碰资金池/稳定币/人民币；数据不出境；文案零「认证/可信/担保」；只读不写、无密钥、不碰资金；key 只本地备份不 push。

## 一、打通链上查询
- **BigQuery**（gcloud CLI，全自动）：`radiant-firefly-514919-i0`（yiwo2025@gmail.com 已登录）
- **公共 RPC**（免费无 key，agent 能读 JSON）：`mainnet.base.org` / `1rpc.io` / `eth.drpc.org` / `publicnode`（Ethereum + Base）

## 二、认知修正（本段实测推翻旧判断）
1. **`0x8004A169…` Identity Registry 只在 Ethereum 主网部署**（Etherscan 铁证 tx `0x8a5e215f…`，block **24,370,260**，该 tx 发 4 事件含 `Registered`）。**Base 没部署**（1rpc + drpc 两个独立 Base RPC 的 `eth_getCode` 都返回 `"0x"` 无代码）。
   - ⚠️ 推翻旧记录"Base 才有"。QuickNode 文档说 CREATE2 同地址，但 Base 实际无代码——**以实测 RPC 为准**。
2. **ERC-8004 注册发专属 `Registered(agentId, agentURI, owner)` 事件**（topic0 = `0xca52e62c367d81bb2e328eb795f7c7ba24afb478408a26c0e201d155c449bc4a`），**不是**标准 ERC-721 `Transfer`（0xddf252ad）。
   - ⚠️ 我 BigQuery 之前查 0 的两个根因：①查错事件（查 Transfer）②block 裁剪用 24,339,871，但真实首注册在 24,370,260（早了 3 万块，裁没了）。
3. **"9万"是 QuickNode 跨链总量口径**（网页 agent 读不到），主力在 **Ethereum 主网 0x8004A169**（Base 排除），可能含其他 EVM 链。
   - **已实测校正（2026-12-26，见《20261226 TRUST-M0-Chainbase实测结果-梁涛.md》）：Ethereum 主网全量 59,535 个唯一 agentId / 59,644 条 Registered 事件（截至 2026-12-26 18:14 UTC）。9 万未证实。**

## 三、BigQuery 额度止损（诚实数字）
- 本月累计扫描 **995.69 GiB ≈ 1.07 TB**（真实 job 记录：447GB×2 + 101GB，不是我估算的"480×2"）。
- 第三条（Registered COUNT）报 `quota exceeded: free query bytes scanned` 被拒；**项目未开 billing → 未扣费，实际 $0**。
- 教训：1TB/月免费是**按月累计**；447GB 那条"事件分组"本可省（101GB 的 COUNT 就够判断）。
- **1 月 1 日 UTC 免费额度重置** → 届时用**一条 101GB 的 COUNT**（不再多烧）查 Ethereum 主网 `Registered` 真数。
  - ✅ 已不需要：2026-12-26 用 Chainbase SQL 实测到 59,535 唯一 agent（见《20261226 TRUST-M0-Chainbase实测结果-梁涛.md》）。

## 四、要拿全量注册的三条路径
| 路径 | 说明 | 卡点 |
|---|---|---|
| ① 等 BigQuery 1/1 重置 | 免费；1 条 101GB COUNT 查 Ethereum 主网 Registered | 等几天，$0 |
| ② Chainbase key | ✅ 已完成（2026-12-26）：注册 + 建项目（trust-erc8004）拿到 key，SQL API 实测 Ethereum 主网 59,535 唯一 agent（59,644 条 Registered） | — |
| ③ 公共 RPC（无 key，agent 可读） | 免费；近期非 archive 段可查；全历史 archive 各 RPC 要 token / 限流 | 9万 全历史需 archive（付费或 token） |

## 五、seeder 注入 bug 已修（本段）
- **根因**：`trust-directory.js` 的 `loadDirectory()` **优先读 KV `directory_latest`**，只有 KV 空才 fallback 到内联 `SEED_AGENTS`(711)。旧 seeder 的 `js.replace("__SEED_DIRECTORY__",…)` 因无占位符 = **no-op**；且改内联 JS 对灌 9万 无意义（9万 内联会超 Worker bundle 限制）。
- **修复**：`trustlayer/directory_seeder.py` 改成生成 **KV 值文件** `data/kv_directory_latest.json`（紧凑 JSON `separators=(",",":")`）+ **25MB 大小校验** + 提示 `wrangler kv:put TRUST_DIRECTORY_KV directory_latest --file …`。
- **验证通过**：跑通（711 快照 + 5 链上新增 = 716，KV 值文件 0.14MB ✓ 在 25MB 限内）。⚠️ 这 5 条是 mock 占位（agent_id 0x0001..0x0005，tx_hash bq_ethereum_0xaaa），**从未上传 KV**（当时 KV 为空）。
- **2026-12-26 已用 Chainbase 真实数据替换**：59,535 条（合并后 59,536）→ data/kv_directory_latest.json 20.08MB → `wrangler kv key put directory_latest --path … --namespace-id 78f91701eef84fe986bce0dac0b85bf0 --remote` 上传成功；Worker /health → total 59536 / shown 713。详见《20261226 TRUST-M0-Chainbase实测结果-梁涛.md》。

## 六、gcloud 本地路径（可复用）
- 安装：`C:\Users\HUAWEI\gcloud\google-cloud-sdk\`
- 每次调用前设：
  ```
  $env:CLOUDSDK_PYTHON = "C:\Users\HUAWEI\.dsh\dsh-runtimes\dsh-primary-runtime\dependencies\python\python.exe"
  $env:CLOUDSDK_ROOT_DIR = "C:\Users\HUAWEI\gcloud\google-cloud-sdk"
  $env:PATH = "C:\Users\HUAWEI\gcloud\google-cloud-sdk\bin;" + $env:PATH
  ```
- 查询：`& "C:\Users\HUAWEI\gcloud\google-cloud-sdk\bin\bq.cmd" query <SQL>`
