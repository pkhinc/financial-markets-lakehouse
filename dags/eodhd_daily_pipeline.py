"""Fetch ETF price snapshots, copy them to a volume and run Bronze and Silver jobs."""

import os
import sys
from pathlib import Path

import pendulum
from airflow.providers.databricks.operators.databricks import DatabricksRunNowOperator
from airflow.providers.standard.operators.bash import BashOperator
from airflow.sdk import DAG
from airflow.timetables.trigger import CronTriggerTimetable

PROJECT_DIR = os.getenv(
    "FINANCIAL_PROJECT_DIR", str(Path(__file__).resolve().parents[1])
)
WARSAW = "Europe/Warsaw"
# Manual runs in Airflow 3 can omit the logical date. Backfills must use the historical day.
RUN_TIME = (
    "(logical_date | default(none) or dag_run.start_date).astimezone(dag.timezone)"
)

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
        job_name=os.getenv(
            "EODHD_SILVER_JOB_NAME", "financial_markets_transform_silver"
        ),
        wait_for_termination=True,
        polling_period_seconds=30,
    )

    (
        extract_eodhd
        >> upload_to_adls
        >> sync_to_databricks
        >> load_bronze
        >> transform_silver
    )
