"""Oddzielny DAG dla tabeli A NBP, przeznaczony do lokalnej instancji Airflow w WSL."""

import os
import sys
from datetime import timedelta
from pathlib import Path

import pendulum
from airflow.providers.databricks.operators.databricks import DatabricksRunNowOperator
from airflow.providers.standard.operators.bash import BashOperator
from airflow.sdk import DAG, Param
from airflow.timetables.trigger import CronTriggerTimetable

PROJECT_DIR = os.getenv("FINANCIAL_PROJECT_DIR", str(Path(__file__).resolve().parents[1]))
WARSAW = "Europe/Warsaw"

with DAG(
    dag_id="nbp_fx_daily",
    start_date=pendulum.datetime(2026, 11, 1, tz=WARSAW),
    schedule=CronTriggerTimetable("0 13 * * 1-5", timezone=WARSAW),
    catchup=False,
    max_active_runs=1,
    is_paused_upon_creation=True,
    params={
        "publication_date": Param(
            None,
            type=["null", "string"],
            format="date",
            title="Data publikacji NBP (opcjonalna przy ręcznym uruchomieniu)",
        )
    },
    tags=["financial_markets", "nbp"],
) as dag:
    fetch_nbp_to_adls = BashOperator(
        task_id="fetch_nbp_to_adls",
        cwd=PROJECT_DIR,
        bash_command='exec "$PROJECT_PYTHON" scripts/fetch_nbp_fx.py --date "$NBP_DATE" --upload',
        env={
            "PROJECT_PYTHON": sys.executable,
            # Dla harmonogramu i backfillu używamy dnia interwału w polskiej strefie.
            # Ręczny run bez interwału może wskazać datę w formularzu.
            "NBP_DATE": (
                "{{ params.publication_date or "
                "(data_interval_end | default(none) or dag_run.start_date)"
                ".astimezone(dag.timezone).strftime('%Y-%m-%d') }}"
            ),
        },
        append_env=True,
        skip_on_exit_code=99,
        retries=2,
        retry_delay=timedelta(minutes=10),
        do_xcom_push=False,
    )

    sync_nbp_to_databricks = BashOperator(
        task_id="sync_nbp_to_databricks",
        cwd=PROJECT_DIR,
        bash_command='exec "$PROJECT_PYTHON" scripts/sync_nbp_to_databricks.py',
        env={"PROJECT_PYTHON": sys.executable},
        append_env=True,
        retries=2,
        retry_delay=timedelta(minutes=10),
        do_xcom_push=False,
    )

    load_nbp_fx_to_silver = DatabricksRunNowOperator(
        task_id="load_nbp_fx_to_silver",
        databricks_conn_id="databricks_default",
        job_name="financial_markets_nbp_fx_to_silver",
        wait_for_termination=True,
        polling_period_seconds=30,
    )

    fetch_nbp_to_adls >> sync_nbp_to_databricks >> load_nbp_fx_to_silver
