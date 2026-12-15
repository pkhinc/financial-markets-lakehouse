-- Read-only checks for the Delta table created by 02_load_bronze.
-- Compare this result with scripts/audit_eodhd.py for the same set of files.
SELECT
    symbol,
    COUNT(DISTINCT source_file) AS files,
    COUNT(*) AS observations,
    COUNT(DISTINCT TRY_CAST(date AS DATE)) AS trading_dates,
    MIN(TRY_CAST(date AS DATE)) AS first_trading_day,
    MAX(TRY_CAST(date AS DATE)) AS last_trading_day
FROM financial_markets.bronze.eodhd_etfs_raw
GROUP BY symbol
ORDER BY symbol;

-- Expect no rows. A repeated date across separate snapshots is valid in Bronze.
SELECT symbol, date, source_file, COUNT(*) AS rows_in_file
FROM financial_markets.bronze.eodhd_etfs_raw
GROUP BY symbol, date, source_file
HAVING COUNT(*) > 1
ORDER BY symbol, date, source_file;

-- Expect no rows. Catch failed filename parsing and invalid key or lineage fields.
SELECT source_file, COUNT(*) AS invalid_rows
FROM financial_markets.bronze.eodhd_etfs_raw
WHERE NULLIF(TRIM(symbol), '') IS NULL
   OR TRY_CAST(date AS DATE) IS NULL
   OR NULLIF(TRIM(source_file), '') IS NULL
   OR ingestion_timestamp IS NULL
GROUP BY source_file;
