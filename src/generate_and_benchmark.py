"""Generate representative trade feeds and compare reconciliation strategies."""

import csv
import random
import time
from pathlib import Path

from reconcile import CSV_FIELDS, load_trades, reconcile, write_report


ROOT = Path(__file__).resolve().parent.parent
DATA_DIR = ROOT / "data"
INTERNAL_PATH = DATA_DIR / "internal_trades.csv"
CLEARINGHOUSE_PATH = DATA_DIR / "clearinghouse_trades.csv"
SYNTHETIC_TRADE_COUNT = 100_000
BENCHMARK_ROW_COUNT = 5_000


def make_trade(trade_id, rng):
    return {
        "trade_id": trade_id,
        "symbol": rng.choice(("AAPL", "MSFT", "NVDA", "AMZN", "GOOGL")),
        "side": rng.choice(("BUY", "SELL")),
        "quantity": rng.randint(1, 1000),
        "price": round(rng.uniform(10.0, 1000.0), 6),
        "trade_date": "2026-12-29",
    }


def write_trades(path, trades):
    with path.open("w", newline="", encoding="utf-8") as csv_file:
        writer = csv.DictWriter(csv_file, fieldnames=CSV_FIELDS)
        writer.writeheader()
        writer.writerows(trades)


def generate_feeds():
    rng = random.Random(20261229)
    shared_count = SYNTHETIC_TRADE_COUNT - SYNTHETIC_TRADE_COUNT // 80
    mismatch_count = SYNTHETIC_TRADE_COUNT // 80
    missing_per_feed = SYNTHETIC_TRADE_COUNT // 80

    internal = []
    clearinghouse = []
    for index in range(shared_count):
        baseline = make_trade("SYN{:06d}".format(index + 1), rng)
        internal_row = dict(baseline)
        clearinghouse_row = dict(baseline)

        if index < mismatch_count:
            clearinghouse_row["price"] = round(baseline["price"] + 0.25, 6)
        elif index < mismatch_count * 2:
            clearinghouse_row["quantity"] = baseline["quantity"] + 1

        internal.append(internal_row)
        clearinghouse.append(clearinghouse_row)

    for index in range(missing_per_feed):
        internal.append(make_trade("INTONLY{:05d}".format(index + 1), rng))
        clearinghouse.append(make_trade("CLONLY{:05d}".format(index + 1), rng))

    rng.shuffle(internal)
    rng.shuffle(clearinghouse)
    write_trades(INTERNAL_PATH, internal)
    write_trades(CLEARINGHOUSE_PATH, clearinghouse)
    return len(internal), len(clearinghouse)


def naive_reconcile(internal_rows, clearinghouse_rows):
    """Perform a nested-loop join for the benchmark's smaller input slice."""
    results = []
    matched_clearinghouse_ids = set()

    for internal in internal_rows:
        clearinghouse = None
        for candidate in clearinghouse_rows:
            if candidate["trade_id"] == internal["trade_id"]:
                clearinghouse = candidate
                matched_clearinghouse_ids.add(candidate["trade_id"])
                break

        if clearinghouse is None:
            status = "MISSING_IN_CLEARINGHOUSE"
            details = "Trade is present internally but absent from the clearinghouse feed."
            results.append({"trade_id": internal["trade_id"], "status": status, "details": details})
            continue

        pair_results = reconcile(
            {internal["trade_id"]: internal},
            {clearinghouse["trade_id"]: clearinghouse},
        )
        results.extend(pair_results)

    for clearinghouse in clearinghouse_rows:
        if clearinghouse["trade_id"] not in matched_clearinghouse_ids:
            results.append({
                "trade_id": clearinghouse["trade_id"],
                "status": "MISSING_IN_INTERNAL",
                "details": "Trade is present in the clearinghouse feed but absent internally.",
            })
    return results


def main():
    DATA_DIR.mkdir(parents=True, exist_ok=True)
    internal_count, clearinghouse_count = generate_feeds()
    internal_trades = load_trades(INTERNAL_PATH)
    clearinghouse_trades = load_trades(CLEARINGHOUSE_PATH)

    internal_subset = list(internal_trades.values())[:BENCHMARK_ROW_COUNT]
    clearinghouse_subset = list(clearinghouse_trades.values())[:BENCHMARK_ROW_COUNT]

    started = time.perf_counter()
    naive_results = naive_reconcile(internal_subset, clearinghouse_subset)
    naive_ms = (time.perf_counter() - started) * 1000

    started = time.perf_counter()
    subset_results = reconcile(
        {row["trade_id"]: row for row in internal_subset},
        {row["trade_id"]: row for row in clearinghouse_subset},
    )
    hashmap_subset_ms = (time.perf_counter() - started) * 1000
    if len(naive_results) != len(subset_results):
        raise RuntimeError("Naive and hash-map benchmark results have different row counts.")

    started = time.perf_counter()
    full_results = reconcile(internal_trades, clearinghouse_trades)
    hashmap_full_ms = (time.perf_counter() - started) * 1000
    write_report(full_results)

    print("Synthetic input: {:,} internal rows, {:,} clearinghouse rows".format(
        internal_count, clearinghouse_count
    ))
    print("Benchmark subset: up to {:,} rows per feed".format(BENCHMARK_ROW_COUNT))
    print("{:<34} {:>12}".format("METHOD", "TIME (MS)"))
    print("-" * 49)
    print("{:<34} {:>12.3f}".format("Naive nested-loop O(n^2)", naive_ms))
    print("{:<34} {:>12.3f}".format("Hash-map O(n) subset", hashmap_subset_ms))
    print("{:<34} {:>12.3f}".format("Hash-map O(n) full input", hashmap_full_ms))
    print("Full-input reconciliation results: {:,}".format(len(full_results)))
    print("Full-input report: {}".format(ROOT / "output" / "discrepancy_report.csv"))


if __name__ == "__main__":
    main()
