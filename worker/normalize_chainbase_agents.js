// 把 chainbase_agents_raw.json 归一化成目录可灌入的 agent 记录 → data/chainbase_agents_full.json
const fs = require("fs");
const path = require("path");
const ROOT = path.join(__dirname, "..");
const DATA = path.join(ROOT, "data");
const raw = JSON.parse(fs.readFileSync(path.join(DATA, "chainbase_agents_raw.json"), "utf8"));
const snap = JSON.parse(fs.readFileSync(path.join(DATA, "directory_snapshot.json"), "utf8"));
const snapIds = new Set(snap.map((a) => String(a.agent_id)));

function parseCardFromUri(uri) {
  if (!uri) return null;
  let txt = null;
  if (uri.startsWith("data:")) {
    const i = uri.indexOf("base64,");
    if (i < 0) return null;
    try { txt = Buffer.from(uri.slice(i + 7), "base64").toString("utf8"); } catch (e) { return null; }
  } else if (uri.startsWith("{")) {
    txt = uri;
  }
  if (!txt) return null;
  try { return JSON.parse(txt); } catch (e) { return null; }
}

function httpOnly(u) { return typeof u === "string" && /^https?:\/\//i.test(u); }

function extractFromCard(card) {
  const out = { name: "", endpoint: "", x402: false, ens: "", description: "" };
  if (!card || typeof card !== "object") return out;
  if (typeof card.name === "string") out.name = card.name.trim().slice(0, 120);
  if (typeof card.description === "string") out.description = card.description.slice(0, 200);
  if (card.x402Support === true || card.x402support === true || card.x402 === true) out.x402 = true;
  if (typeof card.ens === "string") out.ens = card.ens;
  if (typeof card.ensName === "string") out.ens = card.ensName;
  const cands = [];
  if (Array.isArray(card.services)) for (const s of card.services) {
    if (!s) continue;
    if (typeof s === "string") { if (httpOnly(s)) cands.push(s); continue; }
    if (typeof s.endpoint === "string" && httpOnly(s.endpoint)) cands.push(s.endpoint);
    if (typeof s.url === "string" && httpOnly(s.url)) cands.push(s.url);
  }
  if (Array.isArray(card.endpoints)) for (const e of card.endpoints) {
    if (typeof e === "string" && httpOnly(e)) cands.push(e);
    else if (e && typeof e.endpoint === "string" && httpOnly(e.endpoint)) cands.push(e.endpoint);
    else if (e && typeof e.url === "string" && httpOnly(e.url)) cands.push(e.url);
  }
  // choose first candidate that is not the URI itself
  if (cands.length) out.endpoint = cands[0].slice(0, 300);
  return out;
}

const out = [];
let withName = 0, withEndpoint = 0, withX402 = 0, withEns = 0, overlap = 0, nonEmptyUri = 0;
let cardParsed = 0;
for (const r of raw) {
  const card = parseCardFromUri(r.uri);
  const info = extractFromCard(card);
  if (card) cardParsed++;
  if (info.name) withName++;
  if (info.endpoint) withEndpoint++;
  if (info.x402) withX402++;
  if (info.ens) withEns++;
  if (r.uri) nonEmptyUri++;
  if (snapIds.has(String(r.agent_id))) overlap++;
  const rec = {
    agent_id: String(r.agent_id),
    name: info.name,
    endpoint: info.endpoint,
    risk_level: "REVIEW",
    owner: r.owner,
    tx_hash: r.tx_hash,
    block_time: r.block_timestamp,
    metadata: "ERC-8004链上注册",
    source: "chainbase_ethereum_direct",
    chain: "ethereum",
    registered_on_chain: true,
  };
  if (info.x402) rec.x402 = true;
  if (info.ens) rec.ens = info.ens;
  out.push(rec);
}

fs.writeFileSync(path.join(DATA, "chainbase_agents_full.json"), JSON.stringify(out));
const f = fs.statSync(path.join(DATA, "chainbase_agents_full.json"));
console.log("records:", out.length, "json bytes:", f.size);
console.log("cardParsed:", cardParsed, "withName:", withName, "withEndpoint:", withEndpoint, "withX402:", withX402, "withEns:", withEns);
console.log("nonEmptyUri:", nonEmptyUri, "overlap with 711 snapshot:", overlap);
// how many would pass screenAgents: has endpoint && (x402||ens||metadata) && (trust_rank==null||>=60||verified)
let pass = 0;
for (const a of out) {
  if (a.trust_rank != null && a.trust_rank < 60 && !a.verified) continue;
  if (!a.endpoint) continue;
  if (!(a.x402 || a.ens || a.metadata)) continue;
  pass++;
}
console.log("chainbase records passing screen:", pass);
// merge estimate
const seen = new Set(snap.map((a) => String(a.agent_id)));
let added = 0; for (const a of out) if (!seen.has(a.agent_id)) added++;
console.log("would add to snapshot (new ids):", added, "total after merge:", snap.length + added);
