"""Run the offline ETF example using Python's standard library. No service is contacted."""
import argparse
import csv
from datetime import date
import json
import math
from pathlib import Path
from statistics import stdev

HERE = Path(__file__).resolve().parent
HTML = HERE / "index.html"
START = '<script id="sample" type="application/json">'
END = '</script>'
NAMES = [
    "intraday_return_t", "range_rel_t", "return_1_t", "return_5_t", "overnight_gap_t",
    "volatility_5", "volatility_10", "volatility_20", "close_vs_sma_20", "rsi_cutler_14",
    "stoch_k_14", "return_2_t", "close_vs_sma_5", "close_vs_sma_10", "close_location",
    "log_relative_volume", "log_volume_change", "day_tue", "day_wed", "day_thu", "day_fri",
    "month_sin", "month_cos", "etf_EMIM_AS", "etf_ETFBM40TR_WAR", "etf_ETFBW20TR_WAR",
    "etf_SXR8_XETRA",
]
SYMBOLS = ["CNDX.AS", "EMIM.AS", "ETFBM40TR.WAR", "ETFBW20TR.WAR", "SXR8.XETRA"]


def load_sample(path=HTML):
    text = path.read_text(encoding="utf-8")
    if text.count(START) != 1:
        raise ValueError("Keep index.html and run_demo.py together in the demo folder.")
    return json.loads(text.split(START, 1)[1].split(END, 1)[0])


def validate(row):
    o, h, low, c, volume = (row[k] for k in ("open", "high", "low", "close", "volume"))
    if not all(math.isfinite(x) for x in [o, h, low, c, volume]):
        return "Invalid value"
    if volume < 0:
        return "Invalid volume"
    if not (0 < low <= min(o, c) <= max(o, c) <= h):
        return "Invalid range"
    return "Kept"


def clean(rows):
    """Select the most recent valid observation per ETF and session."""
    chosen = {}
    counts = {}
    for row in rows:
        status = validate(row)
        counts[status] = counts.get(status, 0) + 1
        if status != "Kept":
            continue
        key = (row["symbol"], row["date"])
        if key in chosen:
            counts["Older copy"] = counts.get("Older copy", 0) + 1
            if row["snapshot"] <= chosen[key]["snapshot"]:
                continue
        chosen[key] = row
    counts["Kept"] = len(chosen)
    return [chosen[k] for k in sorted(chosen)], counts


def features(window):
    """Same 27 ordered inputs as make_X in notebooks 11 and 14."""
    if len(window) != 21:
        raise ValueError("A forecast needs 21 complete sessions.")
    row = window[-1]
    c = [x["close"] for x in window]
    v = [x["volume"] for x in window]
    high, low, opening = row["high"], row["low"], row["open"]
    delta = [curr-prev for curr, prev in zip(c[1:], c)]
    returns = [change / prev for change, prev in zip(delta, c)]
    gains = sum(max(0, x) for x in delta[-14:])
    movement = sum(abs(x) for x in delta[-14:])
    low14 = min(x["low"] for x in window[-14:])
    high14 = max(x["high"] for x in window[-14:])
    if min(movement, high14-low14, sum(v[:-1])) <= 0:
        raise ValueError("Insufficient variation or volume.")
    session = date.fromisoformat(row["date"])
    angle = 2 * math.pi * (session.month-1) / 12
    x = [
        (c[-1]-opening) / opening, (high-low) / opening, returns[-1],
        (c[-1]-c[-6]) / c[-6], (opening-c[-2]) / c[-2],
        stdev(returns[-5:]), stdev(returns[-10:]), stdev(returns),
        c[-1] / (sum(c[-20:])/20)-1, 100*gains/movement, 100*(c[-1]-low14)/(high14-low14),
        c[-1] / c[-3]-1, c[-1] / (sum(c[-5:])/5)-1, c[-1] / (sum(c[-10:])/10)-1,
        (2*c[-1]-high-low)/(high-low) if high > low else 0,
        math.log1p(v[-1]/(sum(v[:-1])/20)), math.log1p(v[-1])-math.log1p(v[-2]),
        *[float(session.weekday() == day) for day in range(1, 5)],
        math.sin(angle), math.cos(angle), *[float(row["symbol"] == s) for s in SYMBOLS[1:]]
    ]
    if len(x) != 27 or not all(math.isfinite(y) for y in x):
        raise ValueError("Invalid input features.")
    return x


