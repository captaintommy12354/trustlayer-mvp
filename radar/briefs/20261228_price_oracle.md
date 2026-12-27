# TRUST Callable Brief — need: "price oracle"

_Generated 2026-12-27 23:13 UTC · probe data 2026-12-27T23:12Z · source: data/callable_agents.json_

**3 matched candidate(s)** among the **11 machine-callable** endpoints we measured out of **240** clean ERC-8004 agent endpoints with an endpoint URL (hit rate 4.6%).

Probe cost: 59.8s wall for all 240 endpoints (16 threads; avg 3772 ms, median 3078 ms per endpoint).

## Match #1 — RedStone Agent · agent_id 25255 · a2a_agent_card

- **match**: 2/2 terms — `price`, `oracle`
- **endpoint**: https://a2a.redstone.finance/.well-known/agent.json
- **how it answers**: A2A agent card (JSON) — standard discovery card
- **price**: free/unknown
- **reviewers**: 22 distinct, 23 feedback entries (0 = no evidence yet, not necessarily bad)
- **probe**: HTTP 200 · 2296 ms · A2A agent card 可达且为合法 JSON
- **what it does**: RedStone Price Oracle Agent | An AI agent providing cryptocurrency price data from RedStone Finance.

### How to call

```bash
curl -s 'https://a2a.redstone.finance/.well-known/agent.json'   # -> agent card JSON (name, description, capabilities)
# A2A message/send (standard shape; NOT exercised by our probe):
curl -s -X POST 'https://a2a.redstone.finance/.well-known/agent.json' -H "Content-Type: application/json" -d '{"jsonrpc": "2.0", "id": 1, "method": "message/send", "params": {"message": {"role": "user", "parts": [{"kind": "text", "text": "<your request>"}]}}}'
```

## Match #2 — ENS Registration Agent · agent_id 26433 · mcp_endpoint

- **match**: 1/2 terms — `price`
- **endpoint**: https://ens-registration.oskamai.com/mcp
- **how it answers**: MCP endpoint (JSON-RPC 2.0) — tools/list returned
- **price**: free/unknown
- **reviewers**: 0 distinct, 0 feedback entries (0 = no evidence yet, not necessarily bad)
- **probe**: HTTP 400 · 5065 ms · MCP 端点 POST initialize 返回 JSON-RPC（HTTP 200）
- **what it does**: ens-agent | checkAvailability: Check if an ENS name is available for registration | getRegistrationPrice: Get the price for registering an ENS name for a specified duration | registerName: Register an ENS name. Requires PRIVATE_KEY environment variable. This performs a two-step commit-reveal process and may take ~60 seconds.

### How to call

```bash
curl -s -X POST 'https://ens-registration.oskamai.com/mcp' \
  -H "Content-Type: application/json" -H "Accept: application/json, text/event-stream" \
  -d '{"jsonrpc": "2.0", "id": 1, "method": "initialize", "params": {"protocolVersion": "2025-03-26", "capabilities": {}, "clientInfo": {"name": "your-agent", "version": "1.0"}}}'
# -> JSON-RPC result (serverInfo, capabilities). If response has header Mcp-Session-Id, send it on the next call:
curl -s -X POST 'https://ens-registration.oskamai.com/mcp' -H "Content-Type: application/json" -H "Accept: application/json, text/event-stream" -H "Mcp-Session-Id: <sid>" \
  -d '{"jsonrpc": "2.0", "id": 2, "method": "tools/list", "params": {}}'
# -> result.tools[] = {name, description, inputSchema}
```
- `checkAvailability` — required: name; fields: name. Check if an ENS name is available for registration
- `getRegistrationPrice` — required: name; fields: name, years. Get the price for registering an ENS name for a specified duration
- `registerName` — required: name, owner; fields: name, years, owner. Register an ENS name. Requires PRIVATE_KEY environment variable. This performs a two-step commit-reveal process and may take ~60 seconds.

## Match #3 — Name Whisper · agent_id 29402 · mcp_endpoint

- **match**: 1/2 terms — `price`
- **endpoint**: https://namewhisper.ai/mcp
- **how it answers**: MCP endpoint (JSON-RPC 2.0) — tools/list returned
- **price**: free/unknown
- **reviewers**: 0 distinct, 0 feedback entries (0 = no evidence yet, not necessarily bad)
- **probe**: HTTP 400 · 14946 ms · MCP 端点 POST initialize 返回 JSON-RPC（HTTP 200）
- **what it does**: nw-terminal | NW Terminal — AI-powered ENS name search, valuation, and marketplace tools for the autonomous economy. | search_ens_names: Search ENS names using natural language. Supports all query types: - Filtered search: "4-letter words under 0.1 ETH" - Concept search: "ocean themed names" (semantic similarity across 3.5M indexed ENS names) - Creative search: "names for a | enumerate_entities: E

### How to call

