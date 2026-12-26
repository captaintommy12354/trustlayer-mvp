"""
数据采集管道（第一层：只读公开链上数据）
==========================================
从 BigQuery 公开 Ethereum 数据集拉取 ERC-8004 注册/反馈 + x402 结算，
规范化输出 JSON，存 data/ 目录。幂等可重放（按 tx hash 去重）。

数据源（公开、不可篡改）：
- ERC-8004 Identity Registry：agent 注册事件（mint ERC-721）
- ERC-8004 Reputation Registry：giveFeedback 反馈事件
- x402 结算日志：agent 间真实支付流

用法：
  python -m trustlayer.data_collector --mock   # 无 BigQuery 凭据，用样例数据跑通管道
  python -m trustlayer.data_collector           # 真实模式（需配置 BigQuery 凭据）

安全：只读、无密钥、不碰资金、不采集种子未同意的关系。
"""
import argparse
import json
import os
import sys
import io

if hasattr(sys.stdout, "reconfigure"):
    try:
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    except Exception:
        pass

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
DATA_DIR = os.path.join(ROOT, "data")

# 规范化输出文件
AGENTS_FILE = os.path.join(DATA_DIR, "agents.json")        # 注册 + 端点
FEEDBACK_FILE = os.path.join(DATA_DIR, "feedback.json")    # 反馈事件
SETTLEMENT_FILE = os.path.join(DATA_DIR, "settlements.json")  # x402 结算


def ensure_data_dir():
    os.makedirs(DATA_DIR, exist_ok=True)


def load_json(path, default):
    if os.path.exists(path):
        with open(path, "r", encoding="utf-8") as f:
            return json.load(f)
    return default


def save_json(path, data):
    with open(path, "w", encoding="utf-8") as f:
        json.dump(data, f, ensure_ascii=False, indent=2)


def dedup_by_tx(records, key="tx_hash"):
    """按 tx hash 去重，幂等可重放。"""
    seen = {}
    for r in records:
        h = r.get(key)
        if h and h not in seen:
            seen[h] = r
    return list(seen.values())


# ---- 样例数据（mock 模式，模拟链上原始事件）----
def mock_samples():
    return {
        "agents": [
            {"agent_id": "felix-001", "wallet": "0xFELIX...", "endpoint": "https://felix.example/api",
             "tx_hash": "0xmock_felix_001", "registered_at": "2026-12-01T00:00:00Z", "metadata": "self-hosted Go agent gateway"},
            {"agent_id": "heyron-001", "wallet": "0xHEYRON...", "endpoint": "https://heyron.example/api",
             "tx_hash": "0xmock_heyron_001", "registered_at": "2026-12-02T00:00:00Z", "metadata": "agent library"},
            {"agent_id": "vugola-group-01", "wallet": "0xVUGOLA...", "endpoint": "https://vugola.example/api",
             "tx_hash": "0xmock_vugola_001", "registered_at": "2026-12-03T00:00:00Z", "metadata": "15-lobster cluster"},
            {"agent_id": "S1", "wallet": "0xSYBIL1...", "endpoint": "",
             "tx_hash": "0xmock_S1", "registered_at": "2026-12-04T00:00:00Z", "metadata": ""},
            {"agent_id": "S2", "wallet": "0xSYBIL2...", "endpoint": "",
             "tx_hash": "0xmock_S2", "registered_at": "2026-12-04T00:00:00Z", "metadata": ""},
        ],
        "feedback": [
            {"agent_id": "felix-001", "reviewer": "0xREVIEWER1", "score": 5,
             "tx_hash": "0xfb_felix_001", "feedback_at": "2026-12-10T00:00:00Z"},
            {"agent_id": "heyron-001", "reviewer": "0xREVIEWER2", "score": 4,
             "tx_hash": "0xfb_heyron_001", "feedback_at": "2026-12-11T00:00:00Z"},
        ],
        "settlements": [
            {"caller": "0xBUYER_A", "target": "felix-001", "amount_usd": 0.005,
             "tx_hash": "0xsettle_felix_001", "settled_at": "2026-12-15T00:00:00Z", "network": "base"},
            {"caller": "0xBUYER_B", "target": "heyron-001", "amount_usd": 0.005,
             "tx_hash": "0xsettle_heyron_001", "settled_at": "2026-12-16T00:00:00Z", "network": "base"},
        ],
    }


def fetch_wallet_shift(limit: int = 100, offset: int = 0) -> dict:
    """真实公开源：从 The Wallet Shift Search API 拉取真实可调用服务。
    数据源：ERC-8004 Identity registry，经 BigQuery 解码（thewalletshift.com）。
    公开、不可篡改、无需凭据。返回 {total, count, results}。"""
    import urllib.request
    url = f"https://thewalletshift.com/api/services/search?limit={limit}&offset={offset}"
    req = urllib.request.Request(url, headers={"User-Agent": "trust-data-collector/1.0"})
    with urllib.request.urlopen(req, timeout=30) as resp:
        return json.loads(resp.read().decode("utf-8"))


