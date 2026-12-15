"""Kursy średnie USD/PLN i EUR/PLN z NBP. Opcja --upload zapisuje tabelę źródłową w ADLS."""

from __future__ import annotations

import argparse
import json
from datetime import date
from decimal import Decimal
from urllib.error import HTTPError
from urllib.request import Request, urlopen

TABLE_URL = "https://api.nbp.pl/api/exchangerates/tables/a/"
CURRENCIES = ("USD", "EUR")
CONTAINER = "raw-data"


def fetch_table(day: date | None) -> bytes | None:
    url = TABLE_URL if day is None else f"{TABLE_URL}{day.isoformat()}/"
    request = Request(url, headers={"Accept": "application/json"})
    try:
        with urlopen(request, timeout=30) as response:
            return response.read()
    except HTTPError as error:
        if day is not None and error.code == 404:
            return None
        raise


def show_rates(raw: bytes, requested_day: date | None) -> date:
    tables = json.loads(raw, parse_float=Decimal)
    if len(tables) != 1 or tables[0]["table"] != "A":
        raise ValueError("Oczekiwano jednej tabeli A z NBP.")
    table = tables[0]
    publication_day = date.fromisoformat(table["effectiveDate"])
    if requested_day is not None and publication_day != requested_day:
        raise ValueError(f"NBP zwrócił dane z {publication_day} dla zapytania o {requested_day}.")

    for code in CURRENCIES:
        matches = [row["mid"] for row in table["rates"] if row["code"] == code]
        if len(matches) != 1:
            raise ValueError(f"Oczekiwano jednego kursu {code} w tabeli {table['no']}.")
        mid = Decimal(matches[0])
        if not mid.is_finite() or mid <= 0:
            raise ValueError(f"Niepoprawny kurs {code} w tabeli {table['no']}.")
        print(f"{publication_day} | {table['no']} | {code}/PLN | {mid:.4f}")
    return publication_day


def upload_table(raw: bytes, publication_day: date) -> None:
    # Podgląd kursów działa także bez instalowania pakietów Azure.
    from azure.core.exceptions import ResourceExistsError
    from azure.identity import AzureCliCredential
    from azure.storage.blob import BlobClient, ContentSettings
    from project_storage import account_url

    blob_name = f"api/nbp/fx/table_a/{publication_day.isoformat()}.json"
    with BlobClient(
        account_url=account_url("blob"),
        container_name=CONTAINER,
        blob_name=blob_name,
        credential=AzureCliCredential(),
    ) as blob:
        try:
            blob.upload_blob(
                raw,
                overwrite=False,
                content_settings=ContentSettings(content_type="application/json"),
            )
        except ResourceExistsError:
            saved = blob.download_blob().readall()
            if json.loads(saved, parse_float=Decimal) != json.loads(raw, parse_float=Decimal):
                raise ValueError(f"Istniejący plik różni się od odpowiedzi NBP: {blob_name}.")
            print(f"Tabela była już zapisana: {CONTAINER}/{blob_name}")
        else:
            print(f"Zapisano: {CONTAINER}/{blob_name}")


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--date",
        type=date.fromisoformat,
        metavar="RRRR-MM-DD",
        help="Data publikacji. Domyślnie pobiera ostatnią dostępną tabelę.",
    )
    parser.add_argument("--upload", action="store_true", help="Zapisz oryginalny JSON w Azure.")
    args = parser.parse_args()

    raw = fetch_table(args.date)
    if raw is None:
        print(f"{args.date} | NBP nie udostępnia tabeli A za ten dzień (HTTP 404).")
        return 99  # BashOperator oznacza zadanie jako skipped.
    publication_day = show_rates(raw, args.date)
    if args.upload:
        upload_table(raw, publication_day)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
