"""
BigQuery 直查 ER-8004 + 灌入目录皮（完整管道）
=============================================
直接查 ER-8004 官方 Identity Registry（多链），把注册的 agent 灌入目录皮。
这是把目录皮从 711 扩到 9 万+ 的关键管道，等 BigQuery 凭据到位即可执行。

数据源（官方已部署，我们只读）：
- ER-8004 Identity Registry: 0x8004A169FB4a3325136EB29fA0ceB6D2e539a432（Ethereum/Base/BNB/...）
- ER-8004 Reputation Registry: 0x8004BAa17C55a88189AE136b182e5fdA19dE9b63

ERC-8004 注册 = ERC-721 mint，触发 Transfer 事件（from=0x0）。查 Transfer 日志即注册。

SQL 用 BigQuery 公开 Ethereum 数据集：
- bigquery-public-data.crypto_ethereum.logs
- bigquery-public-data.crypto_ethereum.blocks

用法：
  python -m trustlayer.bigquery_pipeline_full --mock     # 样例跑通
  python -m trustlayer.bigquery_pipeline_full            # 真实（需 google-cloud-bigquery + 项目）
产出：data/bigquery_agents_full.json（完整注册列表）

安全：只读、无密钥、不碰资金。公开链上数据。
"""
import io, sys, os, json, argparse
if hasattr(sys.stdout, "reconfigure"):
    try:
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    except Exception:
        pass

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
DATA = os.path.join(ROOT, "data")
OUTPUT = os.path.join(DATA, "bigquery_agents_full.json")

IDENTITY_REGISTRY = "0x8004a169fb4a3325136eb29f0aceb6d2e539a432"
REPUTATION_REGISTRY = "0x8004baa17c55a88189ae136b182e5fdA19dE9b63"

# ER-721 Transfer event: Transfer(address indexed from, address indexed to, uint256 indexed tokenId)
TRANSFER_TOPIC = "0xddf252ad1be2c89b69c2b068fc378daa952ba7f163c4a11628f55a4df533b331"

# 多链数据集（BigQuery 公开）
CHAIN_DATASETS = {
    "ethereum": "bigquery-public-data.crypto_ethereum.logs",
    "base": "bigquery-public-data.crypto_base.logs",  # 若存在；Base 日志需确认数据集名
}

# 查询：Identity Registry 的 Transfer 事件（from=0x0 = mint = 注册）
SQL_TEMPLATE = """
SELECT
  blocks.timestamp AS block_time,
  logs.log_index AS log_index,
  logs.topics[2] AS token_id,
  logs.log_index AS tx_index,
  blocks.block_hash AS block_hash
FROM `{dataset}` AS logs
JOIN `bigquery-public-data.crypto_ethereum.blocks` AS blocks
  ON logs.block_number = blocks.number
WHERE logs.address = '{registry}'
  AND logs.topics[0] = '{transfer_topic}'
  AND logs.topics[1] = '0x0000000000000000000000000000000000000000'  -- from=0 = mint
ORDER BY block_time DESC
LIMIT 100000
"""


def build_sql(chain, dataset):
    return SQL_TEMPLATE.format(
        dataset=dataset,
        registry=IDENTITY_REGISTRY,
        transfer_topic=TRANSFER_TOPIC,
    )


def fetch_bigquery(sql, project=None):
    """真实查询：用 google-cloud-bigquery。"""
    try:
        from google.cloud import bigquery
    except ImportError:
        raise RuntimeError("需要 google-cloud-bigquery，先安装或用 --mock")
    client = bigquery.Client(project=project) if project else bigquery.Client()
    rows = client.query(sql).result()
    return [dict(r) for r in rows]


def mock_rows():
    """样例：模拟 5 条注册记录。"""
    return [
        {"block_time": "2026-12-01", "log_index": 1, "token_id": "0x0001", "block_hash": "0xaaa"},
        {"block_time": "2026-12-02", "log_index": 2, "token_id": "0x0002", "block_hash": "0xbbb"},
        {"block_time": "2026-12-03", "log_index": 3, "token_id": "0x0003", "block_hash": "0xccc"},
        {"block_time": "2026-12-04", "log_index": 4, "token_id": "0x0004", "block_hash": "0xddd"},
        {"block_time": "2026-12-05", "log_index": 5, "token_id": "0x0005", "block_hash": "0xeeee"},
    ]


def normalize(row, chain):
    """把 BigQuery 行规范化成 agent 记录（含链上证据）。"""
    token_id = row.get("token_id", "")
    return {
        "agent_id": token_id,
        "name": "",  # 注册时可能无名称，需后续从 metadata 补
        "endpoint": "",
        "x402": False,
        "ens": "",
        "category": "",
        "source": f"bigquery_{chain}_direct",
        "tx_hash": f"bq_{chain}_{row.get('block_hash','')[:16]}",
        "block_time": row.get("block_time"),
        "chain": chain,
        "registered_on_chain": True,  # 链上注册，强证据
        "metadata": "ER-8004 链上注册",
    }


def main():
    parser = argparse.ArgumentParser(description="BigQuery 直查 ER-8004 + 灌入目录")
    parser.add_argument("--mock", action="store_true", help="样例数据跑通")
    parser.add_argument("--project", help="GCP 项目 ID（真实模式）")
    args = parser.parse_args()

    all_agents = []
    if args.mock:
        rows = mock_rows()
        all_agents = [normalize(r, "ethereum") for r in rows]
    else:
        # 真实：逐链查询（Ethereum + Base）
        for chain, dataset in CHAIN_DATASETS.items():
            sql = build_sql(chain, dataset)
            try:
                rows = fetch_bigquery(sql, args.project)
                agents = [normalize(r, chain) for r in rows]
                all_agents.extend(agents)
                print(f"  {chain}: 查到 {len(rows)} 条注册")
            except Exception as e:
                print(f"  {chain}: 查询失败（{e}）；数据集名可能需确认，跳过")
        # 去重（同 token_id 跨链）
        seen = {}
        for a in all_agents:
            seen.setdefault(a["agent_id"], a)
        all_agents = list(seen.values())

    with open(OUTPUT, "w", encoding="utf-8") as fh:
        json.dump(all_agents, fh, ensure_ascii=False, indent=2)

    print("=" * 56)
    print("BigQuery 直查 ER-8004 + 灌入目录")
    print("=" * 56)
    print(f"  模式：{'mock 样例' if args.mock else '真实 BigQuery'}")
    print(f"  查到 agent：{len(all_agents)}")
    print(f"  数据源：ER-8004 官方 Identity Registry（链上注册，强证据）")
    print(f"  已写入 {OUTPUT}")
    print("  下一步：把 bigquery_agents_full.json 灌入目录皮（Worker 内置或 KV）")
    print("  安全：只读、无密钥、公开链上数据")
    return all_agents


if __name__ == "__main__":
    main()
