SELECT COUNT(*) AS registered_cnt,
       COUNT(DISTINCT topic1) AS uniq_agent,
       COUNT(DISTINCT topic2) AS uniq_owner,
       MIN(block_number) AS min_block,
       MAX(block_number) AS max_block,
       MIN(block_timestamp) AS min_ts,
       MAX(block_timestamp) AS max_ts
FROM ethereum.transaction_logs
WHERE address = '0x8004a169fb4a3325136eb29fa0ceb6d2e539a432'
  AND topic0 = '0xca52e62c367d81bb2e328eb795f7c7ba24afb478408a26c0e201d155c449bc4a'
