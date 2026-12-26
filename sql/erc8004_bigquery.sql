-- ============================================================
-- TRUST 信任层 · BigQuery 直查 ER-8004 Identity Registry（Ethereum 主网）
-- 数据源：bigquery-public-data.crypto_ethereum.logs（公开链上日志）
-- 原理：ER-8004 注册 = ERC-721 mint，触发 Transfer(from=0x0) 事件
-- Identity Registry 合约（Ethereum/Base/BNB 等）: 0x8004A169FB4a3325136EB29fA0ceB6D2e539a432
-- 用法：粘贴到 BigQuery 查询框 → 先 Dry run 看成本 → 可接受再 Run
-- ============================================================

-- 【查询 1】注册总数（先跑这个看量级 + 成本）
SELECT COUNT(*) AS registration_count
FROM `bigquery-public-data.crypto_ethereum.logs`
WHERE address = '0x8004a169fb4a3325136eb29f0aceb6d2e539a432'
  AND topics[SAFE_OFFSET(0)] = '0xddf252ad1be2c89b69c2b068fc378daa952ba7f163c4a11628f55a4df533b331'  -- ERC-721 Transfer
  AND topics[SAFE_OFFSET(1)] = '0x0000000000000000000000000000000000000000'                        -- from=0x0 = mint(注册)

-- 【查询 2】取注册 agent 列表（token_id + 首个 block）——确认成本后再跑
-- SELECT topics[SAFE_OFFSET(2)] AS token_id, MIN(blockNumber) AS first_block
-- FROM `bigquery-public-data.crypto_ethereum.logs`
-- WHERE address = '0x8004a169fb4a3325136eb29f0aceb6d2e539a432'
--   AND topics[SAFE_OFFSET(0)] = '0xddf252ad1be2c89b69c2b068fc378daa952ba7f163c4a11628f55a4df533b331'
--   AND topics[SAFE_OFFSET(1)] = '0x0000000000000000000000000000000000000000'
-- GROUP BY topics[SAFE_OFFSET(2)]
-- ORDER BY first_block ASC
-- LIMIT 100000
