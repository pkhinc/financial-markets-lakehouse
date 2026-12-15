"""Count observations and unique trading dates in EODHD snapshots without printing prices."""

import argparse
import json
import re
from collections import Counter
from datetime import date
from pathlib import Path

SNAPSHOT = re.compile(r"(?P<symbol>[A-Za-z0-9_]+)_[0-9]{8}T[0-9]{12}Z\.json")
DEFAULT_DIR = Path(__file__).resolve().parents[1] / "data" / "api" / "eodhd"


def audit(directory: Path):
    counts, dates = Counter(), Counter()
    for path in sorted(directory.glob("*.json")):
        match = SNAPSHOT.fullmatch(path.name)
        if not match or not path.is_file():
            continue
        symbol = match["symbol"].replace("_", ".")
        with path.open(encoding="utf-8-sig") as src:
            rows = json.load(src)
        if not isinstance(rows, list) or not rows:
            raise ValueError(f"{path.name} must contain a nonempty array")
        counts[symbol] += 1
        for row in rows:
            dates[symbol, date.fromisoformat(row["date"])] += 1
    if not counts:
        raise ValueError(f"No timestamped ETF snapshots found in {directory}")
    return counts, dates


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("directory", nargs="?", type=Path, default=DEFAULT_DIR)
    counts, dates = audit(parser.parse_args().directory)
    print("symbol,files,rows,unique_dates,first_date,last_date")
    for symbol in sorted(counts):
        sessions = {d: n for (s, d), n in dates.items() if s == symbol}
        print(
            symbol,
            counts[symbol],
            sum(sessions.values()),
            len(sessions),
            min(sessions),
            max(sessions),
            sep=",",
        )


if __name__ == "__main__":
    main()
