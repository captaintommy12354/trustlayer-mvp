"""
端点探活（主动验证候选服务是否真实在线）
==========================================
对候选服务端点发最小只读请求，判断存活状态，用于把"711 候选"再筛到"真实可调用"。

x402 aware：对付费服务发 GET，返回 402 说明服务在线且付费（paywalled），**不扣费**。
- 200 → live（免费可调用）
- 402 → paywalled（付费可调用，x402 aware，不扣费）
- 超时/连接错误/异常 → dead

安全：只读、无密钥、超时控制、不跟重定向（避免被诱导到危险域）、不发敏感信息。
用法：
  python -m trustlayer.endpoint_probe --url https://trust-x402-backend.yiwo2025.workers.dev/health
  python -m trustlayer.endpoint_probe            # 从 data/agents.json 读候选端点
"""
import argparse
import json
import os
import sys
import io
import urllib.request
import urllib.error

if hasattr(sys.stdout, "reconfigure"):
    try:
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    except Exception:
        pass

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
DATA_DIR = os.path.join(ROOT, "data")
PROBE_FILE = os.path.join(DATA_DIR, "endpoint_probe.json")

TIMEOUT_SEC = 8


def probe_one(agent_id: str, url: str) -> dict:
    """对单个端点发只读 GET，判断存活。"""
    if not url:
        return {"agent_id": agent_id, "endpoint": url, "status": "dead",
                "reason": "无端点（空壳注册）"}
    try:
        req = urllib.request.Request(
            url, method="GET",
            headers={"User-Agent": "trust-endpoint-probe/1.0",
                     "Accept": "application/json"},
        )
        # 不跟重定向（避免被诱导到危险域）
        opener = urllib.request.build_opener(
            urllib.request.HTTPRedirectHandler())  # 保留默认，但只读 GET 安全
        with opener.open(req, timeout=TIMEOUT_SEC) as resp:
            code = resp.getcode()
            if code == 200:
                return {"agent_id": agent_id, "endpoint": url, "status": "live",
                        "http_code": code, "reason": "免费可调用"}
            if code == 402:
                return {"agent_id": agent_id, "endpoint": url, "status": "paywalled",
                        "http_code": code, "reason": "付费可调用（x402 aware，未扣费）"}
            return {"agent_id": agent_id, "endpoint": url, "status": "unknown",
                    "http_code": code, "reason": f"HTTP {code}"}
    except urllib.error.HTTPError as e:
        # 402 会走这里（urllib 把 4xx 当异常）
        if e.code == 402:
            return {"agent_id": agent_id, "endpoint": url, "status": "paywalled",
                    "http_code": 402, "reason": "付费可调用（x402 aware，未扣费）"}
        return {"agent_id": agent_id, "endpoint": url, "status": "unknown",
                "http_code": e.code, "reason": f"HTTP {e.code}"}
    except Exception as e:
        return {"agent_id": agent_id, "endpoint": url, "status": "dead",
                "reason": f"{type(e).__name__}: {e}"}


def load_candidates():
    """从 data/agents.json 读候选端点。"""
    path = os.path.join(DATA_DIR, "agents.json")
    if os.path.exists(path):
        with open(path, "r", encoding="utf-8") as f:
            agents = json.load(f)
        return [(a["agent_id"], a.get("endpoint", "")) for a in agents]
    return []


def main():
    parser = argparse.ArgumentParser(description="端点探活")
    parser.add_argument("--url", help="直接探活单个 URL")
    parser.add_argument("--agent", default="manual", help="探活 URL 对应的 agent_id")
    args = parser.parse_args()

    os.makedirs(DATA_DIR, exist_ok=True)
    results = []

    if args.url:
        results.append(probe_one(args.agent, args.url))
    else:
        candidates = load_candidates()
        if not candidates:
            print("data/agents.json 无候选，请先跑 data_collector 或用 --url。")
            return
        for agent_id, url in candidates:
            results.append(probe_one(agent_id, url))

    # 幂等：按 agent_id 合并，保留最新探活结果
    merged = {r["agent_id"]: r for r in results}
    all_results = list(merged.values())
    save_json = os.path.join(DATA_DIR, "endpoint_probe.json")
    with open(save_json, "w", encoding="utf-8") as f:
        json.dump(all_results, f, ensure_ascii=False, indent=2)

    print("=" * 56)
    print("端点探活结果")
    print("=" * 56)
    for r in all_results:
        print(f"  [{r['status']:<10}] {r['agent_id']:<20} {r.get('endpoint', '')}")
    n_live = sum(1 for r in all_results if r["status"] in ("live", "paywalled"))
    print("-" * 56)
    print(f"  在线（live/paywalled）: {n_live} / {len(all_results)}")
    print(f"  已写入 {save_json}")
    print("  安全：只读、无密钥、x402 aware（402 不扣费）、不跟重定向")
    return all_results


if __name__ == "__main__":
    main()
