// 合并 4 个 chunk 的 Chainbase Registered 事件 → 去重 agent → 解码 agentURI → 生成 raw json
// 输出: data/chainbase_agents_raw.json
const fs = require("fs");
const path = require("path");
const ROOT = path.join(__dirname, "..");
const DATA = path.join(ROOT, "data");
const SQLDIR = path.join(__dirname, "sql");
const chunkFiles = [1, 2, 3, 4].map((i) => path.join(SQLDIR, `erc8004_chainbase_chunk${i}_result.json`));

function decodeAbiString(hex) {
  if (!hex || hex === "0x") return "";
  const h = hex.slice(2);
  if (h.length < 128) return "";
  const offBytes = parseInt(h.slice(0, 64), 16);
  if (!Number.isFinite(offBytes) || offBytes * 2 + 64 > h.length) return "";
  const len = parseInt(h.slice(offBytes * 2, offBytes * 2 + 64), 16);
  if (!Number.isFinite(len) || len === 0) return "";
  const body = h.slice(offBytes * 2 + 64, offBytes * 2 + 64 + len * 2);
  try { return Buffer.from(body, "hex").toString("utf8"); } catch (e) { return ""; }
}

let rows = [];
for (const cf of chunkFiles) {
  const j = JSON.parse(fs.readFileSync(cf, "utf8"));
  const d = j.data;
  if (d.status !== "FINISHED") { console.error("chunk not finished:", cf, d.status); process.exit(1); }
  rows.push(...d.data);
  console.log("loaded", path.basename(cf), d.data.length, "rows");
}
console.log("total rows:", rows.length, "(expect 59644)");

// event uniqueness
const evKeys = new Set();
for (const r of rows) evKeys.add(r[4] + ":" + r[5]);
console.log("unique events (tx_hash:log_index):", evKeys.size);

// group by agent id, keep latest by (block_number, log_index)
const latest = new Map();
for (const r of rows) {
  const [idStr, owner, block, ts, tx, logIdx, data] = r;
  const prev = latest.get(idStr);
  if (!prev || block > prev.block || (block === prev.block && logIdx > prev.logIdx)) {
    latest.set(idStr, { agent_id: idStr, owner, block, ts, tx, logIdx, data });
  }
}
console.log("unique agent ids:", latest.size);

// build records + uri stats
const stats = { http: 0, https: 0, data: 0, ipfs: 0, other: 0, empty: 0 };
let dataJsonOk = 0, dataJsonBad = 0;
const fieldCounts = {};
const recs = [];
let uriChars = 0;
for (const [id, e] of latest) {
  const uri = decodeAbiString(e.data);
  uriChars += uri.length;
  let kind;
  if (!uri) kind = "empty";
  else if (uri.startsWith("https://")) kind = "https";
  else if (uri.startsWith("http://")) kind = "http";
  else if (uri.startsWith("data:")) kind = "data";
  else if (uri.startsWith("ipfs://")) kind = "ipfs";
  else kind = "other";
  stats[kind]++;
  let card = null;
  if (kind === "data") {
    const i = uri.indexOf("base64,");
    if (i >= 0) {
      try {
        const txt = Buffer.from(uri.slice(i + 7), "base64").toString("utf8");
        card = JSON.parse(txt);
        for (const k of Object.keys(card)) fieldCounts[k] = (fieldCounts[k] || 0) + 1;
        dataJsonOk++;
      } catch (err) { dataJsonBad++; card = null; }
    }
  }
  recs.push({
    agent_id: id,
    owner: e.owner,
    uri,
    uri_kind: kind,
    card_name: card && typeof card.name === "string" ? card.name.slice(0, 120) : "",
    card_x402: card && card.x402Support === true ? true : false,
    block_number: e.block,
    block_timestamp: e.ts,
    tx_hash: e.tx,
    log_index: e.logIdx,
  });
}
console.log("uri stats:", JSON.stringify(stats));
console.log("data uri json ok/bad:", dataJsonOk, dataJsonBad);
console.log("card field counts:", JSON.stringify(fieldCounts));
console.log("total uri chars:", uriChars);

fs.writeFileSync(path.join(DATA, "chainbase_agents_raw.json"), JSON.stringify(recs));
console.log("wrote data/chainbase_agents_raw.json", fs.statSync(path.join(DATA, "chainbase_agents_raw.json")).size, "bytes");
