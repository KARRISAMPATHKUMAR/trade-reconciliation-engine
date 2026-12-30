SET LINESIZE 120
SET PAGESIZE 50

PROMPT Settlement breaks by status
SELECT status, COUNT(*) AS break_count
FROM reconciliation_log
WHERE status <> 'MATCHED'
GROUP BY status
ORDER BY status;

PROMPT Detailed reconciliation
SELECT COALESCE(i.trade_id, c.trade_id) AS trade_id,
       i.symbol AS internal_symbol,
       c.symbol AS clearinghouse_symbol,
       i.side AS internal_side,
       c.side AS clearinghouse_side,
       i.quantity AS internal_quantity,
       c.quantity AS clearinghouse_quantity,
       i.price AS internal_price,
       c.price AS clearinghouse_price,
       CASE
           WHEN i.trade_id IS NULL THEN 'MISSING_IN_INTERNAL'
           WHEN c.trade_id IS NULL THEN 'MISSING_IN_CLEARINGHOUSE'
           WHEN i.price <> c.price THEN 'PRICE_MISMATCH'
           WHEN i.quantity <> c.quantity THEN 'QTY_MISMATCH'
           WHEN i.symbol <> c.symbol THEN 'SYMBOL_MISMATCH'
           WHEN i.side <> c.side THEN 'SIDE_MISMATCH'
           ELSE 'MATCHED'
       END AS status
FROM internal_trades i
FULL OUTER JOIN clearinghouse_trades c
    ON i.trade_id = c.trade_id
ORDER BY COALESCE(i.trade_id, c.trade_id);