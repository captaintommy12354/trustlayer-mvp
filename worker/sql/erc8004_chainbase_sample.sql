SELECT block_number, block_timestamp, transaction_hash, log_index,
       topic0, topic1, topic2, topic3, data
FROM ethereum.transaction_logs
WHERE address = '0x8004a169fb4a3325136eb29fa0ceb6d2e539a432'
  AND topic0 = '0xca52e62c367d81bb2e328eb795f7c7ba24afb478408a26c0e201d155c449bc4a'
ORDER BY block_number ASC
LIMIT 3
