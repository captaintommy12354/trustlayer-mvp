# TRUST — a trust data layer for ERC-8004 agents and MCP skills

A small, self-hosted directory and read-only API for ERC-8004 agents (Ethereum mainnet) and MCP skills.
It is free to query, runs on Cloudflare Workers, and is deliberately conservative about what it claims:
every number below is measured, and the limits are stated next to it.

- **Directory / API base**: https://trust-directory.yiwo2025.workers.dev
- **Discovery card**: https://trust-directory.yiwo2025.workers.dev/.well-known/agent-card.json
- **x402 trust-query demo backend**: https://trust-x402-backend.yiwo2025.workers.dev/health

> Status: early MVP. No token, no paid product yet. The x402 query backend is a demo that simulates
> settlement; it does not move real money.

## What is in the directory

- **65,594** unique agents registered on the Ethereum mainnet ERC-8004 Identity Registry
  (`0x8004a169…a432`) as of the 2026-12-27 snapshot (Chainbase SQL snapshot on 12-26 plus an incremental
  `Registered` collection that added 6,059 agents on 12-27).
- **Brush/sybil filter** (heuristic, evidence-driven, see `data/sybil_report.json`): 24 owners controlling
  **45,064** agents (68.7%) meet the `confirmed_sybil` rule (burst registration plus empty metadata, or burst
  plus single-reviewer feedback); 3 owners / 892 agents are `suspect`. **Effective agents: 20,530** (clean 19,638 + suspect 892).
  The label is a heuristic cluster tag over public on-chain data, not something the chain itself declares.
- Directory index total: **20,589** (the 20,530 effective agents merged with an earlier 711-entry snapshot;
  710 overlap, 1 extra agent id only in the old snapshot).
- **Screened subset: 251** agents pass the directory screening threshold (trust score >= 60, has an
  endpoint, has at least one piece of evidence). `with_x402`: 135, `with_trust` (has a trust score): 97.
  Only this subset is searchable through `/api/search` and `/api/agent/<id>`.
- **300** MCP skills from the MCP Registry went through static pattern review and a graph trust score:
  0 ALLOW / 300 REVIEW / 0 BLOCK. `skills_with_wallet`: 0 (no wallet linkage) — treat the scores as thin.
- The 3 demo seeds used in early tests (Heyron, Felix, Vugola) are **not** in the on-chain directory.

## API (all GET, JSON)

| Endpoint | What it returns |
|---|---|
| `/health` | service status, index totals |
| `/api/stats` | agent + skill counts, brush/sybil totals, screening thresholds |
| `/api/sybil/latest` | latest daily brush-monitor record (totals, delta, top clusters) |
| `/api/sybil/check?owner=<0x...>` | owner-level heuristic label: `confirmed_sybil` / `suspect` with evidence, `clean` (in directory, not flagged), or `unknown` (not indexed); `flagged` is the boolean to branch on |
| `/api/radar/latest` | latest agent-radar snapshot: headline, 3d-vs-28d anomaly alerts, real-vs-brush comparison, patterns, hypothesis hints |
| `/api/agents/callable?need=<what you need>` | measured callable agents (KV `callable_agents`): default = 11 machine-callable (a2a card / mcp / x402 402 / json api); `need=` does keyword matching (EN words + ZH bigrams) and returns matched candidates with `match.score` / `match.terms`; `kind=all` exposes all 240 probed, `kind=site_only` the 42 HTML-only pages; **`format=brief`** returns a `text/markdown` one-page brief per match (price, probe timing, how-to-call snippet: MCP tools / A2A `message/send` / x402 payment shape / JSON keys, plus the measured-vs-assumed time-saved note). Local equivalent: `python -m trustlayer.callable_brief "<need>" --save <file>` |
| `/api/search?q=<name>&limit=20` | search within the screened agent subset (251) by name (`limit` 1–100) |
| `/api/agent/<agent_id>` | one screened agent: owner, tx hash, block time, source, `registered_on_chain`, `sybil_status`, `sybil_evidence` (owner-level evidence summary) |
| `/api/skill/search?q=<name>&verdict=<ALLOW\|REVIEW\|BLOCK>&limit=20` | search the 300 reviewed MCP skills |
| `/api/skill/verify?skill_id=<id>` | static review result + trust score + reasons for one skill |
| `/api/skill/<skill_id>` | full skill record |
| `/api/traffic` | last 14 days of natural request counts (KV counter, internal requests excluded) |
| `/.well-known/agent-card.json` | A2A discovery card for the directory itself |

