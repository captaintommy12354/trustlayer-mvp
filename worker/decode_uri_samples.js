// 解码 erc8004_chainbase_uri_sample_result.json 里的 agentURI 并打印摘要
const fs = require("fs");
const path = require("path");
const file = path.join(__dirname, "sql", "erc8004_chainbase_uri_sample_result.json");
const j = JSON.parse(fs.readFileSync(file, "utf8"));
const rows = j.data.data;
function decodeAbiString(hex) {
  if (!hex || hex === "0x") return "";
  const h = hex.slice(2);
  // offset = first 32-byte word (should be 0x20)
  const off = parseInt(h.slice(0, 64), 16) * 2;
  const len = parseInt(h.slice(off, off + 64), 16) * 2;
  const body = h.slice(off + 64, off + 64 + len);
  const bytes = Buffer.from(body, "hex");
  return bytes.toString("utf8");
}
for (const r of rows) {
  const [block, ts, tid, owner, data] = r;
  const uri = decodeAbiString(data);
  let extra = "";
  if (uri.startsWith("data:")) {
    const i = uri.indexOf("base64,");
    if (i >= 0) { try { const txt = Buffer.from(uri.slice(i + 7), "base64").toString("utf8"); extra = " => " + txt.slice(0, 200).replace(/\n/g, " "); } catch (e) {} }
  }
  console.log("block " + block + " " + ts + " agentId=0x" + tid.slice(-8) + " owner=0x" + owner.slice(-40));
  console.log("  uri(len " + uri.length + "): " + uri.slice(0, 120));
  if (extra) console.log("  " + extra);
}
