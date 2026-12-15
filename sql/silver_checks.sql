-- Run after the two Silver jobs. Compare dates per series because ETF sessions
-- and NBP publication dates can differ. The first result should show 5 ETFs and 2 currencies.
SELECT
    'EODHD' AS dataset,
    symbol AS series,
    MIN(date) AS first_day,
    MAX(date) AS last_day,
    COUNT(*) AS observations,
    COUNT(DISTINCT date) AS distinct_days
FROM financial_markets.silver.eodhd_etfs_clean
GROUP BY symbol
UNION ALL
SELECT
    'NBP' AS dataset,
    currency_code AS series,
    MIN(rate_date) AS first_day,
    MAX(rate_date) AS last_day,
    COUNT(*) AS observations,
    COUNT(DISTINCT rate_date) AS distinct_days
FROM financial_markets.silver.nbp_fx_rates
GROUP BY currency_code
ORDER BY dataset, series;

-- Expect no duplicate keys in either series.
WITH observations AS (
    SELECT 'EODHD' AS dataset, symbol AS series, date AS market_day
    FROM financial_markets.silver.eodhd_etfs_clean
    UNION ALL
    SELECT 'NBP', currency_code, rate_date
    FROM financial_markets.silver.nbp_fx_rates
)
SELECT dataset, series, market_day, COUNT(*) AS occurrences
FROM observations
GROUP BY dataset, series, market_day
HAVING COUNT(*) > 1 OR series IS NULL OR market_day IS NULL
ORDER BY dataset, series, market_day;

-- Expect one USD and one EUR rate per stored publication day.
-- The FX notebook also checks for publication days wholly absent from Silver.
SELECT rate_date
FROM financial_markets.silver.nbp_fx_rates
GROUP BY rate_date
HAVING COUNT(*) <> 2
    OR COUNT_IF(currency_code = 'USD') <> 1
    OR COUNT_IF(currency_code = 'EUR') <> 1
    OR COUNT_IF(mid_rate_pln IS NULL OR mid_rate_pln <= 0 OR table_no IS NULL) > 0
    OR COUNT(DISTINCT table_no) <> 1
ORDER BY rate_date;

-- Every ETF row should retain its provenance.
SELECT symbol, date
FROM financial_markets.silver.eodhd_etfs_clean
WHERE source_file_timestamp IS NULL
   OR NULLIF(TRIM(source_file), '') IS NULL
   OR ingestion_timestamp IS NULL
   OR silver_updated_at IS NULL
ORDER BY symbol, date;
