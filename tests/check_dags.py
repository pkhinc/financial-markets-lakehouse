"""Run with python tests/check_dags.py inside the Airflow environment. No live tasks."""

import os
import runpy
import sys
import unittest
from datetime import timedelta
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

import pendulum
from airflow.providers.databricks.operators.databricks import (
    DatabricksRunNowOperator,
    DatabricksSubmitRunOperator,
)
from airflow.providers.standard.operators.bash import BashOperator

ROOT = Path(__file__).resolve().parents[1]


def load_dag(dag_id):
    return runpy.run_path(str(ROOT / "dags" / f"{dag_id}.py"))["dag"]


def render_env(dag, logical_date=None, publication_date=None):
    task = dag.topological_sort()[0]
    context = {
        "dag": dag,
        "params": {"publication_date": publication_date},
        "macros": SimpleNamespace(timedelta=timedelta),
        "dag_run": SimpleNamespace(start_date=pendulum.datetime(2026, 12, 8, 23, 30, tz="UTC")),
    }
    if logical_date:
        context.update(logical_date=logical_date, data_interval_end=logical_date)
    return task.render_template(task.env, context, jinja_env=dag.get_template_env())


def render_submit_run(task, start_date, try_number=1):
    # Supply Variables locally so rendering never reads the Airflow backend.
    context = {
        "var": SimpleNamespace(
            value=SimpleNamespace(
                etf_forecast_notebook="/Shared/etf_forecast",
                etf_dashboard_id="test-dashboard",
            )
        ),
        "dag_run": SimpleNamespace(start_date=start_date),
        "ti": SimpleNamespace(try_number=try_number),
    }
    payload = dict(task.json)
    # Provider versions keep named settings in JSON or separate attributes.
    for key in ("timeout_seconds", "idempotency_token"):
        if hasattr(task, key):
            payload[key] = getattr(task, key)
    return task.render_template(payload, context, jinja_env=task.dag.get_template_env())


class AirflowTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        with patch.dict(
            os.environ,
            FINANCIAL_PROJECT_DIR=str(ROOT),
            EODHD_SILVER_JOB_NAME="financial_markets_transform_silver",
        ):
            cls.etf = load_dag("eodhd_daily_pipeline")
            cls.fx = load_dag("nbp_fx_daily")

    def check_chain(self, dag, task_ids, schedule, jobs, submitted_jobs=()):
        tasks = dag.topological_sort()
        self.assertEqual([task.task_id for task in tasks], task_ids)
        self.assertFalse(dag.catchup)
        self.assertEqual(str(dag.timezone), "Europe/Warsaw")
        self.assertEqual(dag.timetable.summary, schedule)
        for i, task in enumerate(tasks):
            self.assertEqual(task.downstream_task_ids, set(task_ids[i + 1 : i + 2]))
            if task.task_id in jobs:
                self.assertIsInstance(task, DatabricksRunNowOperator)
                self.assertEqual(task.job_name, jobs[task.task_id])
                self.assertEqual(task.databricks_conn_id, "databricks_default")
                self.assertTrue(task.wait_for_termination)
            elif task.task_id in submitted_jobs:
                self.assertIsInstance(task, DatabricksSubmitRunOperator)
                self.assertEqual(task.databricks_conn_id, "databricks_default")
                self.assertTrue(task.wait_for_termination)
            else:
                self.assertIsInstance(task, BashOperator)
                self.assertEqual(task.cwd, str(ROOT))
                self.assertEqual(task.env["PROJECT_PYTHON"], sys.executable)
                script = task.bash_command.split()[2]
                self.assertTrue((ROOT / script).is_file())

    def test_etf_dependencies_and_jobs(self):
        self.check_chain(
            self.etf,
            [
                "extract_eodhd",
                "upload_to_adls",
                "sync_to_databricks",
                "load_bronze",
                "transform_silver",
                "forecast_gold",
                "refresh_dashboard",
            ],
            "30 21 * * 1-5",
            {
                "load_bronze": "financial_markets_load_bronze",
                "transform_silver": "financial_markets_transform_silver",
            },
            submitted_jobs=("forecast_gold", "refresh_dashboard"),
        )
        self.assertEqual(self.etf.max_active_runs, 1)

    def test_etf_submitted_runs(self):
        cases = {
            "forecast_gold": (
                "financial_markets_etf_next_open",
                {
                    "notebook_task": {
                        "notebook_path": "{{ var.value.etf_forecast_notebook }}",
                        "source": "WORKSPACE",
                    }
                },
            ),
            "refresh_dashboard": (
                "financial_markets_refresh_next_open",
                {"dashboard_task": {"dashboard_id": "{{ var.value.etf_dashboard_id }}"}},
            ),
        }
        start_date = pendulum.datetime(2026, 12, 9, 20, 30, tz="UTC")
        rendered = {}
        for task_id, (run_name, task_config) in cases.items():
            with self.subTest(task_id=task_id):
                task = self.etf.get_task(task_id)
                self.assertEqual(task.json["run_name"], run_name)
                self.assertEqual(task.json["tasks"], [{"task_key": task_id, **task_config}])
                self.assertEqual(task.polling_period_seconds, 30)
                self.assertEqual(task.trigger_rule, "all_success")
                rendered[task_id] = render_submit_run(task, start_date)
                self.assertEqual(int(rendered[task_id]["timeout_seconds"]), 1800)
        self.assertEqual(
            rendered["forecast_gold"]["tasks"][0]["notebook_task"]["notebook_path"],
            "/Shared/etf_forecast",
        )
        self.assertEqual(
            rendered["refresh_dashboard"]["tasks"][0]["dashboard_task"]["dashboard_id"],
            "test-dashboard",
        )

    def test_etf_idempotency_tokens(self):
        start_date = pendulum.datetime(2026, 12, 9, 20, 30, tz="UTC")
        tokens = []
        for task_id in ("forecast_gold", "refresh_dashboard"):
            with self.subTest(task_id=task_id):
                task = self.etf.get_task(task_id)
                token = render_submit_run(task, start_date)["idempotency_token"]
                tokens.append(token)
                self.assertTrue(token)
                self.assertLessEqual(len(token), 64)
                self.assertEqual(token, render_submit_run(task, start_date)["idempotency_token"])
                self.assertNotEqual(
                    token,
                    render_submit_run(task, start_date.add(days=1))["idempotency_token"],
                )
                # Preserve the source DAG's separate token for each Airflow attempt.
                self.assertNotEqual(
                    token, render_submit_run(task, start_date, try_number=2)["idempotency_token"]
                )
        self.assertEqual(len(set(tokens)), 2)

    def test_fx_dependencies_and_jobs(self):
        self.check_chain(
            self.fx,
            ["fetch_nbp_to_adls", "sync_nbp_to_databricks", "load_nbp_fx_to_silver"],
            "0 13 * * 1-5",
            {"load_nbp_fx_to_silver": "financial_markets_nbp_fx_to_silver"},
        )
        self.assertIn(99, self.fx.get_task("fetch_nbp_to_adls").skip_on_exit_code)

    def test_historical_dates(self):
        day = pendulum.datetime(2026, 11, 18, 20, 30, tz="UTC")
        env = render_env(self.etf, day)
        self.assertEqual((env["FROM_DATE"], env["TO_DATE"]), ("2026-11-11", "2026-11-18"))
        self.assertEqual(render_env(self.fx, day)["NBP_DATE"], "2026-11-18")

    def test_manual_runs_without_logical_date(self):
        # The run starts on 8 December in UTC and 9 December in Warsaw.
        env = render_env(self.etf)
        self.assertEqual((env["FROM_DATE"], env["TO_DATE"]), ("2026-12-02", "2026-12-09"))
        self.assertEqual(render_env(self.fx)["NBP_DATE"], "2026-12-09")
        self.assertEqual(
            render_env(self.fx, publication_date="2026-12-01")["NBP_DATE"], "2026-12-01"
        )


if __name__ == "__main__":
    unittest.main()
