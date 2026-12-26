SELECT block_number, block_timestamp, topic1, topic2, data
FROM ethereum.transaction_logs
WHERE address = '0x8004a169fb4a3325136eb29fa0ceb6d2e539a432'
  AND topic0 = '0xca52e62c367d81bb2e328eb795f7c7ba24afb478408a26c0e201d155c449bc4a'
  AND block_number >= 26715000
  AND LENGTH(data) > 130
LIMIT 8
