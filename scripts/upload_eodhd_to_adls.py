import logging
import re
from pathlib import Path

from azure.core import MatchConditions
from azure.core.exceptions import ResourceExistsError
from azure.identity import AzureCliCredential
from azure.storage.filedatalake import DataLakeServiceClient
from project_storage import account_url

logger = logging.getLogger(__name__)
logging.basicConfig(level=logging.INFO)
logging.getLogger("azure").setLevel(logging.WARNING)

FILE_SYSTEM_NAME = "raw-data"
DESTINATION_DIRECTORY = "api/eodhd/etfs"


def upload_eodhd_file(local_path: Path, directory_client):

    # 5. Pobranie klienta pliku docelowego
    destination_file_name = local_path.name
    file_client = directory_client.get_file_client(destination_file_name)

    # 6. Odczyt lokalnego pliku i przesłanie go do ADLS
    with open(local_path, "rb") as local_file:
        file_contents = local_file.read()
        try:
            file_client.upload_data(
                file_contents,
                overwrite=True,  # Create only when IfMissing holds.
                match_condition=MatchConditions.IfMissing,
            )
        except ResourceExistsError:
            logger.info(f"Plik {destination_file_name} już istnieje i został pominięty.")
            return "skipped"
        else:
            logger.info(f"Plik {destination_file_name} został pomyślnie przesłany do ADLS.")
            return "uploaded"


if __name__ == "__main__":
    # 1. Uwierzytelnienie za pomocą Azure CLI
    credential = AzureCliCredential()

    # 2. Połączenie z usługą Data Lake
    service_client = DataLakeServiceClient(account_url=account_url("dfs"), credential=credential)

    # 3. Pobranie klienta systemu plików
    file_system_client = service_client.get_file_system_client(file_system=FILE_SYSTEM_NAME)

    directory_up = file_system_client.get_directory_client("api/eodhd")

    if not directory_up.exists():
        directory_up.create_directory()

    directory = file_system_client.get_directory_client("api/eodhd/etfs")

    if not directory.exists():
        directory.create_directory()

    # 4. Pobranie klienta katalogu docelowego
    directory_client = file_system_client.get_directory_client(DESTINATION_DIRECTORY)

    local_directory = Path(__file__).resolve().parents[1] / "data" / "api" / "eodhd"
    uploaded_count = 0
    skipped_count = 0

    for local_file_path in local_directory.glob("*.json"):
        if not local_file_path.is_file():
            continue
        if not re.fullmatch(r".+_[0-9]{8}T[0-9]{12}Z", local_file_path.stem):
            continue
        status = upload_eodhd_file(local_file_path, directory_client)
        if status == "uploaded":
            uploaded_count += 1
        elif status == "skipped":
            skipped_count += 1

    logger.info(
        f"Podsumowanie: przesłano {uploaded_count} plików, pominięto {skipped_count} plików."
    )
