import io
import logging
import os
import re
from pathlib import Path, PurePosixPath

from azure.identity import AzureCliCredential
from azure.storage.filedatalake import DataLakeServiceClient
from databricks.sdk import WorkspaceClient
from dotenv import load_dotenv
from project_storage import account_url

logger = logging.getLogger(__name__)
logging.basicConfig(level=logging.INFO)
logging.getLogger("azure").setLevel(logging.WARNING)

# Load environment variables from the project root
ENV_PATH = Path(__file__).resolve().parent.parent / ".env"
load_dotenv(dotenv_path=ENV_PATH)

# Azure ADLS Gen2
FILE_SYSTEM_NAME = "raw-data"
SOURCE_DIRECTORY = "api/eodhd/etfs"

# Databricks Unity Catalog
DESTINATION_VOLUME = "/Volumes/financial_markets/bronze/eodhd_landing"

# True = test bez przesyłania danych
DRY_RUN = False

FILE_PATTERN = re.compile(r".+_[0-9]{8}T[0-9]{12}Z\.json$")


def sync_adls_to_databricks():

    # 1. Sprawdzenie konfiguracji Databricks
    if not os.getenv("DATABRICKS_HOST") or not os.getenv("DATABRICKS_TOKEN"):
        raise RuntimeError("Brakuje DATABRICKS_HOST lub DATABRICKS_TOKEN")

    # 2. Połączenie z Azure ADLS Gen2
    credential = AzureCliCredential()

    service_client = DataLakeServiceClient(account_url=account_url("dfs"), credential=credential)

    file_system_client = service_client.get_file_system_client(file_system=FILE_SYSTEM_NAME)

    # 3. Połączenie z Databricks
    workspace = WorkspaceClient()

    # 4. Pobranie nazw plików istniejących w Volume
    existing_files = {
        PurePosixPath(item.path).name
        for item in workspace.files.list_directory_contents(DESTINATION_VOLUME)
        if item.path
    }

    uploaded_count = 0
    skipped_count = 0
    pending_count = 0

    # 5. Wyszukiwanie plików JSON w Azure
    for path in file_system_client.get_paths(path=SOURCE_DIRECTORY, recursive=False):
        if path.is_directory:
            continue

        file_name = PurePosixPath(path.name).name

        if not FILE_PATTERN.fullmatch(file_name):
            continue

        # 6. Pominięcie plików istniejących
        if file_name in existing_files:
            logger.info(f"Pominięto: {file_name}")
            skipped_count += 1
            continue

        destination_path = f"{DESTINATION_VOLUME}/{file_name}"

        # 7. Tryb testowy
        if DRY_RUN:
            logger.info(f"[DRY RUN] Do przesłania: {file_name}")
            pending_count += 1
            continue

        # 8. Pobranie pliku z Azure
        file_client = file_system_client.get_file_client(path.name)
        file_contents = file_client.download_file().readall()

        # 9. Upload do Databricks Volume
        workspace.files.upload(destination_path, io.BytesIO(file_contents), overwrite=False)

        logger.info(f"Przesłano: {file_name}")
        uploaded_count += 1
        existing_files.add(file_name)

    # 10. Podsumowanie
    logger.info(
        f"Podsumowanie: uploaded={uploaded_count}, skipped={skipped_count}, pending={pending_count}"
    )


if __name__ == "__main__":
    sync_adls_to_databricks()
