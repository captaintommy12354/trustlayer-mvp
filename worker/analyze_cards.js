// 分析 data-URI agent card 结构与 other URI 前缀
const fs = require("fs");
const path = require("path");
const recs = JSON.parse(fs.readFileSync(path.join(__dirname, "..", "data", "chainbase_agents_raw.json"), "utf8"));

const prefixCount = {};
let cards = 0, cardsWithServices = 0, cardsWithEndpointField = 0, cardsWithX402 = 0;
const serviceSamples = [];
const otherPrefix = {};
let servicesKinds = {};
for (const r of recs) {
  if (r.uri_kind === "other") {
    const p = r.uri.slice(0, 30).replace(/\s/g, "_");
    otherPrefix[p.slice(0, 20)] = (otherPrefix[p.slice(0, 20)] || 0) + 1;
  }
  if (r.uri_kind === "data") {
    const i = r.uri.indexOf("base64,");
    if (i < 0) continue;
    let card;
    try { card = JSON.parse(Buffer.from(r.uri.slice(i + 7), "base64").toString("utf8")); } catch (e) { continue; }
    cards++;
    if (card.services !== undefined) cardsWithServices++;
    if (card.endpoints !== undefined) cardsWithEndpointField++;
    if (card.x402Support === true || card.x402support === true) cardsWithX402++;
    if (card.services && Array.isArray(card.services) && serviceSamples.length < 5) serviceSamples.push(card.services);
    if (card.services && Array.isArray(card.services)) for (const s of card.services) {
      const k = typeof s === "string" ? "string" : Object.keys(s).join(",");
      servicesKinds[k] = (servicesKinds[k] || 0) + 1;
    }
  }
}
console.log("cards parsed:", cards, "with services:", cardsWithServices, "with endpoints field:", cardsWithEndpointField, "with x402Support true:", cardsWithX402);
console.log("service entry keys:", JSON.stringify(servicesKinds).slice(0, 1000));
console.log("service samples:", JSON.stringify(serviceSamples).slice(0, 1500));
console.log("other prefix (top 25):", JSON.stringify(Object.entries(otherPrefix).sort((a, b) => b[1] - a[1]).slice(0, 25)));
console.log("sample other uris:", recs.filter((r) => r.uri_kind === "other").slice(0, 10).map((r) => r.uri.slice(0, 120)));
// card x402Support spellings
const xk = {};
for (const r of recs) { if (r.uri_kind !== "data") continue; }
