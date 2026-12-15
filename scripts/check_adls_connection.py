"""Check read access to the raw-data container in Azure Data Lake Storage.

Install dependencies: python -m pip install azure-identity azure-storage-file-datalake python-dotenv
Sign in first: az login
Run from the project root: python scripts/check_adls_connection.py
"""

import sys

from azure.core.exceptions import AzureError, ClientAuthenticationError
from azure.identity import AzureCliCredential
from azure.storage.filedatalake import DataLakeServiceClient
from project_storage import storage_account_name


def check_adls_connection(
    account_name: str | None = None, file_system_name: str = "raw-data"
) -> bool:
    """Return True if the signed-in Azure CLI user can read container properties."""
    account_name = account_name or storage_account_name()
    account_url = f"https://{account_name}.dfs.core.windows.net"

    try:
        with DataLakeServiceClient(
            account_url=account_url,
            credential=AzureCliCredential(),
        ) as service_client:
            file_system_client = service_client.get_file_system_client(file_system=file_system_name)
            file_system_client.get_file_system_properties()
    except ClientAuthenticationError as exc:
        print(
            f"ERROR: Azure CLI authentication failed. Run 'az login'. Details: {exc}",
            file=sys.stderr,
        )
        return False
    except AzureError as exc:
        print(
            f"ERROR: Cannot read properties of {account_url}/{file_system_name}: {exc}",
            file=sys.stderr,
        )
        return False

    print(f"OK: Read container properties: {account_url}/{file_system_name}")
    return True


if __name__ == "__main__":
    sys.exit(0 if check_adls_connection() else 1)
