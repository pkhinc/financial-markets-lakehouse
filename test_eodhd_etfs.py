"""Test darmowego EODHD dla pięciu ETF-ów; zapis dostępnych danych do CSV.

Uruchomienie (PowerShell):
  python -m pip install requests
  $env:EODHD_API_KEY = "TWOJ_KLUCZ"
  python test_eodhd_etfs.py
"""

import csv
import os
from datetime import date, datetime, timezone
from pathlib import Path

import requests

TICKERS = [
    "SXR8.XETRA",      # S&P 500, XETRA, EUR
    "CNDX.AS",         # Nasdaq-100, Amsterdam, EUR
    "EMIM.AS",         # EM IMI, Amsterdam, EUR
    "ETFBW20TR.WAR",   # WIG20TR, Warsaw, PLN
    "ETFBM40TR.WAR",   # mWIG40TR, Warsaw, PLN
]

OUTPUT_DIR = Path("data") / "eodhd_test"
DATE_FROM = "2015-01-01"   # sprawdzamy też ograniczenie historii w planie Free
DATE_TO = date.today().isoformat()


def run():
    api_key = os.getenv("EODHD_API_KEY", "").strip()
    if not api_key:
        raise SystemExit("Brak EODHD_API_KEY. Ustaw zmienna srodowiskowa w PowerShell.")

    OUTPUT_DIR.mkdir(parents=True, exist_ok=True)
    session = requests.Session()
    session.headers.update({"User-Agent": "Educational-Market-Data-Research/1.0"})
    captured = datetime.now(timezone.utc).isoformat()
    successes = 0

    # Bezplatny odczyt aktualnego limitu konta (0 API calls).
    try:
        usage = session.get(
            "https://eodhd.com/api/user",
            params={"api_token": api_key, "fmt": "json"},
            timeout=30,
        )
        if usage.status_code == 200:
            info = usage.json()
            if isinstance(info, dict):
                print("Limity konta (EODHD):")
                print("  Dzienny limit:", info.get("dailyRateLimit", "brak pola"))
                print("  Wykorzystano:", info.get("apiRequests", "brak pola"))
                print("  Bonus / dodatkowe:", info.get("extraLimit", "brak pola"))
        else:
            print("Nie udalo sie sprawdzic limitow konta; HTTP", usage.status_code)
    except (requests.RequestException, ValueError):
        print("Nie udalo sie sprawdzic limitow konta.")

    for symbol in TICKERS:
        print(f"\n[{symbol}] Testuje API...")
        try:
            response = session.get(
                f"https://eodhd.com/api/eod/{symbol}",
                params={
                    "api_token": api_key,
                    "from": DATE_FROM,
                    "to": DATE_TO,
                    "period": "d",
                    "order": "a",
                    "fmt": "json",
                },
                timeout=30,
            )
        except requests.RequestException as exc:
            # Nie drukujemy URL-a z zapytania, gdyz zawiera token API.
            print(f"BLAD POLACZENIA: {type(exc).__name__}")
            continue

        if response.status_code != 200:
            message = {
                401: "Nieprawidlowy/brak tokenu.",
                402: "Wyczerpany limit API.",
                403: "Brak uprawnien (mozliwe ograniczenie planu).",
                404: "Brak instrumentu o tym symbolu.",
                429: "Zbyt wiele zapytan w krotkim czasie.",
            }.get(response.status_code, "Odpowiedz niepoprawna; sprawdz panel EODHD.")
            print(f"NIEUDANE: HTTP {response.status_code}. {message}")
            continue

        try:
            records = response.json()
        except ValueError:
            print("NIEUDANE: Odpowiedz nie jest prawidlowym JSON.")
            continue

        if not isinstance(records, list) or not records:
            print("BRAK DANYCH: odpowiedz pusta lub informacja zamiast listy notowan.")
            if isinstance(records, dict):
                print("Szczegoly:", str(records.get("message") or records.get("error") or records)[:200])
            continue

        records = [r for r in records if isinstance(r, dict) and r.get("date") and r.get("close") is not None]
        if not records:
            print("BRAK DANYCH: brak rekordow z date i close.")
            continue

        records.sort(key=lambda r: r["date"])
        base = ["date", "open", "high", "low", "close", "adjusted_close", "volume"]
        other = sorted({k for row in records for k in row} - set(base))
        columns = [k for k in base if any(k in row for row in records)] + other
        columns += ["source_symbol", "downloaded_at_utc"]

        dest = OUTPUT_DIR / f"{symbol.replace('.', '_')}.csv"
        with dest.open("w", newline="", encoding="utf-8") as file:
            writer = csv.DictWriter(file, fieldnames=columns, extrasaction="ignore")
            writer.writeheader()
            for record in records:
                writer.writerow({**record, "source_symbol": symbol, "downloaded_at_utc": captured})

        successes += 1
        print(f"OK: {len(records)} rekordow; od {records[0]['date']} do {records[-1]['date']}")
        print(f"Zapisano: {dest}")

    print(f"\nPODSUMOWANIE: {successes}/{len(TICKERS)} instrumentow zwrocilo dane.")
    print("UWAGA: udany odczyt nie gwarantuje kompletnej wieloletniej historii ani praw do publicznej redystrybucji.")


if __name__ == "__main__":
    run()