Example:

```bash
curl "https://trust-directory.yiwo2025.workers.dev/api/stats"
curl "https://trust-directory.yiwo2025.workers.dev/api/search?q=EmblemAI"
curl "https://trust-directory.yiwo2025.workers.dev/api/skill/verify?skill_id=<id>"
```

Notes:

- Read-only. Writes return 405. Rate limit: 30 requests/min per IP (per Worker instance).
- Missing ids return 404 JSON; unknown paths return 404 with the endpoint list.
- `X-Trust-Internal: 1` opts a request out of the natural-traffic counter (used by the radar itself).

## What the scores are — and are not

- `trust_rank` is a heuristic TrustRank (0–100) over a public-evidence graph (payments, vouches,
  collaborations, complaints); it comes with reasons and a risk level.
- `/api/skill/verify` combines a static pattern scan (malicious / prompt-injection / high-permission
  keywords) with that graph score into `ALLOW` / `REVIEW` / `BLOCK`.
- This is **not** a certification, endorsement, audit or security guarantee. A missing record means
  "not indexed here", not "unsafe". A `REVIEW` means "evidence is insufficient or something looked
  suspicious", not "malicious".

## Timing radar

`timing_radar.mjs` (Node, zero dependencies) computes a weekly five-signal check and writes
`radar/timing_radar_<date>.md`, `radar/state_<date>.json` and `radar/history.jsonl`:

| Signal | Meaning |
|---|---|
| T1 | natural external requests in the last 14 days (from `/api/traffic`) |
| T2 | weekly growth of unique registered agents (Chainbase SQL, Ethereum mainnet, ~100 credits/run) |
| T3 | demand baseline (x402 buyers / GMV / concentration) — manual, in `radar/manual_watch.json` |
| T4 | official standards / evaluation movements — manual |
| T5 | competitor movements — manual |

Latest board (2026-12-27): all five signals NOT_TRIGGERED → "keep a zero-cost placeholder, do not
scale yet". The radar is a prompt for a human decision, not an automated investment signal.

```bash
node timing_radar.mjs --no-sql   # skip the paid on-chain query
```

## Agent radar (real vs brush — daily anomaly monitor)

`trustlayer/agent_radar.py` rebuilds a daily series from the `block_time` of every registration and
feedback record (backfilled to 2026-01-29), labels each record by its owner's `clean` / `suspect` /
`confirmed_sybil` verdict, and compares the last 3 days with the previous 28-day baseline:

- **SURGE**: 3-day average >= 2.5x the 28-day baseline (and >= +3 absolutely); baseline 0 -> 3-day avg >= 3.
- **DROP**: baseline >= 5 and 3-day average <= 0.4x.
- Feedback metrics are marked `STALE` and excluded from flags when the feedback snapshot is older than the
  registration snapshot (currently feedback data ends 2026-12-20, registrations 2026-12-27).

Outputs: `radar/agent_radar_<date>.md` (human report), `radar/agent_radar_state.json` (all metrics),
`radar/agent_radar_series.json` (full daily series), `radar/agent_radar_history.jsonl`
(one record per date, appended by the daily workflow), and `data/radar_latest.json` (compact copy
pushed to KV `radar_latest` and served at `/api/radar/latest`).

Latest board (2026-12-27): only **brush-up** is triggered — 3-day average of new confirmed_sybil
registrations is 23.6x its 28-day baseline (2,100.7 vs 89.2/day); new clean registrations stay flat
(3-day avg 2.0 vs 4.5 baseline, not a trigger). Across the cumulative snapshot, 68.7% of all registered
agents are `confirmed_sybil` and 98.4% of the feedback received by that group comes from a single top reviewer.
The radar flags hypotheses, not validated opportunities; the mapping to product work is in
`20261228 TRUST异动监控雷达-梁涛.md`.

