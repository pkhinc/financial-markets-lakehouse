"""Check the AI/BI export and its SQL copies without connecting to a workspace."""

import json
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
FOLDER = ROOT / "dashboards"


def query_references(obj):
    """Return each query and optional field referenced by the widget encodings."""
    if isinstance(obj, dict):
        if "queryName" in obj:
            yield obj["queryName"], obj.get("fieldName")
        for value in obj.values():
            yield from query_references(value)
    elif isinstance(obj, list):
        for value in obj:
            yield from query_references(value)


class DashboardTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        source = FOLDER / "Financial_Markets_Overview.lvdash.json"
        dashboard = json.loads(source.read_text(encoding="utf-8"))
        cls.datasets = {ds["name"]: ds for ds in dashboard["datasets"]}
        cls.widgets = {
            item["widget"]["name"]: item["widget"]
            for page in dashboard["pages"]
            for item in page["layout"]
        }

    def test_sql_copies_and_silver_sources(self):
        tables = {"ETF_Prices": "eodhd_etfs_clean", "NBP_FX_Rates": "nbp_fx_rates"}
        self.assertEqual({d["displayName"] for d in self.datasets.values()}, set(tables))
        for dataset in self.datasets.values():
            name = dataset["displayName"]
            with self.subTest(dataset=name):
                sql = "".join(dataset["queryLines"]).replace("\r\n", "\n").strip()
                path = FOLDER / "sql" / (name.lower() + ".sql")
                self.assertEqual(sql, path.read_text(encoding="utf-8").strip())
                self.assertIn("financial_markets.silver." + tables[name], sql)

    def test_widget_references(self):
        for name, widget in self.widgets.items():
            with self.subTest(widget=name):
                queries = {item["name"]: item["query"] for item in widget["queries"]}
                self.assertEqual(len(queries), len(widget["queries"]))
                for query in queries.values():
                    self.assertIn(query["datasetName"], self.datasets)
                spec = widget["spec"]
                for query_name, field in query_references(spec):
                    self.assertIn(query_name, queries)
                    if field is not None:
                        fields = queries[query_name]["fields"]
                        self.assertIn(field, {item["name"] for item in fields})
                if "data" in spec:
                    query = queries[spec["data"]["queryName"]]
                    for channel in spec["encodings"].values():
                        self.assertIn(channel["fieldName"], {f["name"] for f in query["fields"]})

    def test_filter_scope_and_units(self):
        date_filter = self.widgets["date-range"]
        targets = {entry["query"]["datasetName"] for entry in date_filter["queries"]}
        self.assertEqual(targets, set(self.datasets))
        selector = self.widgets["select-etf"]["spec"]
        self.assertEqual(selector["widgetType"], "filter-single-select")
        self.assertTrue(selector["disallowAll"])
        for name in ("usd-pln", "eur-pln"):
            fmt = self.widgets[name]["spec"]["encodings"]["value"]["format"]
            self.assertEqual(fmt["currencyCode"], "PLN")
        change = self.widgets["daily-change"]["spec"]["encodings"]["value"]["format"]
        self.assertEqual(change["type"], "number-percent")


if __name__ == "__main__":
    unittest.main()
