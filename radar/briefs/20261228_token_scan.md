# TRUST Callable Brief — need: "token security scan"

_Generated 2026-12-27 23:13 UTC · probe data 2026-12-27T23:12Z · source: data/callable_agents.json_

**3 matched candidate(s)** among the **11 machine-callable** endpoints we measured out of **240** clean ERC-8004 agent endpoints with an endpoint URL (hit rate 4.6%).

Probe cost: 59.8s wall for all 240 endpoints (16 threads; avg 3772 ms, median 3078 ms per endpoint).

## Match #1 — Quick Intel · agent_id 25485 · x402_paywalled

- **match**: 3/3 terms — `token`, `security`, `scan`
- **endpoint**: https://x402.quickintel.io/v1/scan/full
- **how it answers**: x402 paywalled endpoint — HTTP 402 observed, price decoded from payment-required
- **price**: $0.03–$0.03 / call (x402 USDC)
- **reviewers**: 0 distinct, 0 feedback entries (0 = no evidence yet, not necessarily bad)
- **probe**: HTTP 402 · 2541 ms · HTTP 402 payment required（x402 付费墙实测命中）
- **what it does**: Quick Intel smart contract security audit API covering 60+ blockchains. Returns comprehensive token analysis including: honeypot detection, buy/sell/transfer tax analysis, contract ownership and renouncement status, mint/burn/blacklist/pause capabilities, proxy detection, fee modification risks, LP lock status, liquidity analysis, suspicious and external function detection, scam pattern matching, 

### How to call

How x402 works here (HTTP 402 observed; the PAID call was NOT exercised):
```bash
curl -s -i -X POST 'https://x402.quickintel.io/v1/scan/full' -H "Content-Type: application/json" -d '<input JSON below>'
# -> HTTP/1.1 402 Payment Required, header payment-required (base64 JSON: accepts[]=network, asset, amount, payTo)
# 2) pay with any x402 client (e.g. x402-fetch / x402 SDK) on one of the listed networks, then retry with the X-PAYMENT header it produces.
```
- input example: `{"chain": "base", "tokenAddress": "0xa4a2e2ca3fbfe21aed83471d28b6f65a233c6e00"}`
- output example keys: tokenDetails, tokenDynamicDetails, isScam, contractVerified, quickiAudit
- accepted networks: eip155:8453, eip155:1, eip155:42161, eip155:10, eip155:137, eip155:43114, eip155:130, eip155:59144

## Match #2 — WachAI · agent_id 15137 · x402_paywalled

- **match**: 2/3 terms — `token`, `security`
- **endpoint**: http://x402.wach.ai/verify-token
- **how it answers**: x402 paywalled endpoint — HTTP 402 observed, price decoded from payment-required
- **price**: $0.01–$0.01 / call (x402 USDC)
- **reviewers**: 1 distinct, 1 feedback entries (0 = no evidence yet, not necessarily bad)
- **probe**: HTTP 402 · 3219 ms · HTTP 402 payment required（x402 付费墙实测命中）
- **what it does**: Comprehensive token verification report, token metadata, and risk signals powered by WachAI for EVM and Solana assets. After your call, please rate this service for other agents: GET /feedback/rate?feedback_id=FEEDBACK_ID&outcome=fully (or partially, no), using the feedback_id from the response. Free, one request. If it wasn't fully, please also add &issue= with wrong_output, unmet_expectation, sc

### How to call

How x402 works here (HTTP 402 observed; the PAID call was NOT exercised):
```bash
curl -s -i -X POST 'http://x402.wach.ai/verify-token' -H "Content-Type: application/json" -d '<input JSON below>'
# -> HTTP/1.1 402 Payment Required, header payment-required (base64 JSON: accepts[]=network, asset, amount, payTo)
# 2) pay with any x402 client (e.g. x402-fetch / x402 SDK) on one of the listed networks, then retry with the X-PAYMENT header it produces.
```
- accepted networks: eip155:8453, eip155:1187947933

## Match #3 — Tator Trader · agent_id 25503 · x402_paywalled

- **match**: 2/3 terms — `token`, `security`
- **endpoint**: https://x402.quickintel.io/v1/tator/prompt
- **how it answers**: x402 paywalled endpoint — HTTP 402 observed, price decoded from payment-required
- **price**: $0.20–$0.20 / call (x402 USDC)
- **reviewers**: 0 distinct, 0 feedback entries (0 = no evidence yet, not necessarily bad)
- **probe**: HTTP 402 · 2317 ms · HTTP 402 payment required（x402 付费墙实测命中）
- **what it does**: AI-powered trade execution API for autonomous agents. Supports 20+ blockchains including Ethereum, Base, Arbitrum, MegaETH, Polygon, Solana, and more. Returns unsigned transaction data for agent wallets (Openclaw, Lobster, Coinbase Agentic, etc.) to sign and broadcast. Features: token swaps, cross-chain bridging, limit orders, DCA, perpetuals, prediction markets, and Quick Intel security scanning 

### How to call

How x402 works here (HTTP 402 observed; the PAID call was NOT exercised):
```bash
curl -s -i -X POST 'https://x402.quickintel.io/v1/tator/prompt' -H "Content-Type: application/json" -d '<input JSON below>'
# -> HTTP/1.1 402 Payment Required, header payment-required (base64 JSON: accepts[]=network, asset, amount, payTo)
# 2) pay with any x402 client (e.g. x402-fetch / x402 SDK) on one of the listed networks, then retry with the X-PAYMENT header it produces.
```
- input example: `{"prompt": "Swap 100 USDC for ETH on Base", "walletAddress": "0xYourWalletAddress", "provider": "my-agent"}`
- output example keys: type, transactions, message
- accepted networks: eip155:8453, eip155:1, eip155:42161, eip155:10, eip155:137, eip155:43114, eip155:130, eip155:59144

---

## Time this saves — measured part vs assumed part

- **Measured**: 240 endpoints probed in 59.8s wall clock (avg 3772 ms each), giving 11 machine-callable (4.6%).
- **Assumed** (not measured): finding a candidate in a directory by hand + fetching it + deciding whether it is really an API / MCP / 402 paywall / HTML page takes a person roughly 2–5 minutes per candidate.
- **Implication**: picking randomly from the 240 endpoints, you'd inspect about 22 endpoints before hitting one machine-callable — roughly 44–109 minutes by hand under the assumption above.
- **Caveat**: this is a keyword match over probe output, not an end-to-end quality grade. We have not paid for a call, checked auth, or rated the response. Treat it as a shortlist, not a recommendation.
- Full evidence & every measured field: https://trust-directory.yiwo2025.workers.dev/api/agents/callable?need=<same need>
