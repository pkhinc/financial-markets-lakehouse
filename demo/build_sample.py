"""Optional maintainer tool. Train on synthetic candles and replace only the JSON in index.html."""
from datetime import date, timedelta
import json
import math
import os
import random

os.environ.setdefault("OMP_NUM_THREADS", "1")
os.environ.setdefault("LOKY_MAX_CPU_COUNT", "1")

import sklearn
from sklearn.ensemble import HistGradientBoostingRegressor
from threadpoolctl import threadpool_limits

from run_demo import HTML, START, END, NAMES, SYMBOLS, features, run

AS_OF = "2026-12-23"
TRAIN_END = "2026-10-30"
FUNDS = {
    "CNDX.AS": ("XAMS", "Amsterdam", "EUR", 1160.0),
    "EMIM.AS": ("XAMS", "Amsterdam", "EUR", 41.0),
    "ETFBM40TR.WAR": ("XWAR", "Warsaw", "PLN", 166.0),
    "ETFBW20TR.WAR": ("XWAR", "Warsaw", "PLN", 77.0),
    "SXR8.XETRA": ("XETR", "Xetra", "EUR", 638.0),
}
# Fixed 2026 example from notebook 14. Do not apply to other years.
CLOSED = {
    "XAMS": "01-01 04-03 04-06 05-01 12-25",
    "XETR": "01-01 04-03 04-06 05-01 12-24 12-25 12-31",
    "XWAR": "01-01 01-06 04-03 04-06 05-01 06-04 11-11 12-24 12-25 12-31",
}


def sessions(market):
    days = [date(2026, 1, 1) + timedelta(days=n) for n in range(365)]
    return [d.isoformat() for d in days
            if d.weekday() < 5 and d.strftime("%m-%d") not in CLOSED[market].split()]


def simulate(symbol, initial, days, seed):
    """Fictitious OHLCV data. Past returns influence the next gap in this toy market."""
    rng = random.Random(seed)
    rows = []
    close, change = initial, 0
    for i, day in enumerate(days):
        gap = 0.00015 + 0.36*change + rng.gauss(0, 0.0038)
        opening = round(close * (1+gap), 3)
        change = rng.gauss(0.00028, 0.0065) + 0.0015*math.sin(i/8 + seed)
        close = round(opening * (1+change), 3)
        high = round(max(opening, close)*(1+rng.uniform(0.001, 0.007)), 3)
        low = round(min(opening, close)*(1-rng.uniform(0.001, 0.007)), 3)
        volume = int(rng.uniform(32000, 115000)*(1+12*abs(change)))
        rows.append(dict(symbol=symbol, date=day, open=opening, high=high, low=low,
                         close=close, volume=volume, snapshot=day+"T20:30:00Z"))
    return rows


def export_numeric_trees(fit):
    # This optional exporter targets the exact sklearn version below.
    # Both readers handle numeric splits with complete, finite inputs only.
    trees = []
    for (predictor,) in fit._predictors:
        nodes = []
        for n in predictor.nodes:
            if n["is_categorical"]:
                raise ValueError("This demo only supports numeric splits.")
            if n["is_leaf"]:
                nodes.append([float(n["value"])])
            else:
                nodes.append([int(n["feature_idx"]), float(n["num_threshold"]),
                              int(n["left"]), int(n["right"])])
        trees.append(nodes)
    return dict(features=NAMES, intercept=float(fit._baseline_prediction[0, 0]), trees=trees)


def build():
    if sklearn.__version__ != "1.8.0":
        raise RuntimeError("The optional sample builder requires scikit-learn 1.8.0.")
    train, labels, check, raw, calendar, funds = [], [], [], [], {}, {}
    for symbol in SYMBOLS:
        mic, market, currency, initial = FUNDS[symbol]
        days = sessions(mic)
        end = days.index(AS_OF)
        rows = simulate(symbol, initial, days[:end+1], 904 + SYMBOLS.index(symbol))
        for i in range(20, len(rows)-1):
            if rows[i+1]["date"] <= TRAIN_END:
                train.append(features(rows[i-20:i+1]))
                labels.append(10000*(rows[i+1]["open"]/rows[i]["close"]-1))
        calendar[mic] = days[end-50:end+2]
        funds[symbol] = dict(mic=mic, market=market, currency=currency)
        sample = rows[-51:]
        raw.extend(sample)
        for i in range(20, len(sample)):
            check.append(features(sample[i-20:i+1]))
        # One older version of the latest candle per fund. Shuffling tests ordering.
        raw.append(dict(sample[-1], snapshot=AS_OF+"T18:30:00Z", volume=5000))
        if symbol == "EMIM.AS":
            raw.append(dict(sample[-2], volume=-1, snapshot=sample[-2]["date"]+"T21:00:00Z"))
        if symbol == "SXR8.XETRA":
            raw.append(dict(sample[-2], high=0, snapshot=sample[-2]["date"]+"T21:00:00Z"))
    random.Random(42).shuffle(raw)
    model = HistGradientBoostingRegressor(loss="absolute_error", max_iter=110,
        learning_rate=0.05, max_leaf_nodes=9, min_samples_leaf=55, l2_regularization=2.0,
        early_stopping=False, random_state=42)
    with threadpool_limits(limits=1):
        model.fit(train, labels)
        expected = model.predict(check)
    data = dict(asOf=AS_OF, trainedThrough=TRAIN_END, trainingRows=len(train),
                synthetic=True, funds=funds, calendar=calendar, rows=raw,
                model=export_numeric_trees(model))
    silver, counts, forecasts, history = run(data)
    scores = [p for s in SYMBOLS for p in history+forecasts if p["symbol"] == s]
    if len(scores) != len(expected) or not all(
        abs(r["change_pct"] - value/100) < 0.000001 for r, value in zip(scores, expected)
    ):
        raise ValueError("Tree export disagrees with scikit-learn.")
    print("Validated", len(scores), "predictions against scikit-learn.", counts)
    return data


def main():
    data = build()
    text = HTML.read_text(encoding="utf-8")
    before, rest = text.split(START)
    _, after = rest.split(END, 1)
    payload = json.dumps(data, ensure_ascii=True, separators=(",", ":"), allow_nan=False)
    if "<" in payload:
        raise ValueError("Unexpected markup in sample.")
    HTML.write_text(before + START + payload + END + after, encoding="utf-8", newline="\n")


if __name__ == "__main__":
    main()
