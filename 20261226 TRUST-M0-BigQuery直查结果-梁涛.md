# TRUST M0 · BigQuery 直查结果（20261226）

> 一人公司 · 0 资本 · 周<5h · 红线：不碰资金池/稳定币/人民币；数据不出境；文案零「认证/可信/担保」；只读不写、无密钥、不碰资金。

## 一、打通 BigQuery 成功
- **gcloud CLI 路线**（非浏览器，可全自动）：装 gcloud 589.0.0（zip 官方归档）→ DSH Python 跑 `gcloud.cmd`（设 `CLOUDSDK_PYTHON`）→ `gcloud auth login`（OAuth，**yiwo2025@gmail.com** 已登录）
- 项目：`radiant-firefly-514919-i0`（My Project 32057，PROJECT_NUMBER 946970961645）
- 查询命令：`bq query`（内置 bq 2.1.40），`--dry_run` 先算成本再真查

## 二、查询结果（诚实数据点）
| 查询 | 结果 |
|---|---|
| Ethereum 主网 Identity Registry `0x8004a169…` 注册（Transfer from=0x0，block≥24339871） | **0 条** |
| 该地址主网**所有事件类型**（不限 topic，block≥24339871） | **0（连事件分组都空）** |
| 该地址在 Ethereum 主网 `contracts` 表 | **无记录** |
| 全表扫描量（无 block 裁剪） | 1.89TB；加 `block_number≥24339871` 裁剪后 **480GB**（在 1TB 免费额度内） |

## 三、关键认知修正（M0 止损判断依据）
1. **Identity Registry `0x8004a169…` 不在 Ethereum 主网**（contracts 表无记录 = 主网未部署此地址），它是 **Base（L2）的合约**。
2. 官方 BigQuery 链上公开数据集**只有 `crypto_ethereum` + `crypto_bitcoin`，没有 Base**（探测 crypto_base / crypto_base_mainnet / base 全 Access Denied=表不存在）。
3. **"9万注册"真实分布在 Base（L2）**（QuickNode ERC-8004 explorer 跨链口径，主要是 Base），**不是 Ethereum 主网**。
4. **结论：BigQuery 直查路径对 ER-8004 真实注册数据无效**——查的是主网，主网没数据；Base 无公开数据集。

## 四、要拿 Base 真实 9万的可行路径（下一步）
- **A · 免费 Base RPC API**：Chainbase（1000 免费 credits）/ QuickNode（100万免费 RPC）→ 查 Base 上 `0x8004a169…` 的 ERC-721 Transfer(from=0x0) 注册数 + token 列表 → 灌入目录皮。需免费注册拿 API key。
- **B · QuickNode explorer 网页口径**：erc-8004.quicknode.com 直接看 9万 口径（用户能看，agent 读不到网页）→ 仅作量级锚，不自动灌数。
- **C · 维持现状**：目录皮 711（The Wallet Shift 主皮，已上线）+ 链上证据用 A/B 口径标注。

## 五、成本诚实记录
- 已执行 4 条查询：COUNT 全表 dry-run（未扣费）+ 加裁剪 COUNT 真查（480GB，**在 1TB 免费额度内，未扣费**）+ 事件分组（480GB 免费）+ contracts 查（小表，免费）。
- 实际扣费：预计 **$0**（都在 1TB 免费额度内；若该月已用满免费额度则 480GB×$6/TB≈$2.88）。

## 六、gcloud 本地路径（可复用）
- 安装：`C:\Users\HUAWEI\gcloud\google-cloud-sdk\`
- 每次调用前设：
  ```
  $env:CLOUDSDK_PYTHON = "C:\Users\HUAWEI\.dsh\dsh-runtimes\dsh-primary-runtime\dependencies\python\python.exe"
  $env:CLOUDSDK_ROOT_DIR = "C:\Users\HUAWEI\gcloud\google-cloud-sdk"
  $env:PATH = "C:\Users\HUAWEI\gcloud\google-cloud-sdk\bin;" + $env:PATH
  ```
- 查询：`& "C:\Users\HUAWEI\gcloud\google-cloud-sdk\bin\bq.cmd" query <SQL>`
