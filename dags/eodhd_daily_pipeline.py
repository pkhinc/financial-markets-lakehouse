"""Load ETF prices, build Gold forecasts and refresh the Databricks dashboard."""

import os
import sys
from pathlib import Path

import pendulum
from airflow.providers.databricks.operators.databricks import (
    DatabricksRunNowOperator,
    DatabricksSubmitRunOperator,
)
from airflow.providers.standard.operators.bash import BashOperator
from airflow.sdk import DAG
from airflow.timetables.trigger import CronTriggerTimetable

PROJECT_DIR = os.getenv("FINANCIAL_PROJECT_DIR", str(Path(__file__).resolve().parents[1]))
WARSAW = "Europe/Warsaw"
# Manual runs in Airflow 3 can omit the logical date. Backfills must use the historical day.
RUN_TIME = "(logical_date | default(none) or dag_run.start_date).astimezone(dag.timezone)"

with DAG(
    dag_id="eodhd_daily_pipeline",
    start_date=pendulum.datetime(2026, 11, 1, tz=WARSAW),
    schedule=CronTriggerTimetable("30 21 * * 1-5", timezone=WARSAW),
    catchup=False,
    max_active_runs=1,
    is_paused_upon_creation=True,
    tags=["financial_markets", "eodhd"],
) as dag:
    extract_eodhd = BashOperator(
        task_id="extract_eodhd",
        cwd=PROJECT_DIR,
        bash_command=(
            'exec "$PROJECT_PYTHON" scripts/fetch_eodhd_daily.py '
            '--from-date "$FROM_DATE" --to-date "$TO_DATE"'
        ),
        env={
            "PROJECT_PYTHON": sys.executable,
            "FROM_DATE": "{{ (" + RUN_TIME + " - macros.timedelta(days=7)) | ds }}",
            "TO_DATE": "{{ " + RUN_TIME + " | ds }}",
        },
        append_env=True,
        do_xcom_push=False,
    )

    upload_to_adls = BashOperator(
        task_id="upload_to_adls",
        cwd=PROJECT_DIR,
        bash_command='exec "$PROJECT_PYTHON" scripts/upload_eodhd_to_adls.py',
        env={"PROJECT_PYTHON": sys.executable},
        append_env=True,
        do_xcom_push=False,
    )

    sync_to_databricks = BashOperator(
        task_id="sync_to_databricks",
        cwd=PROJECT_DIR,
        bash_command='exec "$PROJECT_PYTHON" scripts/sync_adls_to_databricks.py',
        env={"PROJECT_PYTHON": sys.executable},
        append_env=True,
        do_xcom_push=False,
    )

    load_bronze = DatabricksRunNowOperator(
        task_id="load_bronze",
        databricks_conn_id="databricks_default",
        job_name="financial_markets_load_bronze",
        wait_for_termination=True,
        polling_period_seconds=30,
    )

    transform_silver = DatabricksRunNowOperator(
        task_id="transform_silver",
        databricks_conn_id="databricks_default",
        job_name=os.getenv("EODHD_SILVER_JOB_NAME", "financial_markets_transform_silver"),
        wait_for_termination=True,
        polling_period_seconds=30,
    )

    # Run the forecasting notebook after Silver data is ready.
    forecast_gold = DatabricksSubmitRunOperator(
        task_id="forecast_gold",
        databricks_conn_id="databricks_default",
        json={
            "run_name": "financial_markets_etf_next_open",
            "tasks": [
                {
                    "task_key": "forecast_gold",
                    "notebook_task": {
                        "notebook_path": "{{ var.value.etf_forecast_notebook }}",
                        "source": "WORKSPACE",
                    },
                }
            ],
        },
        # API retries share a token; a new Airflow attempt gets a new token.
        idempotency_token=(
            "etf14-g-{{ dag_run.start_date.strftime('%Y%m%d%H%M%S%f') }}-{{ ti.try_number }}"
        ),
        timeout_seconds=1800,
        wait_for_termination=True,
        polling_period_seconds=30,
        trigger_rule="all_success",
    )

    # Refresh the published dashboard without subscriptions or emails.
    refresh_dashboard = DatabricksSubmitRunOperator(
        task_id="refresh_dashboard",
        databricks_conn_id="databricks_default",
        json={
            "run_name": "financial_markets_refresh_next_open",
            "tasks": [
                {
                    "task_key": "refresh_dashboard",
                    "dashboard_task": {
                        "dashboard_id": "{{ var.value.etf_dashboard_id }}",
                    },
                }
            ],
        },
        idempotency_token=(
            "etf14-d-{{ dag_run.start_date.strftime('%Y%m%d%H%M%S%f') }}-{{ ti.try_number }}"
        ),
        timeout_seconds=1800,
        wait_for_termination=True,
        polling_period_seconds=30,
        trigger_rule="all_success",
    )

    (
        extract_eodhd
        >> upload_to_adls
        >> sync_to_databricks
        >> load_bronze
        >> transform_silver
        >> forecast_gold
        >> refresh_dashboard
    )
