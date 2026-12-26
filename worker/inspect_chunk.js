// node inspect_chunk.js <result.json>
const fs = require("fs");
const f = process.argv[2];
const raw = fs.readFileSync(f, "utf8");
const j = JSON.parse(raw);
if (!j.data || !Array.isArray(j.data.data)) { console.log("no data rows", Object.keys(j)); process.exit(0); }
const rows = j.data.data;
console.log("file bytes:", raw.length, "rows:", rows.length, "total_row_count:", j.data.total_row_count, "status:", j.data.status, "time_ms:", j.data.execution_time_millis);
if (rows.length) {
  console.log("columns:", j.data.columns.map((c) => c.name).join(","));
  console.log("first:", JSON.stringify(rows[0]).slice(0, 300));
  console.log("last:", JSON.stringify(rows[rows.length - 1]).slice(0, 300));
  const blocks = rows.map((r) => r[2]);
  console.log("block min/max:", Math.min(...blocks), Math.max(...blocks));
  const ids = rows.map((r) => r[0]);
  console.log("uniq agent ids:", new Set(ids).size);
  let nonEmpty = 0, dataLen = 0;
  for (const r of rows) { const d = r[6] || ""; dataLen += d.length; if (d.length > 130) nonEmpty++; }
  console.log("non-empty URI:", nonEmpty, "data hex chars sum:", dataLen);
}
