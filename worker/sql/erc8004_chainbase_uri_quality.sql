SELECT COUNT(*) AS cnt,
       SUM(CASE WHEN data IS NULL OR data = '0x' OR LENGTH(data) <= 130 THEN 1 ELSE 0 END) AS empty_uri,
       SUM(CASE WHEN LENGTH(data) > 130 THEN 1 ELSE 0 END) AS non_empty_uri,
       COUNT(DISTINCT CASE WHEN LENGTH(data) > 130 THEN data END) AS uniq_non_empty_uri
FROM ethereum.transaction_logs
WHERE address = '0x8004a169fb4a3325136eb29fa0ceb6d2e539a432'
  AND topic0 = '0xca52e62c367d81bb2e328eb795f7c7ba24afb478408a26c0e201d155c449bc4a'
