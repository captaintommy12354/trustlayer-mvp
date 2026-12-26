// Chainbase console API client (direct fetch, no browser needed)
// 用法: node cb_api.js login <email> <password>
//       node cb_api.js call <method> <path> [jsonBodyFile]
const fs = require("fs");
const path = require("path");
const crypto = require("crypto");
const COOKIE_FILE = path.join(__dirname, ".cb_cookies.json");
const BASE = "https://console.chainbase.com/api";

async function login(email, password) {
  const res = await fetch(BASE + "/v1/account/login", {
    method: "POST",
    headers: { "Content-Type": "application/json", "Origin": "https://console.chainbase.com", "Referer": "https://console.chainbase.com/login" },
    body: JSON.stringify({ username: email, password: crypto.createHash("md5").update(password).digest("hex") }),
  });
  const text = await res.text();
  console.log("login status:", res.status);
  console.log("login body:", text.slice(0, 500));
  const setCookies = res.headers.getSetCookie ? res.headers.getSetCookie() : [];
  console.log("set-cookie count:", setCookies.length);
  const jar = {};
  for (const c of setCookies) {
    const nv = c.split(";")[0];
    const eq = nv.indexOf("=");
    const name = nv.slice(0, eq).trim();
    const value = nv.slice(eq + 1).trim();
    jar[name] = value;
    console.log("  cookie:", name, "len", value.length);
  }
  fs.writeFileSync(COOKIE_FILE, JSON.stringify(jar, null, 1));
  return { status: res.status, body: text, jar };
}

function cookieHeader() {
  const jar = JSON.parse(fs.readFileSync(COOKIE_FILE, "utf8"));
  return Object.entries(jar).map(([k, v]) => k + "=" + v).join("; ");
}

async function call(method, p, body) {
  const res = await fetch(BASE + p, {
    method,
    headers: { "Content-Type": "application/json", "Cookie": cookieHeader(), "Origin": "https://console.chainbase.com", "Referer": "https://console.chainbase.com/" },
    body: body ? JSON.stringify(body) : undefined,
  });
  const text = await res.text();
  console.log("status:", res.status, "len:", text.length);
  console.log(text.slice(0, 3000));
  return text;
}

(async () => {
  const cmd = process.argv[2];
  if (cmd === "login") {
    await login(process.argv[3], process.argv[4]);
  } else if (cmd === "call") {
    const method = process.argv[3].toUpperCase();
    const p = process.argv[4];
    let body = null;
    if (process.argv[5]) body = JSON.parse(fs.readFileSync(process.argv[5], "utf8"));
    await call(method, p, body);
  } else if (cmd === "exportkey") {
    const res = await fetch(BASE + "/v2/projects", { headers: { "Cookie": cookieHeader() } });
    const j = await res.json();
    if (j.code !== 200 || !j.result || !j.result[0]) { console.log("no project:", JSON.stringify(j).slice(0, 300)); process.exit(1); }
    const p = j.result.find((x) => x.name === "trust-erc8004") || j.result[0];
    const lines = [
      "# Chainbase local secret (DO NOT COMMIT)",
      "CHAINBASE_API_KEY=" + p.secret_key,
      "CHAINBASE_PROJECT_ID=" + p.id,
      "CHAINBASE_PROJECT_UUID=" + p.uuid,
      "CHAINBASE_PROJECT_NAME=" + p.name,
    ];
    fs.writeFileSync(path.join(__dirname, ".chainbase.env"), lines.join("\n") + "\n");
    console.log("saved .chainbase.env for project", p.name, "id", p.id, "keylen", p.secret_key.length);
  } else {
    console.log("usage: node cb_api.js login <email> <password> | call <method> <path> [body.json]");
  }
})().catch((e) => { console.error("ERR", e.message, e.cause ? ("CAUSE: " + (e.cause.code || e.cause.message || e.cause)) : ""); process.exit(1); });
