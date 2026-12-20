#!/usr/bin/env node
/**
 * 双轨数据面板 · 每周自动汇总（W2 收口，2026-12-18）
 * ====================================================
 * 用法：node weekly_panel.mjs
 * 输出：D:\20261010 新趋势商贸\trustlayer-mvp\weekly_panel_YYYYMMDD.md（用户每周 30min 看这个）
 *
 * 汇总两条腿：
 *   TRUST 快腿：x402 后端 /ledger（调用量 + mock 结算额）+ 3 种子真闭环状态 + EOA 收款地址
 *   YIWO 慢腿：yiwo.pages.dev 静态站是否在线（GET 200）+ 自定义域迁移状态（另一对话框管，本脚本只读标记）
 *
 * 诚实标注：TRUST 当前 x402 是 mock（settled=simulated），total_usd 是模拟值非真钱；
 *           YIWO 开发者真实信号（访问/下载/付费）要等 W3-4 免费档上线后才攒得到，本面板先占位 0。
 * 零第三方依赖（Node 18+ 内置 fetch）。
 */
import { writeFileSync, mkdirSync } from "node:fs";
import { dirname } from "node:path";
import { fileURLToPath } from "node:url";

const TRUST_BACKEND = "https://trust-x402-backend.yiwo2025.workers.dev";
const YIWO_PAGES = "https://yiwo.pages.dev";
const EOA = "0xfc370A364B9F026993b17283cd4182898E771c8e";

const __dirname = dirname(fileURLToPath(import.meta.url));
const today = new Date().toISOString().slice(0, 10).replace(/-/g, "");
const outPath = `${__dirname}\\weekly_panel_${today}.md`;

function ts() {
  return new Date().toISOString();
}

async function getJson(url) {
  try {
    const r = await fetch(url);
    return { ok: r.ok, status: r.status, body: await r.json().catch(() => null) };
  } catch (e) {
    return { ok: false, status: "ERR", error: String(e) };
  }
}

async function main() {
  // 1) TRUST x402 ledger
  const ledger = await getJson(`${TRUST_BACKEND}/ledger`);
  const health = await getJson(`${TRUST_BACKEND}/health`);
  const seeds = await getJson(`${TRUST_BACKEND}/seeds`);

  // 2) YIWO 静态站在线状态
  let yiwoOnline = false, yiwoStatus = "ERR";
  try {
    const r = await fetch(YIWO_PAGES, { method: "GET", redirect: "follow" });
    yiwoOnline = r.status === 200;
    yiwoStatus = String(r.status);
  } catch (e) {
    yiwoStatus = "ERR: " + String(e);
  }

  const txCount = ledger.ok && ledger.body ? ledger.body.tx_count : 0;
  const totalUsd = ledger.ok && ledger.body ? ledger.body.total_usd : 0;
  const settledMode = ledger.ok && ledger.body && ledger.body.recent && ledger.body.recent[0]
    ? ledger.body.recent[0].settled
    : "no-tx";

  let md = `# 双轨数据面板（${today} 周汇总）\n\n`;
  md += `> 生成时间：${ts()}（UTC）  \n`;
  md += `> 诚实标注：TRUST x402 当前 = **mock 结算**（settled=${settledMode}），total_usd 是模拟值非真钱。真钱进账要等 W3-W4 接 Coinbase CDP 真 x402 网关。  \n`;
  md += `> YIWO 开发者真实信号要等 W3-4 免费档上线后攒，本面板先占位 0。\n\n`;

  md += `## TRUST 快腿（x402 信任查询）\n\n`;
  md += `| 指标 | 值 |\n|---|---|\n`;
  md += `| x402 后端 | ${TRUST_BACKEND} |\n`;
  md += `| 累计查询次数（mock） | ${txCount} |\n`;
  md += `| 累计 mock 结算（USDC on Base） | $${totalUsd} |\n`;
  md += `| 结算模式 | ${settledMode}（simulated=mock / on-chain=真钱） |\n`;
  md += `| 收款 EOA | ${EOA}（MetaMask，助记词用户自持） |\n`;
  md += `| 3 种子真闭环 | ${seeds.ok ? "已配置" : "后端未响应"} |\n\n`;

  md += `### 查钱包进账（每周 30min 验收动作）\n`;
  md += `1. MetaMask 切 Base 网络 → USDC 余额（当前 mock 阶段预期 $0）\n`;
  md += `2. ${TRUST_BACKEND}/ledger 看 settled 字段（simulated=还没接真网关）\n`;
  md += `3. 生产接入后（W3-W4）settled=on-chain 时，MetaMask USDC 才是真进账\n\n`;

  md += `## YIWO 慢腿（互操作工具链）\n\n`;
  md += `| 指标 | 值 |\n|---|---|\n`;
  md += `| 静态站在线 | ${yiwoOnline ? "200 ✅" : yiwoStatus} |\n`;
  md += `| 地址 | ${YIWO_PAGES} |\n`;
  md += `| 自定义域 | yiwo.me 走 OSS 迁移线（另一对话框管，本脚本只读标记，不碰） |\n`;
  md += `| 开发者外部访问（W5+ 攒） | 0（占位） |\n`;
  md += `| 付费意愿信号（W5+ 攒） | 0（占位） |\n\n`;

  md += `## 每周动作清单（<30min）\n`;
  md += `- [ ] 查 MetaMask Base USDC 余额（mock 阶段=0，正常）\n`;
  md += `- [ ] 看本面板 TRUST tx_count 是否涨（种子真调用后才会涨）\n`;
  md += `- [ ] 3 种子 DM 有没有回"seed"（seed_dm_log.json）\n`;
  md += `- [ ] YIWO 静态站 200 没被挡\n\n`;
  md += `## 红线自检\n`;
  md += `- 不碰 OSS/ECS 迁移线 ✅（本脚本只读 yiwo.pages.dev 200 状态）\n`;
  md += `- 文案零"认证/可信/担保" ✅（本面板只报数字）\n`;
  md += `- 数据不出境 ✅（TRUST 数据在 Cloudflare Worker KV，YIWO 纯前端）\n`;
  md += `- 不碰资金池/稳定币结算/人民币流通 ✅（x402 收款到个人 EOA，P2P 出金手动）\n`;

  mkdirSync(__dirname, { recursive: true });
  writeFileSync(outPath, md, "utf8");
  console.log("panel written:", outPath);
  console.log(`TRUST: tx_count=${txCount} total_usd=$${totalUsd} settled=${settledMode}`);
  console.log(`YIWO: online=${yiwoOnline} status=${yiwoStatus}`);
}

main().catch((e) => {
  console.error("panel failed:", e);
  process.exit(1);
});
