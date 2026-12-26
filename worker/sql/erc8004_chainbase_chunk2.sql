SELECT CONV(SUBSTR(topic1, 3), 16, 10) AS agent_id_dec,
       CONCAT('0x', SUBSTR(topic2, 27)) AS owner,
       block_number, block_timestamp, transaction_hash, log_index,
       data
FROM ethereum.transaction_logs
WHERE address = '0x8004a169fb4a3325136eb29fa0ceb6d2e539a432'
  AND topic0 = '0xca52e62c367d81bb2e328eb795f7c7ba24afb478408a26c0e201d155c449bc4a'
  AND block_number BETWEEN 24500001 AND 25500000
