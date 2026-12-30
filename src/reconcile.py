"""Reconcile internal trade records against a clearinghouse feed."""

import csv
import os
from pathlib import Path
import time


ROOT = Path(__file__).resolve().parent.parent
DATA_DIR = ROOT / "data"
OUTPUT_DIR = ROOT / "output"
REPORT_PATH = OUTPUT_DIR / "discrepancy_report.csv"
CSV_FIELDS = ("trade_id", "symbol", "side", "quantity", "price", "trade_date")
REPORT_FIELDS = ("trade_id", "status", "details")
STATUSES = (
    "MATCHED",
    "PRICE_MISMATCH",
    "QTY_MISMATCH",
    "SYMBOL_MISMATCH",
    "SIDE_MISMATCH",
    "MISSING_IN_INTERNAL",
    "MISSING_IN_CLEARINGHOUSE",
)


def load_trades(path):
    """Load a trade CSV into a trade_id-indexed dictionary."""
    trades = {}
    with path.open("r", newline="", encoding="utf-8") as csv_file:
        reader = csv.DictReader(csv_file)
        if reader.fieldnames is None or not set(CSV_FIELDS).issubset(reader.fieldnames):
            raise ValueError("{} must contain columns: {}".format(path, ", ".join(CSV_FIELDS)))

        for line_number, row in enumerate(reader, start=2):
            trade_id = row["trade_id"]
            if not trade_id:
                raise ValueError("{}:{} has an empty trade_id".format(path, line_number))
            if trade_id in trades:
                raise ValueError("{}:{} duplicates trade_id {}".format(path, line_number, trade_id))
            try:
                row["quantity"] = float(row["quantity"])
                row["price"] = float(row["price"])
            except (TypeError, ValueError) as error:
                raise ValueError(
                    "{}:{} has invalid quantity or price for {}".format(path, line_number, trade_id)
                ) from error
            row["side"] = row["side"].upper()
            trades[trade_id] = row
    return trades


def reconcile(internal_trades, clearinghouse_trades):
    """Return one reconciliation result for every trade ID in either feed."""
    results = []
    seen = set()

    for trade_id, internal in internal_trades.items():
        seen.add(trade_id)
        clearinghouse = clearinghouse_trades.get(trade_id)
        if clearinghouse is None:
            results.append({
                "trade_id": trade_id,
                "status": "MISSING_IN_CLEARINGHOUSE",
                "details": "Trade is present internally but absent from the clearinghouse feed.",
            })
            continue

        differences = []
        if internal["price"] != clearinghouse["price"] and abs(
            internal["price"] - clearinghouse["price"]
        ) > 1e-6:
            differences.append("price {} vs {}".format(internal["price"], clearinghouse["price"]))
        if internal["quantity"] != clearinghouse["quantity"]:
            differences.append(
                "quantity {} vs {}".format(internal["quantity"], clearinghouse["quantity"])
            )
        if internal["symbol"] != clearinghouse["symbol"]:
            differences.append("symbol {} vs {}".format(internal["symbol"], clearinghouse["symbol"]))
        if internal["side"] != clearinghouse["side"]:
            differences.append("side {} vs {}".format(internal["side"], clearinghouse["side"]))

        if not differences:
            status = "MATCHED"
            details = "All compared fields match."
        else:
            first_difference = differences[0].split(" ", 1)[0]
            status = {
                "price": "PRICE_MISMATCH",
                "quantity": "QTY_MISMATCH",
                "symbol": "SYMBOL_MISMATCH",
                "side": "SIDE_MISMATCH",
            }[first_difference]
            details = "; ".join(differences)
        results.append({"trade_id": trade_id, "status": status, "details": details})

    for trade_id in clearinghouse_trades:
        if trade_id not in seen:
            results.append({
                "trade_id": trade_id,
                "status": "MISSING_IN_INTERNAL",
                "details": "Trade is present in the clearinghouse feed but absent internally.",
            })
    return results


def write_report(results, path=REPORT_PATH):
    """Write reconciliation results to the requested CSV report."""
    os.makedirs(os.fspath(path.parent), exist_ok=True)
    with path.open("w", newline="", encoding="utf-8") as csv_file:
        writer = csv.DictWriter(csv_file, fieldnames=REPORT_FIELDS)
        writer.writeheader()
        writer.writerows(results)


def print_summary(results, elapsed_ms):
    counts = dict((status, 0) for status in STATUSES)
    for result in results:
        counts[result["status"]] += 1

    print("{:<28} {:>8}".format("STATUS", "COUNT"))
    print("-" * 38)
    for status in STATUSES:
        print("{:<28} {:>8}".format(status, counts[status]))
    print("-" * 38)
    print("Total unique trades processed: {}".format(len(results)))
    print("Execution time: {:.3f} ms".format(elapsed_ms))


def main():
    started = time.perf_counter()
    internal_trades = load_trades(DATA_DIR / "internal_trades.csv")
    clearinghouse_trades = load_trades(DATA_DIR / "clearinghouse_trades.csv")
    results = reconcile(internal_trades, clearinghouse_trades)
    elapsed_ms = (time.perf_counter() - started) * 1000
    write_report(results)
    print_summary(results, elapsed_ms)
    print("Report written to: {}".format(REPORT_PATH))


if __name__ == "__main__":
    main()