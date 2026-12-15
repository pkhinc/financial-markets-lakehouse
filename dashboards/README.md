# Financial Markets Overview

[Databricks AI/BI dashboard definition](Financial_Markets_Overview.lvdash.json) · [ETF query](sql/etf_prices.sql) · [FX query](sql/nbp_fx_rates.sql)

The overview shows the latest closing price and daily change for a single ETF alongside USD/PLN and EUR/PLN. Two line charts show the history of the selected instrument and currencies.

## Reading the indicators

| Indicator | Calculation | Interpretation |
| --- | --- | --- |
| Latest ETF Price | `MAX_BY(close_price, market_date)` | Closing price on the latest selected trading date, in the instrument's trading currency |
| Daily Change | `LAG(close)` by symbol, then `TRY_DIVIDE(close_price - previous_close, previous_close)` | Change since the previous available session, formatted as a percentage |
| USD/PLN and EUR/PLN | `MAX_BY(mid_rate_pln, market_date)` filtered by currency code | PLN per 1 USD or 1 EUR on the latest selected publication date |
| Last Update | A separate `MAX(market_date)` for each dataset | Last observation in each filtered series. The two calendars can differ. |

The date filter applies to both datasets and defaults to a rolling 30-day window. The ETF selector defaults to `EMIM.AS` and requires one symbol. The currency selector allows multiple pairs. Selecting only one pair can leave the other rate card empty. A missing previous close yields a null daily change.

## Open in Databricks

1. Prepare the [workspace and jobs](../docs/databricks.md) and run the [Silver checks](../sql/silver_checks.sql). The queries read `financial_markets.silver.eodhd_etfs_clean` and `financial_markets.silver.nbp_fx_rates`.
2. Download the raw [dashboard file](Financial_Markets_Overview.lvdash.json) and import it as a new AI/BI dashboard in a workspace with access to those tables. Choose a SQL warehouse that can read both.
3. Pick a date range containing data from both tables. Check the last trading date and publication date separately. Change the ETF and currency filters to confirm the displayed series.

The JSON contains the layout, measures, filters and SQL. The two SQL files mirror the embedded queries for review. The repository copy uses local query aliases and displays both NBP rates in PLN. It contains no market data or workspace credentials.

Run `python -m unittest discover -s tests -p test_dashboard.py -v` from the repository root to verify references, filter scope, units and SQL consistency.
