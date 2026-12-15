SELECT
    rate_date AS market_date,
    currency_code,
    CONCAT(currency_code, '/PLN') AS currency_pair,
    mid_rate_pln,
    table_no
FROM financial_markets.silver.nbp_fx_rates
WHERE currency_code IN ('USD', 'EUR')
ORDER BY market_date DESC, currency_code;
