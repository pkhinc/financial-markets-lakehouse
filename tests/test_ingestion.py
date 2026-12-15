"""Offline regression checks. API requests, Azure writes and Databricks uploads are mocked."""

import io
import json
import os
import sys
import tempfile
import unittest
from contextlib import redirect_stdout
from datetime import date
from pathlib import Path
from unittest.mock import MagicMock, patch
from urllib.error import HTTPError

import requests
from azure.core import MatchConditions
from azure.core.exceptions import ResourceExistsError

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))

import audit_eodhd
import fetch_eodhd_daily as etf
import fetch_nbp_fx as nbp
import project_storage
import sync_adls_to_databricks as etf_sync
import sync_nbp_to_databricks as nbp_sync
import upload_eodhd_to_adls as upload

DAY = date(2026, 1, 2)
TICK = "EXAMPLE_TEST_20260102T210000123456Z.json"
FAKE = [
    {
        "table": "A",
        "no": "example",
        "effectiveDate": DAY.isoformat(),
        "rates": [{"code": "USD", "mid": 4.1}, {"code": "EUR", "mid": 4.2}],
    }
]


class IngestionTests(unittest.TestCase):
    def test_date_and_two_currencies(self):
        with redirect_stdout(io.StringIO()):
            self.assertEqual(nbp.show_rates(json.dumps(FAKE).encode(), DAY), DAY)
            for rates in (
                FAKE[0]["rates"][:1],
                FAKE[0]["rates"] * 2,
                [{"code": "USD", "mid": 0}, {"code": "EUR", "mid": 1}],
            ):
                raw = json.dumps([{**FAKE[0], "rates": rates}]).encode()
                with self.assertRaises(ValueError):
                    nbp.show_rates(raw, DAY)
            with self.assertRaises(ValueError):
                nbp.show_rates(json.dumps(FAKE).encode(), date(2026, 1, 1))

    def test_publication_not_found_and_service_errors(self):
        for status in (404, 500):
            error = HTTPError("https://example.invalid", status, "test", None, None)
            with patch.object(nbp, "urlopen", side_effect=error):
                if status == 404:
                    self.assertIsNone(nbp.fetch_table(DAY))
                    with (
                        patch.object(
                            sys, "argv", ["fetch_nbp_fx.py", "--date", str(DAY), "--upload"]
                        ),
                        patch.object(nbp, "upload_table") as store,
                        redirect_stdout(io.StringIO()),
                    ):
                        self.assertEqual(nbp.main(), 99)
                        store.assert_not_called()
                else:
                    with self.assertRaises(HTTPError):
                        nbp.fetch_table(DAY)

    def test_etf_request_failure_hides_url(self):
        with (
            patch.dict(os.environ, EODHD_API_TOKEN="unit-test"),
            patch.object(etf, "load_dotenv"),
            patch.object(
                etf.requests, "get", side_effect=requests.HTTPError("url-including-private-query")
            ),
            self.assertRaisesRegex(RuntimeError, r"^EODHD request failed for EXAMPLE[.]TEST$"),
        ):
            etf.fetch_eodhd("EXAMPLE.TEST", "EXAMPLE_TEST.json", DAY, DAY)

    def test_download_preserves_bytes_and_file_contract(self):
        with (
            tempfile.TemporaryDirectory() as td,
            patch.dict(os.environ, EODHD_API_TOKEN="unit-test"),
            patch.object(etf, "load_dotenv"),
            patch.object(etf, "__file__", str(Path(td) / "scripts/fetch_eodhd_daily.py")),
            patch.object(etf.requests, "get") as get,
            redirect_stdout(io.StringIO()),
        ):
            rows = [{"date": str(DAY)}]
            get.return_value.json.return_value = rows
            get.return_value.content = json.dumps(rows).encode()
            etf.fetch_eodhd("EXAMPLE.TEST", "EXAMPLE_TEST.json", DAY, DAY)
            out = Path(td) / "data/api/eodhd"
            (file,) = list(out.glob("*.json"))
            self.assertIsNotNone(etf_sync.FILE_PATTERN.fullmatch(file.name))
            self.assertEqual(file.read_bytes(), get.return_value.content)
            (out / "EXAMPLE_TEST_20000101T010000000001Z.json").write_bytes(file.read_bytes())
            (out / "legacy.json").write_text("[]")
            counts, dates = audit_eodhd.audit(out)
            self.assertEqual(counts["EXAMPLE.TEST"], 2)
            self.assertEqual(dates, {("EXAMPLE.TEST", DAY): 2})

    def test_upload_is_conditional(self):
        directory = MagicMock()
        client = directory.get_file_client.return_value
        with tempfile.TemporaryDirectory() as td:
            path = Path(td) / TICK
            path.write_bytes(b"[]")
            self.assertEqual(upload.upload_eodhd_file(path, directory), "uploaded")
            self.assertEqual(
                client.upload_data.call_args.kwargs["match_condition"], MatchConditions.IfMissing
            )
            client.upload_data.side_effect = ResourceExistsError("exists")
            self.assertEqual(upload.upload_eodhd_file(path, directory), "skipped")

    def test_sync_checks_existing_bytes(self):
        workspace = MagicMock()
        workspace.files.download.return_value.contents = io.BytesIO(b"same")
        self.assertFalse(nbp_sync.copy_and_verify(workspace, "/example/path", b"same", True))
        workspace.files.upload.assert_not_called()
        workspace.files.download.return_value.contents = io.BytesIO(b"old")
        with self.assertRaises(RuntimeError):
            nbp_sync.copy_and_verify(workspace, "/example/path", b"new", True)

    def test_storage_endpoints(self):
        with (
            patch.dict(os.environ, AZURE_STORAGE_ACCOUNT="examplelake"),
            patch.object(project_storage, "load_dotenv"),
        ):
            self.assertEqual(
                project_storage.account_url("dfs"), "https://examplelake.dfs.core.windows.net"
            )
            self.assertEqual(
                project_storage.account_url("blob"), "https://examplelake.blob.core.windows.net"
            )
            with self.assertRaises(ValueError):
                project_storage.account_url("bad")
            os.environ["AZURE_STORAGE_ACCOUNT"] = "bad/url"
            with self.assertRaises(ValueError):
                project_storage.account_url("dfs")


if __name__ == "__main__":
    unittest.main()