def predict(model, x):
    """Walk numeric trees exported as plain JSON. A one-item node is a leaf."""
    gap = model["intercept"]
    for tree in model["trees"]:
        node = tree[0]
        while len(node) != 1:
            f, threshold, left, right = node
            node = tree[left if x[f] <= threshold else right]
        gap += node[0]
    return gap


def run(sample):
    if sample["model"]["features"] != NAMES:
        raise ValueError("Feature definitions do not match this demo model.")
    silver, counts = clean(sample["rows"])
    forecasts, history = [], []
    for symbol in SYMBOLS:
        info = sample["funds"][symbol]
        days = sample["calendar"][info["mic"]]
        rows = [r for r in silver if r["symbol"] == symbol]
        if [r["date"] for r in rows] != days[:-1] or len(rows) < 21:
            raise ValueError("Missing or unexpected sessions for " + symbol)
        if days[-2] != sample["asOf"] or sample["trainedThrough"] >= days[20]:
            raise ValueError("Check the demo date or the training boundary.")
        for i in range(20, len(rows)):
            x = features(rows[i-20:i+1])
            gap = predict(sample["model"], x)
            close = rows[i]["close"]
            price = close * (1 + gap/10000)
            record = dict(symbol=symbol, currency=info["currency"], as_of_date=days[i],
                          open_date=days[i+1], previous_close=close,
                          forecast_open=round(price, 6), change_pct=round(gap/100, 6))
            if i+1 == len(rows):
                forecasts.append(record)
            else:
                actual = rows[i+1]["open"]
                history.append(dict(**record, actual_open=actual,
                                    model_error_pct=round(100*abs(price-actual)/actual, 6),
                                    baseline_error_pct=round(100*abs(close-actual)/actual, 6)))
    return silver, counts, forecasts, history


def save_table(directory, name, rows):
    with (directory/name).open("w", newline="", encoding="utf-8") as handle:
        writer = csv.DictWriter(handle, fieldnames=list(rows[0]))
        writer.writeheader()
        writer.writerows(rows)


def output_tables(sample, silver, forecasts, history):
    """Match the four unfiltered exports in the browser, including row order."""
    chosen = {(r["symbol"], r["date"]): r for r in silver}
    bronze = []
    for row in sample["rows"]:
        status = validate(row)
        if status == "Kept" and chosen[(row["symbol"], row["date"])] is not row:
            status = "Older copy"
        bronze.append(dict(row, quality=status))
    tables = {"bronze.csv": bronze, "silver.csv": silver, "forecasts.csv": forecasts,
              "backtest.csv": history}
    for key, order in [("bronze.csv", "snapshot"), ("silver.csv", "date"),
                       ("backtest.csv", "open_date")]:
        rows = sorted(tables[key], key=lambda r: r["symbol"])
        tables[key] = sorted(rows, key=lambda r: r[order], reverse=True)
    return tables


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--out", type=Path, default=HERE / "output",
                        help="Folder for the four generated CSV files.")
    directory = parser.parse_args().out
    sample = load_sample()
    silver, _, forecasts, history = run(sample)
    directory.mkdir(parents=True, exist_ok=True)
    for name, rows in output_tables(sample, silver, forecasts, history).items():
        save_table(directory, name, rows)
    print("Financial Markets Lakehouse | Synthetic data | Offline demo")
    print(f"{len(sample['rows'])} raw rows -> {len(silver)} clean rows -> {len(forecasts)} forecasts")
    print(f"{'ETF':<15} {'Next session':<15} {'Close':>10} {'Forecast':>12}   Currency")
    for row in forecasts:
        print(f"{row['symbol']:<15} {row['open_date']:<15} {row['previous_close']:>10.2f} "
              f"{row['forecast_open']:>12.2f}   {row['currency']}")
    print(f"Backtest on {len(history)} synthetic openings")
    for key in ["model_error_pct", "baseline_error_pct"]:
        print(f"{key} = {sum(x[key] for x in history)/len(history):.4f}%")
    print("CSV files saved in", directory.resolve())


if __name__ == "__main__":
    main()
