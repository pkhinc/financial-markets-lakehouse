"""Pobieranie rzeczywistych dziennych OHLCV pieciu ETF-ow.

Zrodlo: Yahoo Finance przez nieoficjalna biblioteke yfinance.
Do prywatnego uzytku edukacyjnego; sprawdz licencje przed publikacja danych.
Skrypt NIGDY nie uzupelnia brakujacych notowan wartosciami syntetycznymi.

Uruchomienie:
    pip install -r requirements.txt
    python download_etf_history.py
"""
from __future__ import annotations

import csv
import json
import math
import sys
import time
from dataclasses import dataclass
from datetime import date, timedelta
from pathlib import Path

import yfinance as yf


@dataclass(frozen=True)
class ETF:
    yahoo: str
    eodhd: str
    exchange: str
    currency: str
    requested_from: str
    output: str


ETFS = [
    ETF("SXR8.DE", "SXR8.XETRA", "XETRA", "EUR", "2016-01-01", "SXR8_XETRA.csv"),
    ETF("CNDX.AS", "CNDX.AS", "EURONEXT_AMSTERDAM", "EUR", "2016-01-01", "CNDX_AS.csv"),
    ETF("EMIM.AS", "EMIM.AS", "EURONEXT_AMSTERDAM", "EUR", "2016-01-01", "EMIM_AS.csv"),
    # ETFBW20TR zadebiutowal 2019-01-07; ETFBM40TR 2019-09-05.
    ETF("ETFBW20TR.WA", "ETFBW20TR.WAR", "GPW", "PLN", "2019-01-07", "ETFBW20TR_WAR.csv"),
    ETF("ETFBM40TR.WA", "ETFBM40TR.WAR", "GPW", "PLN", "2019-09-05", "ETFBM40TR_WAR.csv"),
]

OUTPUT_DIR = Path("data") / "historical_etfs"
HEADERS = (
    "date", "ticker", "eodhd_ticker", "exchange", "currency", "open", "high",
    "low", "close", "volume", "adj_close", "source"
)


def value(row, col):
    if col not in row:
        return None
    val = row[col]
    try:
        numeric = float(val)
    except (TypeError, ValueError):
        return None
    return numeric if math.isfinite(numeric) else None


def convert(df, etf):
    """Date z indeksu giełdy bez konwersji do UTC (która mogłaby przesunąć sesję)."""
    valid = []
    rejected = 0
    for index, row in df.iterrows():
        opn, close = value(row, "Open"), value(row, "Close")
        if opn is None or close is None or opn <= 0 or close <= 0:
            rejected += 1
            continue
        date_string = index.date().isoformat()
        if date_string < etf.requested_from:
            continue
        valid.append({
            "date": date_string,
            "ticker": etf.yahoo,
            "eodhd_ticker": etf.eodhd,
            "exchange": etf.exchange,
            "currency": etf.currency,
            "open": opn,
            "high": value(row, "High"),
            "low": value(row, "Low"),
            "close": close,
            "volume": value(row, "Volume"),
            "adj_close": value(row, "Adj Close"),
            "source": "yahoo_finance_via_yfinance_unofficial",
        })
    # Nie tworzymy duplikatów, ale rejestrujemy je w raporcie.
    valid.sort(key=lambda r: r["date"])
    duplicates = len(valid) - len({r["date"] for r in valid})
    return valid, rejected, duplicates


def save_csv(path, records):
    with path.open("w", newline="", encoding="utf-8") as handle:
        writer = csv.DictWriter(handle, fieldnames=HEADERS)
        writer.writeheader()
        writer.writerows(records)


def fetch(etf, end):
    # Jeden ticker naraz: unikamy kolumn MultiIndex i automatycznej korekty cen.
    return yf.Ticker(etf.yahoo).history(
        start=etf.requested_from,
        end=end,
        interval="1d",
        auto_adjust=False,
        actions=False,
        timeout=25,
    )


def run():
    OUTPUT_DIR.mkdir(parents=True, exist_ok=True)
    end = (date.today() + timedelta(days=1)).isoformat()  # koniec jest wylaczny
    result = []

    for etf in ETFS:
        print(f"\n[{etf.yahoo}] Pobieram {etf.requested_from} - dzisiaj...")
        try:
            df = fetch(etf, end)
            if df is None or df.empty:
                raise ValueError("Zrodlo nie zwrocilo dziennych notowan")
            rows, rejected, duplicates = convert(df, etf)
            if not rows:
                raise ValueError("Brak poprawnych rekordow zawierajacych open i close")
            # Nie maskujemy konfliktu duplikatami jednej daty.
            if duplicates:
                raise ValueError(f"Zdublowane sesje: {duplicates}")

            earliest = rows[0]["date"]
            latest = rows[-1]["date"]
            first_expected = date.fromisoformat(etf.requested_from)
            actual_start = date.fromisoformat(earliest)
            latest_date = date.fromisoformat(latest)
            flags = []
            if actual_start > first_expected + timedelta(days=60):
                flags.append("historia_zaczyna_sie_pozniej_niz_oczekiwano")
            if (date.today() - latest_date).days > 14:
                flags.append("brak_najnowszych_notowan")
            if rejected:
                flags.append(f"odrzucone_rekordy_bez_open_lub_close={rejected}")
            if len(rows) < 100:
                flags.append("mniej_niz_100_sesji")
            status = "OK" if not flags else "PARTIAL"

            target = OUTPUT_DIR / etf.output
            save_csv(target, rows)
            r = {
                "symbol": etf.yahoo, "eodhd_symbol": etf.eodhd,
                "status": status, "rows": len(rows), "requested_from": etf.requested_from,
                "first_date": earliest, "last_date": latest,
                "rejected_rows": rejected, "notes": "; ".join(flags),
                "file": str(target),
                "source_url": f"https://finance.yahoo.com/quote/{etf.yahoo}/history/",
            }
            print(f"  {status}: {len(rows)} sesji, {earliest} -> {latest}; {target}")
            if flags:
                print("  UWAGA:", "; ".join(flags))
        except Exception as exc:
            r = {
                "symbol": etf.yahoo, "eodhd_symbol": etf.eodhd,
                "status": "ERROR", "rows": 0, "requested_from": etf.requested_from,
                "first_date": "", "last_date": "", "rejected_rows": "",
                "notes": str(exc), "file": "",
                "source_url": f"https://finance.yahoo.com/quote/{etf.yahoo}/history/",
            }
            print("  ERROR:", exc)
        result.append(r)
        time.sleep(1)  # niewielka przerwa; bez obchodzenia blokad

    with (OUTPUT_DIR / "download_report.csv").open("w", newline="", encoding="utf-8") as fp:
        writer = csv.DictWriter(fp, fieldnames=result[0].keys())
        writer.writeheader()
        writer.writerows(result)
    (OUTPUT_DIR / "download_report.json").write_text(
        json.dumps(result, indent=2, ensure_ascii=False), encoding="utf-8"
    )

    success = sum(r["status"] != "ERROR" for r in result)
    print(f"\nPobrano {success}/5 plikow CSV. Raport: {OUTPUT_DIR / 'download_report.csv'}")
    if success < 5:
        print("Nie generujemy brakujacych danych. Zobacz szczegoly w raporcie.")
    elif any(r["status"] == "PARTIAL" for r in result):
        print("UWAGA: Co najmniej jeden zakres historii wymaga weryfikacji.")
    return 0 if success == 5 else 1


if __name__ == "__main__":
    sys.exit(run())
