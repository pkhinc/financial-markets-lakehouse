"""Upload one historical ETF CSV to Azure Data Lake Storage without changes.

Install dependencies: python -m pip install azure-identity azure-storage-file-datalake python-dotenv
Sign in first: az login
Run from the project root: python scripts/upload_historical_etfs.py [CSV_PATH]
"""

import argparse
import os
import sys
from pathlib import Path

from azure.core import MatchConditions
from azure.core.exceptions import AzureError, ClientAuthenticationError
from azure.identity import AzureCliCredential
from azure.storage.filedatalake import DataLakeServiceClient
from project_storage import account_url

FILE_SYSTEM_NAME = "raw-data"
DEFAULT_CSV_PATH = (
    Path(__file__).resolve().parents[1]
    / "financial_etf_history"
    / "data"
    / "historical_etfs"
    / "SXR8_XETRA.csv"
)


def upload_historical_etf(csv_path: Path = DEFAULT_CSV_PATH) -> bool:
    """Upload the original bytes under the local filename; refuse existing targets."""
    csv_path = Path(csv_path)
    if csv_path.suffix.lower() != ".csv":
        print(f"ERROR: Expected a CSV file: {csv_path}", file=sys.stderr)
        return False

    relative_path = f"historical/yahoo/etfs/{csv_path.name}"
    destination = f"{account_url('dfs')}/{FILE_SYSTEM_NAME}/{relative_path}"
    try:
        # Binary mode preserves encoding, BOM, line endings and every CSV value.
        with csv_path.open("rb") as data:
            size = os.fstat(data.fileno()).st_size
            if size == 0:
                print(f"ERROR: CSV file is empty: {csv_path}", file=sys.stderr)
                return False

            with DataLakeServiceClient(
                account_url=account_url("dfs"),
                credential=AzureCliCredential(),
            ) as service_client:
                file_system_client = service_client.get_file_system_client(
                    file_system=FILE_SYSTEM_NAME
                )
                file_client = file_system_client.get_file_client(relative_path)
                # overwrite=True enables file creation in the Data Lake SDK;
                # IfMissing makes creation conditional and prevents overwriting.
                file_client.upload_data(
                    data,
                    length=size,
                    overwrite=True,
                    match_condition=MatchConditions.IfMissing,
                )
    except ClientAuthenticationError as exc:
        print(
            f"ERROR: Azure CLI authentication failed. Run 'az login'. Details: {exc}",
            file=sys.stderr,
        )
        return False
    except (AzureError, OSError) as exc:
        print(f"ERROR: Upload to {destination} failed: {exc}", file=sys.stderr)
        return False

    print(f"OK: Uploaded {csv_path} -> {destination} ({size} bytes)")
    return True


def main() -> int:
    parser = argparse.ArgumentParser(
        description="Upload one unchanged CSV to raw-data. Existing files are not overwritten."
    )
    parser.add_argument(
        "csv_path",
        nargs="?",
        type=Path,
        default=DEFAULT_CSV_PATH,
        help=f"Local CSV path (default: {DEFAULT_CSV_PATH})",
    )
    args = parser.parse_args()
    return 0 if upload_historical_etf(args.csv_path) else 1


if __name__ == "__main__":
    sys.exit(main())
