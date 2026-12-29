"""Offline checks for the sample. Run with python3 demo/test_demo.py."""
from copy import deepcopy
import csv
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

import run_demo as demo


class TestDemo(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.sample = demo.load_sample()
        cls.silver, cls.counts, cls.forecasts, cls.history = demo.run(cls.sample)

    def test_quality_and_latest_valid_snapshot(self):
        self.assertTrue(self.sample["synthetic"])
        self.assertEqual(len(self.sample["rows"]), 262)
        self.assertEqual(self.counts, {"Kept": 255, "Older copy": 5,
                                       "Invalid volume": 1, "Invalid range": 1})
        self.assertEqual(len({(r["symbol"], r["date"]) for r in self.silver}), 255)
        self.assertEqual(demo.clean(reversed(self.sample["rows"])), (self.silver, self.counts))
        self.assertTrue(all(r["snapshot"].endswith("T20:30:00Z") for r in self.silver))

    def test_next_open_by_exchange(self):
        self.assertEqual(self.sample["model"]["features"], demo.NAMES)
        self.assertEqual(len(demo.NAMES), 27)
        self.assertEqual(len(self.forecasts), 5)
        expected = {
            "CNDX.AS": ("2026-12-24", "EUR", 1109.01),
            "EMIM.AS": ("2026-12-24", "EUR", 56.10),
            "ETFBM40TR.WAR": ("2026-12-28", "PLN", 150.62),
            "ETFBW20TR.WAR": ("2026-12-28", "PLN", 92.67),
            "SXR8.XETRA": ("2026-12-28", "EUR", 677.45),
        }
        actual = {r["symbol"]: (r["open_date"], r["currency"], round(r["forecast_open"], 2))
                  for r in self.forecasts}
        self.assertEqual(actual, expected)
        for row in self.forecasts:
            self.assertEqual(row["as_of_date"], "2026-12-23")
            self.assertNotIn("actual_open", row)

    def test_backtest_period_and_baseline(self):
        self.assertEqual(len(self.history), 150)
        for row in self.history:
            self.assertLess(self.sample["trainedThrough"], row["as_of_date"])
            self.assertLess(row["as_of_date"], row["open_date"])
            self.assertLessEqual(row["open_date"], self.sample["asOf"])
            error = 100 * abs(row["actual_open"] - row["previous_close"]) / row["actual_open"]
            self.assertAlmostEqual(row["baseline_error_pct"], error, places=6)

    def test_known_open_does_not_change_its_own_forecast(self):
        sample = deepcopy(self.sample)
        day = self.history[0]["open_date"]
        row = next(r for r in sample["rows"] if r["symbol"] == "CNDX.AS" and r["date"] == day)
        row["open"] = row["low"]
        new = demo.run(sample)[3][0]
        self.assertNotEqual(new["actual_open"], self.history[0]["actual_open"])
        self.assertEqual(new["forecast_open"], self.history[0]["forecast_open"])

    def test_incomplete_window_fails(self):
        sample = deepcopy(self.sample)
        sample["rows"].remove(self.silver[15])
        with self.assertRaisesRegex(ValueError, "Missing or unexpected sessions"):
            demo.run(sample)

    def test_csv_export_from_any_folder(self):
        expected = {"bronze.csv": 262, "silver.csv": 255, "forecasts.csv": 5, "backtest.csv": 150}
        with tempfile.TemporaryDirectory() as temp:
            folder = Path(temp) / "offline results"
            command = [sys.executable, "-I", "-S", str(demo.HERE / "run_demo.py"), "--out", str(folder)]
            for _ in range(2):
                subprocess.run(command, cwd=temp, capture_output=True, check=True)
                self.assertEqual({p.name for p in folder.iterdir()}, set(expected))
                for name, count in expected.items():
                    with (folder / name).open(encoding="utf-8", newline="") as handle:
                        self.assertEqual(len(list(csv.DictReader(handle))), count)


if __name__ == "__main__":
    unittest.main(verbosity=2)
