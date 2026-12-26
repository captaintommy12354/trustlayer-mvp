// 检查重复 agentId 的详情（本地 chunk 数据）
const fs = require("fs");
const path = require("path");
const SQLDIR = path.join(__dirname, "sql");
let rows = [];
for (let i = 1; i <= 4; i++) rows.push(...JSON.parse(fs.readFileSync(path.join(SQLDIR, `erc8004_chainbase_chunk${i}_result.json`), "utf8")).data.data);
const byId = new Map();
for (const r of rows) { const id = r[0]; if (!byId.has(id)) byId.set(id, []); byId.get(id).push(r); }
const dups = [...byId.entries()].filter(([, v]) => v.length > 1);
dups.sort((a, b) => b[1].length - a[1].length);
console.log("dup ids count:", dups.length, "extra events:", dups.reduce((s, [, v]) => s + v.length - 1, 0));
console.log("top 10:");
for (const [id, v] of dups.slice(0, 10)) {
  console.log("agent", id, "count", v.length, "blocks", v.map((x) => x[2]).join(","), "owners", [...new Set(v.map((x) => x[1]))].length, "txsame", new Set(v.map((x) => x[4])).size);
}
console.log("sample dup detail:", JSON.stringify(dups[0][1].slice(0, 2)).slice(0, 600));
// block range check
console.log("blocks overall:", Math.min(...rows.map((r) => r[2])), Math.max(...rows.map((r) => r[2])));
console.log("ts overall:", [...rows].sort((a, b) => a[2] - b[2])[0][3], [...rows].sort((a, b) => a[2] - b[2]).slice(-1)[0][3]);