```bash
curl -s -X POST 'https://namewhisper.ai/mcp' \
  -H "Content-Type: application/json" -H "Accept: application/json, text/event-stream" \
  -d '{"jsonrpc": "2.0", "id": 1, "method": "initialize", "params": {"protocolVersion": "2025-03-26", "capabilities": {}, "clientInfo": {"name": "your-agent", "version": "1.0"}}}'
# -> JSON-RPC result (serverInfo, capabilities). If response has header Mcp-Session-Id, send it on the next call:
curl -s -X POST 'https://namewhisper.ai/mcp' -H "Content-Type: application/json" -H "Accept: application/json, text/event-stream" -H "Mcp-Session-Id: <sid>" \
  -d '{"jsonrpc": "2.0", "id": 2, "method": "tools/list", "params": {}}'
# -> result.tools[] = {name, description, inputSchema}
```
- `search_ens_names` — required: query; fields: query. Search ENS names using natural language. Supports all query types: - Filtered search: "4-letter words under 0.1 ETH" - Concept search: "ocean themed names" (sem
- `enumerate_entities` — required: category; fields: category, filter. Enumerate ENS-friendly labels for a finite real-world entity category and report which are available vs registered. USE THIS for ANY finite set of real-world pe
- `get_name_details` — required: name; fields: name. Get full details for a specific ENS name including owner, expiry, creation date, tags, active listings (with prices in ETH and USD), active offers, ENSIP-25 age
- `check_availability` — required: names; fields: names. Check availability of one or more ENS names the user named, or labels returned by enumerate_entities. Do NOT feed it names you invented/typed yourself (especial
- `get_similar_names` — required: name; fields: name, limit. Find ENS names semantically similar to a given name using vector embeddings across 3.5M indexed ENS names. Returns similar names with similarity scores, status 
- `get_valuation` — required: name; fields: name. Get a confidence-rated valuation for an ENS name based on comparable sales, entity recognition (Wikipedia/Wikidata), search interest, word frequency, and fame-s
- `get_market_activity` — required: -; fields: eventTypes, collection, limit, offset. Get recent ENS marketplace activity. Covers exactly three event types — SALE, PREMIUM_REGISTRATION and SWAP — and nothing else: it does NOT report listings, sta
- `get_expiring_names` — required: -; fields: status, days, minLength, maxLength, charType, category, dictionaryOnly, sortBy, minGrade, limit. List ENS names by lifecycle window across the WHOLE market — THE tool for "which names are in premium / on Dutch auction", "names in grace period", "what's expi
- `wash_check` — required: -; fields: tx_hash, label, buyer, seller, price_eth. Assess whether an ENS name's sale(s) are WASH TRADING / fake / self-dealt / manipulated volume. THE tool for any "is this wash trading?", "is the sale history o
- `get_wallet_portfolio` — required: wallet; fields: wallet, status, limit, offset. Get all ENS names owned by a wallet address. Returns each name with label, tags, expiry, lifecycle status, registration date, and active listing/offer prices. U
- `find_alpha` — required: -; fields: maxPriceEth, minDiscountPct, minLength, maxLength, charType, minConfidence, limit. Scan the ENS marketplace for alpha — names listed below their valuation. Returns ranked opportunities with a discount %, fair-value range, confidence rating, an
- `get_primary_name` — required: walletAddress; fields: walletAddress. Check what primary ENS name is set for a wallet address (reverse resolution). Returns the ENS name that this address resolves to, or null if no primary name is 
- `provision_agent_identity` — required: purpose, walletAddress; fields: purpose, budgetEth, walletAddress, preferences, agentRegistry. Provision a complete ENS identity for an AI agent in one call. Describe your agent's purpose and budget — get back recommended available names, a multi-step reg
- `make_offer` — required: name, amountEth, walletAddress; fields: name, amountEth, currency, expiryHours, walletAddress. Place an offer (bid) on a registered ENS name on NameWhisper via Seaport 1.6. Returns an unsigned Seaport OrderComponents payload (plus EIP-712 domain/types) th
- `purchase_name` — required: name, walletAddress; fields: name, maxPriceEth, walletAddress, duration, durationYears, action, orderHash, paymentToken, maxPriceUsd, fromAddress. Purchase an ENS name — either buy a listed name from a marketplace or register an available name directly on-chain. For AVAILABLE names: Returns a complete regi
- `bulk_register` — required: names, walletAddress; fields: names, walletAddress, duration, durationYears, paymentToken, fromAddress. Register multiple ENS names in bulk — total 2 transactions (multiCommit + multiRegister) via NWBulkRegistrar. Much cheaper and faster than registering names one
- `create_listing` — required: name, priceEth, walletAddress; fields: name, priceEth, walletAddress, durationSeconds. List an ENS name for sale on NameWhisper's marketplace via Seaport 1.6. Returns an unsigned Seaport OrderComponents payload (plus EIP-712 domain/types) that the
- `cancel_listing` — required: orderHash, walletAddress; fields: orderHash, walletAddress, alsoCancel. Cancel an active ENS name listing by submitting Seaport's cancel() on-chain. Returns the unsigned Seaport cancel() transaction calldata. Your wallet signs and s
- `cancel_offer` — required: orderHash, walletAddress; fields: orderHash, walletAddress, alsoCancel. Cancel an active offer you made on an ENS name. Returns unsigned Seaport cancel() calldata. Only the bidder (the order's offerer) can cancel. If the offer was c
- `accept_offer` — required: orderHash, walletAddress; fields: orderHash, walletAddress. Accept a standing offer on an ENS name you own. Returns unsigned Seaport fulfillOrder() calldata. When you submit this transaction, Seaport atomically: - Pulls 

---

## Time this saves — measured part vs assumed part

- **Measured**: 240 endpoints probed in 59.8s wall clock (avg 3772 ms each), giving 11 machine-callable (4.6%).
- **Assumed** (not measured): finding a candidate in a directory by hand + fetching it + deciding whether it is really an API / MCP / 402 paywall / HTML page takes a person roughly 2–5 minutes per candidate.
- **Implication**: picking randomly from the 240 endpoints, you'd inspect about 22 endpoints before hitting one machine-callable — roughly 44–109 minutes by hand under the assumption above.
- **Caveat**: this is a keyword match over probe output, not an end-to-end quality grade. We have not paid for a call, checked auth, or rated the response. Treat it as a shortlist, not a recommendation.
- Full evidence & every measured field: https://trust-directory.yiwo2025.workers.dev/api/agents/callable?need=<same need>
