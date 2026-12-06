import csv
import datetime as dt
import json
import tempfile
import unittest
from pathlib import Path

from fetch_msci_daily import SERIES, run


class FakeSeries:
    def __init__(self, pairs):
        self.pairs = pairs

    def items(self):
        return iter(self.pairs)


class MsciDailyTests(unittest.TestCase):
    def test_filters_weekend_future_and_missing_then_upserts(self):
        cutoff = dt.date(2026, 12, 4)
        pairs = [(dt.datetime(2026, 12, 3), 1091.75),
                 (dt.datetime(2026, 12, 4), 1078.050048828125),
                 (dt.datetime(2026, 12, 6), 1078.050048828125),
                 (dt.datetime(2026, 12, 2), None)]
        with tempfile.TemporaryDirectory() as folder:
            output = Path(folder) / "msci_daily.csv"
            status = Path(folder) / "msci_status.json"

            def history(symbol, start, end):
                if symbol == SERIES["MXEF"]:
                    return {"Close": FakeSeries([])}
                return {"Close": FakeSeries(pairs)}

            run(cutoff, output, status, history)
            run(cutoff, output, status, history)
            with output.open(newline="", encoding="utf-8") as handle:
                rows = list(csv.DictReader(handle))
            self.assertEqual(len(rows), 4)
            self.assertEqual({r["date"] for r in rows}, {"2026-12-03", "2026-12-04"})
            self.assertEqual({r["close"] for r in rows if r["date"] == "2026-12-04"}, {"1078.05"})
            result = json.loads(status.read_text(encoding="utf-8"))
            self.assertEqual(result["series"]["MXEF"]["state"], "missing")

    def test_duplicate_date_is_reported_without_inventing_value(self):
        with tempfile.TemporaryDirectory() as folder:
            output = Path(folder) / "msci_daily.csv"
            status = Path(folder) / "msci_status.json"
            stamp = dt.datetime(2026, 12, 4)
            def history(symbol, start, end):
                return {"Close": FakeSeries([(stamp, 100), (stamp, 101)])}
            result = run(dt.date(2026, 12, 4), output, status, history)
            self.assertTrue(all(x["state"] == "error" for x in result["series"].values()))
            with output.open(newline="", encoding="utf-8") as handle:
                self.assertEqual(len(list(csv.DictReader(handle))), 0)


if __name__ == "__main__":
    unittest.main()

