"""Copy the audited Yahoo history from ADLS to the Databricks landing volume.

Run python scripts/sync_yahoo_to_databricks.py from the repository root
using the project's Python environment, or use the script's absolute path.
Configuration comes from the repository's .env file or the environment.
By default, validate Azure and Volume contents without writing.
Use --upload to copy missing files after all checks pass.
The financial_markets.bronze.yahoo_landing volume must already exist.
Source data, tables and daily pipeline configuration are left unchanged.
"""

import argparse
import csv
import hashlib
import io
import os
from pathlib import Path, PurePosixPath
import sys

ENV_PATH = Path(__file__).resolve().parents[1] / ".env"
CONTAINER = "raw-data"
PREFIX = "historical/yahoo/etfs/"
VOLUME = "/Volumes/financial_markets/bronze/yahoo_landing"
# Liczba sesji i SHA-256 tekstu CSV z audytu. Przy porównaniu z audytem
# pomijamy BOM UTF-8 i różnice końców linii. Kopiujemy oryginalne bajty.
SNAPSHOT = {
    "CNDX_AS.csv": (2756, "f4dd0ade31471231d3e537eff14835665a1bc3df4f6e078f158b8a093185506f"),
    "EMIM_AS.csv": (2761, "de9d2dbddc02c5226ff8567a38b3bfd232c8c032ec18ee15b9558da4722bb7b9"),
    "ETFBM40TR_WAR.csv": (1780, "79433454590200ba47b37e035e3889a203a1287e8295a7bd56718b7e04ed8bf0"),
    "ETFBW20TR_WAR.csv": (1946, "5c09bd7cf8b8747e0c038ff40bcd59d8a579073e76458eb69f46eee2f2cf8d70"),
    "SXR8_XETRA.csv": (2742, "c88f088f2e6dad910f40226a3a5ae78c8a7fe6bc5665b0b908af5e2a5d150b73"),
}


class CheckError(Exception):
    """Komunikat kontroli, który nie zawiera danych logowania."""


def check_csv(name, content):
    expected_rows, expected_hash = SNAPSHOT[name]
    text = content.decode("utf-8-sig").replace("\r\n", "\n").replace("\r", "\n")
    if hashlib.sha256(text.encode("utf-8")).hexdigest() != expected_hash:
        raise CheckError(f"Plik {name} w Azure różni się od wersji z audytu 6.2. Sprawdź źródło.")
    rows = sum(1 for _ in csv.DictReader(io.StringIO(text)))
    if rows != expected_rows:
        raise CheckError(f"{name} ma {rows} wierszy. Oczekiwano {expected_rows}.")
    return rows


def read_volume(files, path):
    stream = files.download(path).contents
    if stream is None:
        raise CheckError(f"Brak treści pliku {path} przy odczycie z Volume.")
    try:
        return stream.read()
    finally:
        stream.close()


def sync(azure, files, upload=False):
    # Najpierw sprawdź cały zestaw. W razie konfliktu przerwij przed zapisem.
    print(f"Sprawdzam Volume {VOLUME}")
    existing = {PurePosixPath(entry.path).name
                for entry in files.list_directory_contents(VOLUME) if entry.path}
    pending = {}
    total = 0
    for name in SNAPSHOT:
        print(f"Sprawdzam w Azure   {name}", flush=True)
        data = azure.get_file_client(PREFIX + name).download_file().readall()
        total += check_csv(name, data)
        if name in existing:
            if read_volume(files, f"{VOLUME}/{name}") != data:
                raise CheckError(f"Konflikt w Volume dla {name}. Niczego nie nadpisano.")
            print(f"IDENTYCZNY          {name}")
        else:
            pending[name] = data
    print(f"AZURE OK | {len(SNAPSHOT)} plików | {total} wierszy")
    if not upload:
        print(f"TEST | Do wgrania {len(pending)} | Bez zapisu. Użyj --upload, aby skopiować.")
        return

    # Każdy nowy plik odczytaj ponownie i porównaj bajt po bajcie ze źródłem.
    for name, data in pending.items():
        path = f"{VOLUME}/{name}"
        print(f"Kopiuję             {name}", flush=True)
        files.upload(path, io.BytesIO(data), overwrite=False)
        if read_volume(files, path) != data:
            raise CheckError(f"Weryfikacja po zapisie nie powiodła się dla {name}. Sprawdź plik.")
        print(f"WGRANO I SPRAWDZONO {name}")
    print(f"uploaded={len(pending)}, skipped={len(SNAPSHOT) - len(pending)}")
    print(f"VOLUME OK | {len(SNAPSHOT)}/{len(SNAPSHOT)} plików | {total} wierszy")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--upload", action="store_true", help="Skopiuj i zweryfikuj brakujące CSV")
    opts = parser.parse_args()
    try:
        from azure.identity import AzureCliCredential
        from azure.storage.filedatalake import DataLakeServiceClient
        from databricks.sdk import WorkspaceClient
        from dotenv import load_dotenv
        from project_storage import account_url

        # Resolve configuration relative to this script, independent of the working directory.
        load_dotenv(dotenv_path=ENV_PATH)
        if not (os.getenv("DATABRICKS_HOST") and os.getenv("DATABRICKS_TOKEN")):
            raise CheckError(
                "Missing Databricks settings. Set environment variables or the .env file "
                "in the repository root."
            )
        service = DataLakeServiceClient(
            account_url=account_url("dfs"), credential=AzureCliCredential()
        )
        azure = service.get_file_system_client(file_system=CONTAINER)
        sync(azure, WorkspaceClient().files, opts.upload)
        return 0
    except CheckError as error:
        print(f"STOP | {error}", file=sys.stderr)
    except ModuleNotFoundError as error:
        print(f"Brak modułu {error.name}. Użyj interpretera ze środowiska airflow_venv.", file=sys.stderr)
    except Exception as error:
        # Pełne wyjątki SDK mogą zawierać szczegóły połączenia.
        status = getattr(error, "status_code", None)
        code = f" HTTP {status}" if isinstance(status, int) else ""
        print(f"STOP | {type(error).__name__}{code}. Sprawdź ostatnią operację, dostęp do "
              "Volume, sesję Azure CLI i ustawienia Databricks. Nie udostępniaj tokenów.", file=sys.stderr)
    return 1


if __name__ == "__main__":
    sys.exit(main())
