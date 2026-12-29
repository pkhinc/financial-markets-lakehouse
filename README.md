# Financial Markets Lakehouse

An end-to-end data engineering project for **five ETFs**, **USD/PLN and EUR/PLN reference rates**, and **next-session ETF opening-price forecasts**. Historical Yahoo Finance observations and current EODHD snapshots feed a Bronze/Silver/Gold lakehouse in Databricks Free Edition. Apache Airflow 3.1.1 runs locally under WSL and orchestrates ingestion, inference and dashboard refreshes.

[Next Open dashboard](dashboards/Financial_Markets_Next_Open.lvdash.json) · [Notebooks](notebooks/) · [Airflow DAGs](dags/) · [Setup](docs/setup.md) · [Databricks jobs](docs/databricks.md) · [Terraform](infra/terraform/)

## Quick Start

**Try five ETF forecasts with simulated prices.** All you need is a web browser. No installation, account or API key is required.

1. [Download the project ZIP](https://github.com/pkhinc/financial-markets-lakehouse/archive/refs/heads/main.zip) or choose **Code → Download ZIP** on GitHub.
2. Find the ZIP in **Downloads**. On Windows, right-click it and choose **Extract All**. On macOS, double-click it. On Linux, right-click it and choose **Extract Here**.
3. Open the extracted `financial-markets-lakehouse-main` folder. Go into `demo` and double-click `index.html`.
4. Look for **Next open forecasts**. The first ETF, **CNDX.AS**, should show **1,109.01 EUR** for **24 Dec 2026**.

If you see code, right-click the extracted HTML file and choose **Open with**. Select your web browser and make sure JavaScript is enabled.

<details>
<summary>Prefer Git? Clone the project instead of downloading the ZIP.</summary>

~~~bash
git clone https://github.com/pkhinc/financial-markets-lakehouse.git
cd financial-markets-lakehouse
~~~

Open the cloned folder in your file manager. Double-click `demo/index.html`.

</details>

## Local Demo

> **Who built this demo?** I asked ChatGPT to create an offline demo of my ETF pipeline. ChatGPT (OpenAI) designed the interface, wrote all the demo code and tests, generated the sample data and trained the demo model.

The demo works offline. A separate model trained on simulated data uses prices up to **23 Dec 2026**. You get the same results every time.

| View | What to try |
| --- | --- |
| **Forecasts** | Select **SXR8.XETRA** under **All forecasts**. The next opening estimate changes to **677.45 EUR** for **28 Dec**. Each exchange has its own trading calendar. |
| **Backtest** | Compare 150 estimates with the opening prices in the sample. The baseline uses the previous closing price. A lower error is better. |
| **Pipeline** | Select **Bronze → Excluded 7** to see why seven rows were removed. **Silver** keeps 255 of 262 rows. **Gold** shows one forecast per ETF. |

Click **Export CSV** to save the current table. On a small screen, tap the download icon.

<details>
<summary>Optional – run the demo with Python</summary>

Use Python 3.10 or later. Open a terminal in the folder that contains this README.

- Windows – run `py -3 demo/run_demo.py`.
- macOS, Linux or WSL – run `python3 demo/run_demo.py`.

You will see the same five estimates in the terminal. The script saves four CSV files in `demo/output/`. See the [demo guide](demo/README.md) for details.

</details>

## Project Results & Demo

![Local demo showing five simulated ETF opening prices and a chart for CNDX.AS](demo/preview.png)

**Earlier results from Databricks**

Bronze held 325 ETF rows from 60 files. Silver contained 73 unique ETF and date pairs from 22 Oct to 11 Nov 2026. See the [saved Databricks checks](docs/databricks.md#recorded-checks) and [Airflow run history](docs/airflow/README.md).

The local demo covers ETF forecasts only. It does not fetch live prices, run Airflow or connect to Azure or Databricks. To set up the full project, including exchange rates and the Databricks dashboard, follow [Setup and offline checks](#setup-and-offline-checks).

## Architecture

Azure Data Lake Storage Gen2 holds source files. Python sync scripts copy them into managed Unity Catalog volumes. Databricks SQL and Python notebooks validate observations, resolve overlapping versions, prepare features and persist predictions in Delta tables.

~~~mermaid
flowchart TD
    E["EODHD API · daily ETF snapshots"] --> A["Airflow ETF DAG · weekdays 21:30"]
    N["NBP API · Table A"] --> B["Airflow FX DAG · weekdays 13:00"]
    Y["Yahoo Finance · historical import"] --> R["Azure Data Lake Storage Gen2"]
    A --> R
    B --> R
    R --> V["Unity Catalog landing volumes"]
    V --> BE["Bronze · EODHD snapshots"]
    V --> BY["Bronze · Yahoo history"]
    V --> FX["Silver · NBP rates"]
    BE --> SE["Silver · EODHD ETF prices"]
    BY --> SY["Silver · Yahoo ETF prices"]
    SE --> S["Silver · unified etfs_daily"]
    SY --> S
    S --> F["Gold features · notebooks 07–10"]
    F --> T["Model training and evaluation · notebook 11"]
    T --> M["Model ZIP in Volume · optional MLflow tracking"]
    S --> I["Next-session inference · notebook 14"]
    M --> I
    I --> G["Gold · etf_open_forecasts_v1"]
    SE --> D["Financial Markets Next Open"]
    FX --> D
    G --> D
~~~

Historical imports and model training are separate preparation steps. The daily ETF DAG updates EODHD data and runs notebook 14; it does not rerun notebooks 07–13 or retrain models. The dashboard's historical ETF chart still reads EODHD Silver, while forecasting reads the unified Yahoo/EODHD view.

The [Terraform configuration](infra/terraform/) provisions Azure storage and access controls. The Airflow host, Databricks compute, jobs, model artifacts and dashboard must be configured separately.

## Data layers and historical integration

| Layer | Main objects | Responsibility |
| --- | --- | --- |
| Bronze | `financial_markets.bronze.eodhd_etfs_raw` and Yahoo history | Preserve source observations and provenance; track files loaded by `COPY INTO`. |
| Silver | `eodhd_etfs_clean`, `yahoo_etfs_clean`, `etfs_daily`, `nbp_fx_rates` in `financial_markets.silver` | Validate data, resolve versions and provide daily observations. |
| Gold | Feature views, historical backtests and `financial_markets.gold.etf_open_forecasts_v1` | Support training, evaluation and forecasts saved before the next opening. |

EODHD snapshots overlap. [Notebook 03](notebooks/03_transform_silver.ipynb) ranks valid versions and uses Delta `MERGE` to retain the newest observation per symbol and date. The [NBP notebook](notebooks/nbp_fx_to_silver.ipynb) validates publication dates and currencies and rejects conflicting rates for the same key.

The historical Yahoo path uses [sync_yahoo_to_databricks.py](scripts/sync_yahoo_to_databricks.py), [bronze_yahoo.sql](sql/bronze_yahoo.sql) and [silver_yahoo.sql](sql/silver_yahoo.sql). The sync script performs integrity checks and supports a dry run; uploads require `--upload`. [Notebook 04](notebooks/04_etfs_daily.ipynb) creates the unified `etfs_daily` view: EODHD takes precedence over Yahoo for overlapping symbol/date pairs, without a fixed provider cutover date. [Notebooks 05 and 06](notebooks/audits/) preserve historical data-quality audits.

## Feature engineering and machine learning

> **AI disclosure**
>
> I used prompt engineering to define the forecasting requirements and guide development. ChatGPT and Codex wrote the machine learning code for feature engineering, model training, evaluation, and next-session forecasting.

| Notebook | Purpose |
| --- | --- |
| [07_etfs_open_t1](notebooks/07_etfs_open_t1.ipynb) | Build exchange-session calendars and next-session opening targets. |
| [08_etfs_lag_features](notebooks/08_etfs_lag_features.ipynb) | Compute per-symbol lagged prices, returns and volumes. |
| [09_etfs_rolling_features](notebooks/09_etfs_rolling_features.ipynb) | Compute moving averages and return volatility. |
| [10_etfs_technical_features](notebooks/10_etfs_technical_features.ipynb) | Add RSI, stochastic oscillator and relative-volume features. |
| [11_etfs_train_compare](notebooks/11_etfs_train_compare.ipynb) | Train, compare and archive models using `gold.etfs_technical_features_v1`. |
| [12_etf_predictions_dashboard](notebooks/12_etf_predictions_dashboard.ipynb) | Publish historical test predictions to `gold.etf_open_backtests_v1` and `gold.etf_open_dashboard_v1`. |
| [13_etf_dashboard_update](notebooks/13_etf_dashboard_update.ipynb) | Extend historical backtests using a saved model and temporary feature views. |
| [14_etf_next_open](notebooks/14_etf_next_open.ipynb) | Recompute current features from Silver and save next-session forecasts. |

Notebook 11 compares **Ridge with StandardScaler**, **Random Forest** and **HistGradientBoosting** against **Close_t**, a baseline equal to the latest closing price. The model predicts the overnight change in basis points; the opening-price estimate is `close_t * (1 + prediction / 10000)`.

The split is chronological by target date: training before 2025, validation in 2025 and testing from 2026. Boundary pairs are excluded when their labels would not yet be available. Validation selects the method with the lowest average per-ETF MAE in basis points, giving each ETF equal weight; the baseline can win. The three fitted models are then refitted on training plus validation and evaluated on the held-out test period. Reports include MAE, RMSE, MAPE and a paired block-bootstrap comparison with the baseline.

The `make_X` implementation is identical in notebooks 11, 13 and 14 and produces **27 ordered features**. Target prices are excluded. Session calendars preserve missing observations before targets and rolling features are filtered, so missing sessions do not silently move a target to the next available quote. Current historical prices may still contain later corrections; these experiments are not a versioned reconstruction of all data available at each historical instant.

## Model artifacts and reproducibility

Notebook 11 creates a uniquely named ZIP containing three fitted models, metadata, recorded dependency versions, metrics, historical predictions, examples, a prediction script and a SHA-256 manifest. It attempts to save the ZIP in `/Volumes/financial_markets/gold/etf_ml_models/` and optionally logs parameters, metrics and artifacts to MLflow. It does not register a model in Model Registry. Check that the Volume copy succeeded: persistence failures can leave only a temporary local archive.

The current notebook 14 references **`etf_open_20261215_8dab09d7.zip`** in that Volume. Its checks require HistGradientBoosting to be the validation winner, an experiment through **2026-12-15**, **1219 test pairs**, matching feature metadata and an identical scikit-learn version. A fresh training run creates another filename and does not automatically deploy a new model.

[requirements-ml.txt](requirements-ml.txt) lists the ML dependencies without guessed version constraints. It is an inventory for a separate ML environment, not a reproducibility lock. Use the actual versions in the selected archive's `requirements.txt` and `metadane.json` for inference; the notebooks explicitly reject a scikit-learn mismatch. Spark is supplied by Databricks. MLflow supports optional tracking and artifact discovery.

The archive does **not** export the complete Gold training snapshot or the training notebook, despite the local-training description in notebook 11. Reproducing training requires the repository notebooks and the corresponding input data. Model archives and downloaded datasets are not included in this repository.

## Scheduled inference and Airflow

Both DAGs use `Europe/Warsaw`, `catchup=False` and `max_active_runs=1`. ETF processing starts at **21:30 Monday–Friday**; NBP processing starts at **13:00 Monday–Friday**.

The [ETF DAG](dags/eodhd_daily_pipeline.py) runs:

~~~text
extract_eodhd
  -> upload_to_adls
  -> sync_to_databricks
  -> load_bronze
  -> transform_silver
  -> forecast_gold
  -> refresh_dashboard
~~~

Bronze and Silver tasks use existing Databricks Jobs. Forecasting and dashboard refresh use `DatabricksSubmitRunOperator`, wait for completion and have a 1,800-second timeout. Their idempotency tokens are stable within an Airflow task attempt and differ between attempts. Configure the `databricks_default` connection and these Airflow Variables outside Git:

| Airflow Variable | Value to configure |
| --- | --- |
| `etf_forecast_notebook` | Workspace path of the imported `14_etf_next_open` notebook. |
| `etf_dashboard_id` | Identifier of the imported and published Next Open dashboard. |

Set `FINANCIAL_PROJECT_DIR` to the checkout used by the scheduler and workers. Existing Bronze/Silver job names are described in the [job map](docs/databricks.md#job-map); `EODHD_SILVER_JOB_NAME` can override the ETF Silver job name.

Notebook 14 uses the latest Silver session for each instrument and the XAMS, XETR or XWAR calendar. It requires a complete 21-session window, validates source timestamps and checks the input again before writing. The permitted write interval is **21:30 on session t through 08:00 on the target session**, with the upper bound excluded. SQL also checks the deadline and input availability. An insert-only `MERGE` preserves the first forecast for `(symbol, open_date)`, together with model and feature hashes and creation timestamps.

ETF extraction honors the Airflow logical date, but inference uses the current Spark clock: a historical DAG backfill does not reproduce historical forecasts. A successful notebook run can produce zero new rows when no forecast is eligible. Monitor freshness and row counts as well as task status. `max_active_runs=1` does not serialize manual notebook executions outside this DAG.

## Financial Markets Next Open dashboard

[Financial_Markets_Next_Open.lvdash.json](dashboards/Financial_Markets_Next_Open.lvdash.json) adds next-opening forecasts to Market Overview and its global filters. The export contains three datasets:

| Dataset | Source |
| --- | --- |
| `ETF_Prices` | `financial_markets.silver.eodhd_etfs_clean` |
| `NBP_FX_Rates` | `financial_markets.silver.nbp_fx_rates` |
| `ETF_Next_Open` | `financial_markets.gold.etf_open_forecasts_v1` |

The forecast card shows the estimated opening price, change from the previous close, target session, exchange and issue time. Its next-session logic is independent of the historical Date Range. It displays **Pending** while awaiting an eligible forecast and **Unavailable** when the deadline has passed without one. The query checks forecast timestamps and selects the earliest saved forecast for the next eligible opening.

Import the JSON as a new Databricks AI/BI dashboard, choose a SQL warehouse with read access to all three tables, validate the filters and publish it. Prepare the Gold forecast table with notebook 14 before querying it. Store the resulting dashboard ID in the Airflow Variable above; the export does not configure the warehouse, permissions or publication itself.

The earlier [Financial Markets Overview export](dashboards/Financial_Markets_Overview.lvdash.json) remains available. Notebooks 12–13 manage a separate historical backtest view; the new Next Open dataset reads the live forecast table instead.

## Setup and offline checks

Start with the [environment guide](docs/setup.md) for Azure storage, Unity Catalog and the original ingestion jobs. Then prepare the Yahoo Bronze/Silver objects, the unified view from notebook 04 and the Gold schema. Run notebooks 07–11 separately for training, or provision the trusted model archive required by notebook 14. Import notebook 14 and the new dashboard, configure the Airflow connection and Variables, and enable the schedule only after those dependencies are ready.

Keep ingestion/Airflow and ML dependencies in separate environments. For the existing offline checks on Linux or WSL with Python 3.12:

~~~bash
python3.12 -m venv .venv
source .venv/bin/activate
python -m pip install -r requirements.txt -r requirements-airflow.txt
python -m unittest discover -s tests -v
python tests/check_dags.py -v
~~~

These tests use local fixtures and DAG imports; they do not train models or submit cloud jobs. The existing dashboard test suite covers the original Overview export, not the new export's live SQL execution.

For a new exploratory ML environment, `python -m pip install -r requirements-ml.txt` installs the listed dependencies. This unpinned installation is not sufficient to reproduce an existing model: use its recorded versions instead. No model or dataset download is performed by that requirements file.

Configure credentials privately as described in the setup guide. Keep tokens, personal workspace paths, real resource identifiers, local configuration, Terraform state and generated model/data artifacts out of commits.

## Why file tracking alone is insufficient

The ETF API returns overlapping windows. A later source file can correct a date already seen, so discarding it solely because the date exists would lose the correction. [Notebook 02](notebooks/02_load_bronze.ipynb) tracks loaded files with `COPY INTO`; Silver resolves the newest valid observation by symbol and date. [Bronze checks](sql/bronze_checks.sql), [Silver checks](sql/silver_checks.sql) and the [input audit](scripts/audit_eodhd.py) inspect these different kinds of duplication.

The [recorded Airflow run history](docs/airflow/README.md) and [Databricks run results](docs/databricks.md#recorded-checks) are historical snapshots from the earlier ingestion workflow, not evidence that a fresh deployment or the current forecasting flow has run successfully.

## Current limitations

- Trading calendars are maintained in code. The training calendar ends on 2026-12-15, notebook 13 accepts extensions only through December 2026, and notebook 14 and the new dashboard cover 2026–2027.
- Notebook 14 and the dashboard both define market calendars; update and validate them together before extending the supported period.
- Notebooks 12–14 depend on a specific historical experiment. Retraining, changing the winner or extending coverage requires a reviewed update to their artifact and validation settings.
- Rerunning notebook 12 can switch the historical dashboard view back to its original snapshot. Serialize history updates; the check and view switch in notebook 13 are separate operations.
- Historical backtests use current source versions. Preserve a data snapshot and its provenance separately when a fully reproducible evaluation is required.