def fetch_all_wallet_shift(page_limit: int = 100, max_pages: int = 20) -> list:
    """分页拉全所有真实服务（最多 max_pages 页，防失控）。"""
    all_results = []
    for page in range(max_pages):
        offset = page * page_limit
        data = fetch_wallet_shift(limit=page_limit, offset=offset)
        results = data.get("results", [])
        all_results.extend(results)
        total = data.get("total", 0)
        if len(all_results) >= total or not results:
            break
    return all_results


def normalize_wallet_shift(raw: dict) -> dict:
    """把 The Wallet Shift 记录规范化为 agent 记录。"""
    # 取第一个 live 端点作为主端点
    endpoint = ""
    for ep in raw.get("endpoints", []):
        h = ep.get("health", {})
        if h.get("status") == "live" and ep.get("url"):
            endpoint = ep["url"]
            break
    return {
        "agent_id": str(raw.get("id")),
        "name": raw.get("name", ""),
        "category": raw.get("category", ""),
        "x402": raw.get("x402", False),
        "protos": raw.get("protos", []),
        "endpoint": endpoint,
        "ens": raw.get("ens") or "",
        "skills_count": raw.get("skills_count", 0) or 0,
        "source": "thewalletshift",
        "tx_hash": f"tws_{raw.get('id')}",  # 稳定去重键
        "registered_at": None,
        "metadata": raw.get("summary", ""),
    }


def fetch_from_bigquery():
    """真实模式：从 BigQuery 公开数据集拉取。
    需要 google-cloud-bigquery 库 + 项目配置。当前环境无凭据时抛错，提示用 --mock。
    SQL 模板见 data_pipeline.md。"""
    try:
        from google.cloud import bigquery  # noqa: F401
    except ImportError:
        raise RuntimeError(
            "真实模式需要 google-cloud-bigquery。当前环境未安装，"
            "请用 --mock 跑通管道，或配置 BigQuery 凭据后安装该库。"
        )
    # 生产版实现：用 bigquery.Client 执行 SQL，遍历结果写入 records。
    # 此处留接口，真实拉取逻辑在 W3-W4 配置凭据后补全。
    raise RuntimeError("真实拉取接口待 W3-W4 配置 BigQuery 凭据后补全，请先用 --real 走公开源。")


def collect(mode: str = "mock"):
    """采集。mode: mock（样例）/ real（公开源 The Wallet Shift）/ bigquery（待补全）。"""
    ensure_data_dir()
    if mode == "real":
        raw = fetch_all_wallet_shift()
        agents_raw = [normalize_wallet_shift(r) for r in raw]
        samples = {"agents": agents_raw, "feedback": [], "settlements": []}
    elif mode == "bigquery":
        samples = fetch_from_bigquery()
    else:
        samples = mock_samples()

    # 合并去重（幂等）
    agents = dedup_by_tx(load_json(AGENTS_FILE, []) + samples["agents"], key="tx_hash")
    feedback = dedup_by_tx(load_json(FEEDBACK_FILE, []) + samples.get("feedback", []), key="tx_hash")
    settlements = dedup_by_tx(load_json(SETTLEMENT_FILE, []) + samples.get("settlements", []), key="tx_hash")

    save_json(AGENTS_FILE, agents)
    save_json(FEEDBACK_FILE, feedback)
    save_json(SETTLEMENT_FILE, settlements)

    return {"agents": agents, "feedback": feedback, "settlements": settlements}


def main():
    parser = argparse.ArgumentParser(description="数据采集管道")
    parser.add_argument("--mock", action="store_true", help="用样例数据跑通管道（无凭据时）")
    parser.add_argument("--real", action="store_true", help="从公开源 The Wallet Shift 拉取真实服务")
    parser.add_argument("--bigquery", action="store_true", help="从 BigQuery 拉取（需凭据，待补全）")
    args = parser.parse_args()

    mode = "bigquery" if args.bigquery else ("real" if args.real else "mock")
    result = collect(mode=mode)
    print("=" * 56)
    print(f"数据采集完成（{'mock 样例' if mode == 'mock' else ('公开源 real' if mode == 'real' else 'BigQuery')}模式）")
    print("=" * 56)
    print(f"  agents      : {len(result['agents'])} 条（注册/服务）")
    print(f"  feedback    : {len(result['feedback'])} 条（反馈）")
    print(f"  settlements : {len(result['settlements'])} 条（x402 结算）")
    print(f"  已写入 {DATA_DIR}")
    print("  幂等可重放：按 tx_hash 去重，重跑不产生重复")
    print("  安全：只读、无密钥、不碰资金、不采集种子未同意的关系")
    return result


if __name__ == "__main__":
    main()
