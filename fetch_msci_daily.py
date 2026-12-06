"""Keep dated MSCI USD price index closes in a repository CSV.

Run after the prior US session has ended. Yahoo may return a current or
weekend quote as a daily bar, so only bars through the KST prior date count.
"""

import argparse
import csv
import datetime as dt
import json
import math
import os
from pathlib import Path


SERIES = {
    "MXWD": "^892400-USD-STRD",  # MSCI ACWI, USD price return
    "MXWO": "^990100-USD-STRD",  # MSCI World, USD price return
    "MXEF": "^891800-USD-STRD",  # MSCI EM, USD price return
}
FIELDS = ("date", "index_id", "symbol", "close")
KST = dt.timezone(dt.timedelta(hours=9))


def daily_rows(history, index_id, symbol, cutoff):
    """Read unadjusted Close bars, rejecting invalid and undated values."""
    if history is None or "Close" not in history:
        return []
    found = {}
    for stamp, value in history["Close"].items():
        day = stamp.date() if hasattr(stamp, "date") else dt.date.fromisoformat(str(stamp)[:10])
        if day > cutoff or day.weekday() >= 5:
            continue
        try:
            close = float(value)
        except (TypeError, ValueError):
            continue
        if not math.isfinite(close) or close <= 0:
            continue
        key = day.isoformat()
        if key in found:
            raise ValueError(f"{symbol}: duplicate daily bar {key}")
        found[key] = {"date": key, "index_id": index_id, "symbol": symbol,
                      "close": f"{close:.2f}"}
    return [found[key] for key in sorted(found)]


def existing_rows(path):
    if not path.exists():
        return {}
    with path.open(newline="", encoding="utf-8") as handle:
        reader = csv.DictReader(handle)
        if tuple(reader.fieldnames or ()) != FIELDS:
            raise ValueError(f"Unexpected CSV columns in {path}")
        return {(row["date"], row["index_id"]): row for row in reader}


def atomic_write(path, content):
    path.parent.mkdir(parents=True, exist_ok=True)
    temporary = path.with_name(path.name + ".tmp")
    temporary.write_text(content, encoding="utf-8")
    os.replace(temporary, path)


def run(cutoff, output, status_path, history_fn):
    records = existing_rows(output)
    statuses = {}
    start = (cutoff - dt.timedelta(days=100)).isoformat()
    # Fetch beyond the boundary; filter the returned bars locally.
    end = (cutoff + dt.timedelta(days=3)).isoformat()
    for index_id, symbol in SERIES.items():
        try:
            history = history_fn(symbol, start, end)
            rows = daily_rows(history, index_id, symbol, cutoff)
            for row in rows:
                records[(row["date"], index_id)] = row
            statuses[index_id] = {"symbol": symbol, "state": "available" if rows else "missing",
                                  "fetched_rows": len(rows),
                                  "latest_date": rows[-1]["date"] if rows else None}
        except Exception as exc:
            statuses[index_id] = {"symbol": symbol, "state": "error",
                                  "fetched_rows": 0, "latest_date": None,
                                  "error": f"{type(exc).__name__}: {exc}"[:200]}
        if statuses[index_id]["state"] != "available":
            print(f"::warning::{index_id} ({symbol}) daily history {statuses[index_id]['state']}")

    output.parent.mkdir(parents=True, exist_ok=True)
    temporary = output.with_name(output.name + ".tmp")
    with temporary.open("w", newline="", encoding="utf-8") as handle:
        writer = csv.DictWriter(handle, fieldnames=FIELDS, lineterminator="\n")
        writer.writeheader()
        writer.writerows(records[key] for key in sorted(records))
    os.replace(temporary, output)
    status = {"cutoff": cutoff.isoformat(), "source": "Yahoo Finance via yfinance",
              "series": statuses}
    atomic_write(status_path, json.dumps(status, ensure_ascii=False, indent=2) + "\n")
    print(json.dumps(status, ensure_ascii=False))
    return status


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--out", type=Path, default=Path("data/msci_daily.csv"))
    parser.add_argument("--status", type=Path, default=Path("data/msci_status.json"))
    parser.add_argument("--cutoff", type=dt.date.fromisoformat,
                        default=dt.datetime.now(KST).date() - dt.timedelta(days=1))
    args = parser.parse_args()
    import yfinance as yf

    def history_fn(symbol, start, end):
        return yf.Ticker(symbol).history(start=start, end=end, interval="1d",
                                         auto_adjust=False, actions=False)

    run(args.cutoff, args.out, args.status, history_fn)


if __name__ == "__main__":
    main()

