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
from airflow.providers.databricks.operators.databricks import DatabricksRunNowOperator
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
        "dag_run": SimpleNamespace(
            start_date=pendulum.datetime(2026, 12, 8, 23, 30, tz="UTC")
        ),
    }
    if logical_date:
        context.update(logical_date=logical_date, data_interval_end=logical_date)
    return task.render_template(task.env, context, jinja_env=dag.get_template_env())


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

    def check_chain(self, dag, task_ids, schedule, jobs):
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
            ],
            "30 21 * * 1-5",
            {
                "load_bronze": "financial_markets_load_bronze",
                "transform_silver": "financial_markets_transform_silver",
            },
        )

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
        self.assertEqual(
            (env["FROM_DATE"], env["TO_DATE"]), ("2026-11-11", "2026-11-18")
        )
        self.assertEqual(render_env(self.fx, day)["NBP_DATE"], "2026-11-18")

    def test_manual_runs_without_logical_date(self):
        # The run starts on 8 December in UTC and 9 December in Warsaw.
        env = render_env(self.etf)
        self.assertEqual(
            (env["FROM_DATE"], env["TO_DATE"]), ("2026-12-02", "2026-12-09")
        )
        self.assertEqual(render_env(self.fx)["NBP_DATE"], "2026-12-09")
        self.assertEqual(
            render_env(self.fx, publication_date="2026-12-01")["NBP_DATE"], "2026-12-01"
        )


if __name__ == "__main__":
    unittest.main()
