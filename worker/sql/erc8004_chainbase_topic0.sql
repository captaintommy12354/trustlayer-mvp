SELECT topic0, COUNT(*) AS cnt, MIN(block_number) AS min_block, MAX(block_number) AS max_block
FROM ethereum.transaction_logs
WHERE address = '0x8004a169fb4a3325136eb29fa0ceb6d2e539a432'
GROUP BY topic0
ORDER BY cnt DESC
