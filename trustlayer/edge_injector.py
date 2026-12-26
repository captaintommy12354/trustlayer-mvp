"""
关系边接入器
=============
种子回 "seed" / 有回执后，自动把关系边沉淀进图谱：
- VOUCH（种子互认背书）
- COLLAB（种子协作）
- HUMAN_VOUCH（真人背书）
- QUERY/PAY（买方活动，待生产网关）

当前自验证已沉淀 661 条 HUMAN_VOUCH；接入器负责后续真实种子接入时的边沉淀。
用法：python -m trustlayer.edge_injector --seed <agent_id> --vouch <co-voucher> --collab <collab-partner>
产出：更新 data/graph_edges.json（append-only）
"""
import io, sys, os, json, argparse
if hasattr(sys.stdout, "reconfigure"):
    try:
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    except Exception:
        pass
HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
DATA_DIR = os.path.join(ROOT, "data")
EDGES_FILE = os.path.join(DATA_DIR, "graph_edges.json")


def load_edges():
    if os.path.exists(EDGES_FILE):
        return json.load(open(EDGES_FILE, encoding="utf-8"))
    return []


def save_edges(edges):
    with open(EDGES_FILE, "w", encoding="utf-8") as fh:
        json.dump(edges, fh, ensure_ascii=False, indent=2)


def add_edge(edges, src, dst, etype, weight=1.0, timestamp=None, note=""):
    ts = timestamp or "2026-12-21"
    edge = {"src": src, "dst": dst, "type": etype, "weight": weight,
            "timestamp": ts, "note": note}
    # 去重：同 src+dst+type+timestamp 不重复加
    existing = {(e["src"], e["dst"], e["type"], e["timestamp"]) for e in edges}
    if (src, dst, etype, ts) not in existing:
        edges.append(edge)
        return True
    return False


def main():
    parser = argparse.ArgumentParser(description="关系边接入器")
    parser.add_argument("--seed", required=True, help="种子 agent_id")
    parser.add_argument("--vouch", help="种子互认的背书方（可多个，逗号分隔）")
    parser.add_argument("--collab", help="种子协作方（可多个，逗号分隔）")
    parser.add_argument("--human", action="store_true", help="真人背书该种子")
    parser.add_argument("--note", default="", help="边备注")
    args = parser.parse_args()

    edges = load_edges()
    added = []

    # 真人背书
    if args.human:
        if add_edge(edges, "HUMAN", args.seed, "HUMAN_VOUCH", 2.0, note="真人背书（接入）"):
            added.append(f"HUMAN -> {args.seed} (HUMAN_VOUCH)")

    # 互认背书
    if args.vouch:
        for v in [v.strip() for v in args.vouch.split(",") if v.strip()]:
            if add_edge(edges, args.seed, v, "VOUCH", 1.0, note=args.note or "互认背书"):
                added.append(f"{args.seed} -> {v} (VOUCH)")
            if add_edge(edges, v, args.seed, "VOUCH", 1.0, note=args.note or "互认背书"):
                added.append(f"{v} -> {args.seed} (VOUCH)")

    # 协作
    if args.collab:
        for c in [c.strip() for c in args.collab.split(",") if c.strip()]:
            if add_edge(edges, args.seed, c, "COLLAB", 0.5, note=args.note or "协作"):
                added.append(f"{args.seed} -> {c} (COLLAB)")
            if add_edge(edges, c, args.seed, "COLLAB", 0.5, note=args.note or "协作"):
                added.append(f"{c} -> {args.seed} (COLLAB)")

    save_edges(edges)

    print("=" * 56)
    print("关系边接入器")
    print("=" * 56)
    print(f"种子: {args.seed}")
    if added:
        print("新增边:")
        for e in added:
            print(f"  + {e}")
    else:
        print("无新增边（可能已存在或无参数）")
    print(f"\n当前图谱边总数: {len(edges)}（append-only）")
    print(f"已写入 {EDGES_FILE}")
    return edges


if __name__ == "__main__":
    main()
