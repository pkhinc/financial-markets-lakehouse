# Financial Markets Lakehouse

Two weekday pipelines collect end-of-day prices for **five ETFs** and **USD/PLN and EUR/PLN** reference rates. The project keeps the original API responses in Azure, loads them into Databricks and prepares daily observations for a market dashboard.

[Airflow DAGs](dags/) · [Run history](docs/airflow/README.md) · [Terraform](infra/terraform/) · [Databricks notebooks](notebooks/) · [Setup](docs/setup.md)

## Data flow

Apache Airflow runs locally under WSL. Python tasks call the APIs and copy files from Azure Data Lake Storage Gen2 into managed Unity Catalog volumes in **Databricks Free Edition**. Airflow then starts Databricks jobs and waits for each one to finish.

```mermaid
flowchart TD
    E["EODHD API · five ETFs"] --> A["ETF DAG · 21:30"]
    N["NBP API · Table A"] --> B["FX DAG · 13:00"]
    A --> R["Azure Data Lake Storage Gen2"]
    B --> R
    R -->|ETF snapshots| V["eodhd_landing"]
    R -->|Daily FX tables| W["nbp_landing"]
    V --> D["Bronze · COPY INTO"]
    D --> S["Silver · ETF prices"]
    W --> F["Silver · FX rates"]
    S --> O["Financial Markets Overview"]
    F --> O
```

| Workflow | Input and storage | Replay behaviour |
| --- | --- | --- |
| [EODHD](dags/eodhd_daily_pipeline.py) | One timestamped JSON file per symbol and extraction. Each request starts seven calendar days before its end date. | Bronze tracks loaded files. The same trading day can appear in several files, so Silver needs one row per symbol and trading date. |
| [NBP](dags/nbp_fx_daily.py) | One Table A response per publication day. Rates are quoted in PLN per unit of foreign currency. | The fetch checks for one positive rate per required currency. It compares existing content before accepting a repeat and skips days without a publication. |

The [Terraform configuration](infra/terraform/) provisions the Azure resource group, storage account, private container, firewall rules and data access role. Databricks and the Airflow host are configured separately.

## Airflow in practice

![Two Airflow DAGs with 35 successful runs and two marked running at export](docs/airflow/run-history.svg)

The export includes **six successful EODHD backfills** for missing weekdays in November. The two runs for 14 December were still marked `running` at export. [Inspect the underlying run records and task dependencies](docs/airflow/README.md).

## Why file tracking alone is insufficient

The ETF API returns overlapping windows. For example, 45 snapshots of `CNDX.AS` yielded 258 observations covering only 37 trading dates. A second file can contain a correction for a date already seen. Discarding the entire file would lose the correction.

[The Bronze notebook](notebooks/02_load_bronze.ipynb) uses `COPY INTO` with `force = false` and records `source_file` and `ingestion_timestamp` for traceability. The [Bronze checks](sql/bronze_checks.sql) distinguish a duplicate **within one file** from the expected overlap **between snapshots**.

| Local input audit | JSON files | Observations | Distinct trading dates per symbol |
| --- | ---: | ---: | ---: |
| CNDX.AS | 45 | 258 | 37 |
| EMIM.AS | 45 | 258 | 37 |
| ETFBM40TR.WAR | 45 | 249 | 36 |
| ETFBW20TR.WAR | 45 | 249 | 36 |
| SXR8.XETRA | 45 | 258 | 37 |
| **Total** | **225** | **1,272** | **183 symbol–date pairs** |

[The audit script](scripts/audit_eodhd.py) counted timestamped local snapshots covering 22 October through 11 December 2026. Five earlier files without timestamps were excluded. The counts measure source observations before transformation. Market data stays outside Git.

## Setup

Start with the [environment guide](docs/setup.md) for Azure, Unity Catalog, Databricks Jobs and Airflow. To run the offline tests on Linux or WSL with Python 3.12, use the following commands from the repository root.

```bash
python3.12 -m venv .venv
source .venv/bin/activate
python -m pip install -r requirements.txt -r requirements-airflow.txt
python -m unittest discover -s tests -v
python tests/check_dags.py -v
```

The tests use mocked API and storage calls and render dates from the real DAGs. No cloud credentials are needed.

## Project scope

This repository includes the [exploratory notebook](notebooks/01_bronze_eodhd_ingestion.ipynb), the incremental Bronze load and the Airflow tasks that trigger both Silver jobs. The Silver notebook sources and the AI/BI dashboard definition still reside in the Databricks workspace. Reproducing the complete flow currently requires those workspace assets.

The [Yahoo Finance history tool](financial_etf_history/) is a separate experiment. The [original architecture sketch](financial%20architecture.drawio) also outlines possible extensions such as dbt, forecasting and document search. They are outside the current scheduled workflows.
