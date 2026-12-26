SELECT COUNT(*) AS mint_cnt,
       COUNT(DISTINCT topic3) AS uniq_minted_token,
       MIN(block_number) AS min_block,
       MAX(block_number) AS max_block
FROM ethereum.transaction_logs
WHERE address = '0x8004a169fb4a3325136eb29fa0ceb6d2e539a432'
  AND topic0 = '0xddf252ad1be2c89b69c2b068fc378daa952ba7f163c4a11628f55a4df523b3ef'
  AND topic1 = '0x0000000000000000000000000000000000000000000000000000000000000000'
