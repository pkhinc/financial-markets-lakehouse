# Databricks jobs and Silver tables

## Job map

Each Airflow task starts an existing Databricks job. Create the [schemas and landing volumes](../sql/setup_volumes.sql) before enabling the DAGs. Import the notebooks into your workspace, then assign one notebook task to each job. Use compute that supports Unity Catalog and Delta Lake.

| Airflow task | Databricks job | Task key in Databricks | Notebook to attach |
| --- | --- | --- | --- |
| [`load_bronze`](../dags/eodhd_daily_pipeline.py) | `financial_markets_load_bronze` | `load_bronze` | [02_load_bronze](../notebooks/02_load_bronze.ipynb) |
| [`transform_silver`](../dags/eodhd_daily_pipeline.py) | `financial_markets_transform_silver` | `transform_silver` | [03_transform_silver](../notebooks/03_transform_silver.ipynb) |
| [`load_nbp_fx_to_silver`](../dags/nbp_fx_daily.py) | `financial_markets_nbp_fx_to_silver` | `load_nbp_fx_to_silver` | [nbp_fx_to_silver](../notebooks/nbp_fx_to_silver.ipynb) |

The job names and task keys come from the three Databricks run views. The notebook column maps the exported code to each task by function. The run views do not show the configured workspace paths. Use this table to configure jobs manually.

The [first notebook](../notebooks/01_bronze_eodhd_ingestion.ipynb) is an exploratory version that includes a table creation and a write. It previews an available JSON file so a particular historical filename is not required. Run the scheduled Bronze load through notebook 02 only.

## ETF prices

1. `COPY INTO` appends new files to `financial_markets.bronze.eodhd_etfs_raw`. The source filename supplies the instrument symbol. The table keeps the trading date, ingestion timestamp and filename for each observation.
2. The [Silver merge](../notebooks/03_transform_silver.ipynb) parses the trading date and UTC snapshot timestamp. It keeps five supported symbols, positive prices, nonnegative volume and rows whose high and low contain the opening and closing prices.
3. `ROW_NUMBER()` partitions by symbol and trading date. The newest valid snapshot wins, even when an older file arrives later. The source filename and ingestion timestamp break ties.
4. Delta `MERGE` inserts missing keys into `financial_markets.silver.eodhd_etfs_clean`. It updates a match only when the incoming snapshot timestamp is newer or its filename sorts later at the same timestamp. Processing an unchanged source again leaves `silver_updated_at` unchanged.

The merge scans Bronze to select the winning versions. This makes backfills easy to reconcile at the current scale. The input scan still grows with the history.

## NBP exchange rates

[The FX notebook](../notebooks/nbp_fx_to_silver.ipynb) reads the original Table A JSON files from `nbp_landing`, expands the nested rates array with `LATERAL explode` and selects USD and EUR. A temporary view stages the rates. The durable table is `financial_markets.silver.nbp_fx_rates`.

The merge collapses identical rows and fails on conflicting values for the same date and currency. It also checks required fields. The Python fetch validates positive exchange rates before storage. Delta updates a matching row only if its rate or publication number changes. The final query compares publication dates in the landing files against the target to catch missing or duplicate rates.

## Recorded checks

The following figures are saved results from the exported notebooks. Their dates refer to the observations in each result. They describe earlier runs and can differ from a fresh query or the larger [local input audit](../README.md#why-file-tracking-alone-is-insufficient).

| Check | Coverage | Recorded result |
| --- | --- | --- |
| ETF Bronze summary | Latest ingestion in the saved result on 11 Nov 2026 | 325 rows from 60 files across five symbols |
| ETF Silver validation | 22 Oct – 11 Nov 2026 | 73 rows, 73 unique symbol and date pairs, zero missing source timestamps |
| NBP Silver validation | 7–10 Dec 2026 | 8 rows, 8 unique currency and date pairs across four publication dates |
| NBP completeness against landing files | Saved notebook check | No publication with missing or extra USD or EUR rows |

Both saved `MERGE` results reported zero rows changed. Use the [Bronze checks](../sql/bronze_checks.sql) and [Silver checks](../sql/silver_checks.sql) to measure the current tables separately.

### Databricks run history

The most recent visible run in each Jobs view on 15 December 2026 showed success.

| Databricks task | Duration | Launch label |
| --- | ---: | --- |
| `load_bronze` | 47 s | Manually |
| `transform_silver` | 22 s | Manually |
| `load_nbp_fx_to_silver` | 43 s | Manually |

The Jobs views do not identify a corresponding Airflow run. The [Airflow export](airflow/README.md) records the scheduler's own status and trigger type independently.

## Dashboard inputs

The daily price series uses `symbol` and `date`. The rate series uses `currency_code` and `rate_date`, with `mid_rate_pln` quoted in PLN per unit of foreign currency. Check the latest date for each source independently because their calendars differ.

The [dashboard definition and SQL](../dashboards/README.md) use the two Silver tables directly. The common `market_date` field lets a shared date filter apply to both datasets.