## Callable agents (measured — not "listed endpoint = works")

`trustlayer/callable_agents.py` probes every `clean` agent that has an `endpoint`
(240 of 19,638 clean agents; GET with an 8s timeout; MCP endpoints also POST JSON-RPC
`initialize` + `tools/list`; x402 402 responses are decoded for price and input/output schema).

Result (2026-12-28): 201 reachable, **11 machine-callable** — a2a_agent_card 2, mcp_endpoint 3,
x402_paywalled 4, json_api 2 — plus 42 HTML-only `site_only` pages and 187 not callable.
Each record carries `call_kind`, `http_status`, evidence (card / MCP server + tools /
x402 price + input example / JSON summary), `fb_reviewers` (distinct feedback reviewers),
`needs` tags and `price_display`.

Outputs: `data/callable_agents.json` (KV `callable_agents`, served at `/api/agents/callable`),
`data/callable_probe_raw.json`. Matching is keyword-level; it does not prove output quality,
and no x402 payment was made. The demand-side assessment (and why "only we have it" does
not hold) is in `20261228 TRUST可调用供给需求匹配-梁涛.md`.

Smoke check (`trustlayer/callable_smoke.py` → `data/callable_smoke.json`, 2026-12-28): called one
read-only tool on each of the 3 MCP servers. All 3 executed; ENS `checkAvailability` returned
`available: true` for the probe name (1.6s), Name Whisper `search_ens_names` returned 7.7KB of
results (5.6s), but 8004Clawd `generate_report` returned only the 45-char line
`Report generated for topic: What is ERC-8004?` — callable is not the same as useful.

## Repository layout

- `worker/` — Cloudflare Workers: `trust-directory.js` (directory + skill API), `trust-x402-backend.js`
  (mock x402 trust query / `/skill`), `wrangler*.toml`.
- `trustlayer/` — Python modules: `trust_graph.py`, `trustrank.py`, `sybil_guard.py`, `api.py`,
  `skill_collector.py`, `skill_review.py`, `skill_trust.py`, `skill_verify.py`, `directory_seeder.py`,
  `agent_radar.py`, `sybil_filter.py`, `daily_sybil_monitor.py`, `callable_agents.py`,
  `skill_kv_seeder.py`, …
- `data/` — snapshots (agent lists, graph edges, skill index, KV value files, `radar_latest.json`,
  `sybil_owner_index.json`).
- `radar/` — timing radar state and boards + agent radar (`agent_radar_*.md/json`, `agent_radar_history.jsonl`).
- `*.md` — the working archive (Chinese): M0 measurements, plans, decision records, channel research.
  Start with `20261226 TRUST-M0-Chainbase实测结果-梁涛.md`,
  `20261226 TRUST技能验证轻量MVP-梁涛.md`, `20261227 TRUST种子触达与登记渠道-梁涛.md`.

## Known limits

- Coverage is Ethereum mainnet only; other chains are not indexed here.
- Only 251 of 20,589 indexed agents are exposed (screened subset); the rest are counted but hidden.
- `confirmed_sybil` / `suspect` are heuristic labels over public data (burst rate, empty metadata, reviewer
  concentration); they can be wrong in both directions. Treat them as candidates for review, not verdicts.
- Skill review is a static keyword/pattern scan, not a sandbox; no wallet links yet.
- No "claim your agent" flow yet.
- Data snapshots are point-in-time; see `radar/` for the latest supply counts.
- The agent radar inherits the heuristic sybil labels and the snapshot dates (feedback data can lag the
  registration data by days; stale feedback metrics are excluded from anomaly flags). Its "opportunity
  hints" are hypotheses triggered by anomalies, not validated commercial conclusions.
- Callable agents are a one-shot probe (2026-12-28): endpoints can go down or change price at any time;
  `callable` means a machine-readable response was observed at probe time, not that output quality or
  safety was verified. No x402 payment was made (we stop at the 402 requirement). The `need=` matcher is
  keyword matching, not semantic understanding; Chinese is matched by character bigrams.
