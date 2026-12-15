import argparse
import os
from datetime import UTC, date, datetime, timedelta
from pathlib import Path

import requests
from dotenv import load_dotenv


def fetch_eodhd(symbol: str, filename: str, start_date: date, end_date: date):
    # 1. API configuration
    load_dotenv(Path(__file__).resolve().parents[1] / ".env")

    api_token = os.getenv("EODHD_API_TOKEN")

    if not api_token:
        raise ValueError("Missing EODHD_API_TOKEN")

    api_url = f"https://eodhd.com/api/eod/{symbol}"

    # 2. Request parameters
    params = {
        "api_token": api_token,
        "from": start_date.isoformat(),
        "to": end_date.isoformat(),
        "period": "d",
        "fmt": "json",
    }

    try:
        response = requests.get(api_url, params=params, timeout=30)
        response.raise_for_status()

    except requests.exceptions.RequestException:
        raise RuntimeError(f"EODHD request failed for {symbol}") from None

    # 3. Validate response
    data = response.json()

    if not isinstance(data, list) or not data:
        raise ValueError(f"No valid EODHD data for {symbol}")

    # 4. Generate unique filename
    timestamp = datetime.now(UTC).strftime("%Y%m%dT%H%M%S%fZ")

    timestamped_filename = f"{Path(filename).stem}_{timestamp}{Path(filename).suffix}"

    output_path = (
        Path(__file__).resolve().parents[1] / "data" / "api" / "eodhd" / timestamped_filename
    )

    output_path.parent.mkdir(parents=True, exist_ok=True)

    # 5. Save JSON file
    with output_path.open("xb") as file:
        file.write(response.content)

    print(f"{symbol}: downloaded {len(data)} records from {start_date} to {end_date}")


if __name__ == "__main__":
    parser = argparse.ArgumentParser()

    parser.add_argument("--from-date", type=date.fromisoformat, default=None)

    parser.add_argument("--to-date", type=date.fromisoformat, default=None)

    args = parser.parse_args()

    today = datetime.now(UTC).date()

    start_date = args.from_date or (today - timedelta(days=7))

    end_date = args.to_date or today

    if start_date > end_date:
        raise ValueError("Start date cannot be after end date")

    etfs = {
        "SXR8.XETRA": "SXR8_XETRA.json",
        "CNDX.AS": "CNDX_AS.json",
        "EMIM.AS": "EMIM_AS.json",
        "ETFBW20TR.WAR": "ETFBW20TR_WAR.json",
        "ETFBM40TR.WAR": "ETFBM40TR_WAR.json",
    }

    for symbol, filename in etfs.items():
        fetch_eodhd(symbol, filename, start_date, end_date)
