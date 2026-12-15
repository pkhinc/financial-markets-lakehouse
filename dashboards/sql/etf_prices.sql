WITH etf_history AS (
    SELECT
        CAST(`date` AS DATE) AS market_date,
        symbol,
        `open` AS open_price,
        high AS high_price,
        low AS low_price,
        `close` AS close_price,
        adjusted_close,
        volume,

        LAG(`close`) OVER (
            PARTITION BY symbol
            ORDER BY `date`
        ) AS previous_close

    FROM financial_markets.silver.eodhd_etfs_clean
)

SELECT
    *,
    TRY_DIVIDE(
        close_price - previous_close,
        previous_close
    ) AS daily_change

FROM etf_history
ORDER BY market_date DESC, symbol;
