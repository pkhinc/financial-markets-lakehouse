# Operating the two Airflow DAGs

Both workflows ran in a local Airflow environment on Ubuntu under WSL. The scheduler needs that environment to be running. Warsaw time is used throughout, including when a run is replayed for an earlier day.

![Airflow run states and trigger types by weekday](run-history.svg)

## What the export shows

The 15 December 2026 snapshot contains up to 30 recent runs per DAG. Logical dates determine the columns in the chart. A backfill can therefore appear under an earlier date than its actual execution. The export only retains the logical timestamp, trigger type, state and elapsed seconds where available.

| Run log | Scheduled successes | Backfill successes | Manual successes | Running at export | Total |
| --- | ---: | ---: | ---: | ---: | ---: |
| [EODHD](eodhd_daily_pipeline.json) | 21 | 6 | 2 | 1 | 30 |
| [NBP](nbp_fx_daily.json) | 4 | 0 | 2 | 1 | 7 |
| **Both DAGs** | **25** | **6** | **4** | **2** | **37** |

The six EODHD backfills cover 17–20 and 23–24 November. Both runs for 14 December were still marked `running` at export. A successful DAG run can include skipped tasks. These records describe past executions, during which the DAGs evolved. Check the target tables separately to confirm data completeness.

## What each task does

The [EODHD DAG](../../dags/eodhd_daily_pipeline.py) runs on weekdays at **21:30**.

| Task | Responsibility |
| --- | --- |
| `extract_eodhd` | Request five ETFs from the logical date minus seven calendar days through the logical date. Save timestamped JSON files. |
| `upload_to_adls` | Upload eligible snapshots to the private `raw-data` container. Preserve any object already stored under that name. |
| `sync_to_databricks` | Compare names in ADLS and the Unity Catalog volume. Copy missing files. |
| `load_bronze` | Trigger `financial_markets_load_bronze` and wait for the outcome. |
| `transform_silver` | Trigger the ETF Silver job once Bronze succeeds. |

The [NBP DAG](../../dags/nbp_fx_daily.py) runs on weekdays at **13:00**.

| Task | Responsibility |
| --- | --- |
| `fetch_nbp_to_adls` | Validate the date, currency count and positive mid rates. Store the complete NBP Table A response for the day. |
| `sync_nbp_to_databricks` | Copy daily files to the NBP volume and verify new copies byte for byte. |
| `load_nbp_fx_to_silver` | Trigger `financial_markets_nbp_fx_to_silver` and wait for the outcome. |

For a requested date without an NBP publication, HTTP 404 maps to exit code `99`. Airflow skips the task and downstream steps. Other fetch errors can retry twice, ten minutes apart. A weekday schedule alone cannot tell whether a market or the NBP published data that day.

## Running and replaying

1. Configure the [project environment](../../README.md#setup). The Airflow worker must see the scripts, the Azure CLI login and the Databricks credentials. For the three job triggers, configure the Airflow connection `databricks_default` against the same workspace as the SDK.
2. Point Airflow at the repository's `dags` directory. For copies in a separate DAG folder, set `FINANCIAL_PROJECT_DIR` to the absolute repository root in the Airflow environment. Use only one copy of each DAG.
3. Check that the job names are unique in the workspace. The default ETF Silver name is `financial_markets_transform_silver`. Set `EODHD_SILVER_JOB_NAME` in the Airflow environment if the name differs. The repository uses a job name in place of a workspace-specific numeric ID.
4. Both DAGs start paused on first import. Check the graph and connections before enabling them. Each DAG limits active runs to one. Automatic catchup is off.
5. For a missed interval, backfill the affected weekdays in Airflow. To request a single NBP table manually, set `publication_date` to `YYYY-MM-DD` in the trigger form. Replaying a date can make new API calls and incur compute charges.
6. Review task states, then check file counts and business keys in Databricks. Replaying the ETF extraction creates new snapshot names. If extraction succeeded and only a later task failed, rerun from that failed task to reuse the existing files.

### Offline DAG checks

From the repository root, use the Airflow environment to check dependencies, schedules and rendered dates without calling either API or starting any jobs.

```bash
python tests/check_dags.py -v
```

### Inspect the local Airflow history

```bash
airflow dags list-runs eodhd_daily_pipeline -o json
airflow dags list-runs nbp_fx_daily -o json
```

Keep the full CLI output local. The JSON files in this directory contain only the fields used for the summary.
