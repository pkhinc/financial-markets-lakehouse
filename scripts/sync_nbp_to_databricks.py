"""Kopiuje dzienne tabele A NBP z kontenera raw-data do wolumenu Unity Catalog."""

import argparse
import re
from contextlib import closing
from io import BytesIO
from pathlib import Path

from azure.identity import AzureCliCredential
from azure.storage.blob import ContainerClient
from databricks.sdk import WorkspaceClient
from databricks.sdk.errors import NotFound, ResourceConflict
from fetch_nbp_fx import CONTAINER
from project_storage import account_url

SOURCE_PREFIX = "api/nbp/fx/table_a/"
DAILY_JSON = re.compile(r"[0-9]{4}-[0-9]{2}-[0-9]{2}\.json")
VOLUME = "/Volumes/financial_markets/bronze/nbp_landing"


def workspace_client() -> WorkspaceClient:
    # Istniejące zmienne środowiskowe mają pierwszeństwo. Przy braku plików
    # .env SDK może użyć zwykłego profilu Databricks skonfigurowanego w WSL.
    config_paths = (
        Path.home() / ".config" / "financial-markets" / "databricks.env",
        Path(__file__).resolve().parents[1] / ".env",
    )
    for path in config_paths:
        if path.is_file():
            from dotenv import load_dotenv

            load_dotenv(path, override=False)
    return WorkspaceClient()


def copy_and_verify(workspace, destination, payload, already_present):
    """Zwraca True po nowym zapisie. W obu przypadkach porównuje zawartość."""
    created = False
    if not already_present:
        try:
            with BytesIO(payload) as stream:
                workspace.files.upload(destination, stream, overwrite=False)
        except ResourceConflict:
            # Drugi run mógł zapisać ten plik po odczytaniu listy.
            # Konflikt uznajemy za rozwiązany dopiero po porównaniu bajtów.
            pass
        else:
            created = True

    contents = workspace.files.download(destination).contents
    if contents is None:
        raise RuntimeError(f"Databricks nie zwrócił zawartości {destination}.")
    with closing(contents):
        if contents.read() != payload:
            raise RuntimeError(f"Pliki w Azure i Databricks mają inną zawartość: {destination}.")
    return created


def sync(verify_existing: bool) -> None:
    workspace = workspace_client()
    try:
        existing = {
            entry.name: entry.file_size
            for entry in workspace.files.list_directory_contents(VOLUME)
            if not entry.is_directory
        }
    except NotFound as error:
        raise RuntimeError(
            f"Brak dostępu do {VOLUME}. Sprawdź workspace i wykonaj w SQL Editor: "
            "CREATE VOLUME IF NOT EXISTS financial_markets.bronze.nbp_landing;"
        ) from error

    found = 0
    uploaded = 0
    with ContainerClient(
        account_url("blob"), CONTAINER, credential=AzureCliCredential()
    ) as container:
        for blob in container.list_blobs(name_starts_with=SOURCE_PREFIX):
            name = blob.name[len(SOURCE_PREFIX) :]
            if not DAILY_JSON.fullmatch(name):
                continue
            found += 1
            destination = f"{VOLUME}/{name}"
            already_present = name in existing
            if already_present and existing[name] is not None and blob.size is not None:
                if existing[name] != blob.size:
                    raise RuntimeError(f"Rozmiar pliku w Databricks różni się od Azure: {name}.")
                if not verify_existing:
                    continue

            payload = container.download_blob(blob.name).readall()
            if copy_and_verify(workspace, destination, payload, already_present):
                uploaded += 1
                print(f"Przesłano i potwierdzono: {name}")
            else:
                print(f"Potwierdzono istniejącą kopię: {name}")

    if not found:
        raise RuntimeError(f"Brak plików RRRR-MM-DD.json w {CONTAINER}/{SOURCE_PREFIX}.")
    print(f"Pliki w Azure: {found} | przesłano: {uploaded} | już obecne: {found - uploaded}")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--verify-existing",
        action="store_true",
        help="Porównaj bajt po bajcie także te pliki, które są już w wolumenie.",
    )
    sync(parser.parse_args().verify_existing)
