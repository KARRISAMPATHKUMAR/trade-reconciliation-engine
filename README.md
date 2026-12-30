# Automated Trade Settlement & Reconciliation Engine

Reconcile internal trade records with a clearinghouse feed, identify settlement breaks, and produce a CSV exception report. The Python engine uses only the standard library; Oracle SQL*Plus scripts provide the database schema and SQL reconciliation report.

## Architecture

```text
trade-reconciliation-engine/
|-- data/
|   |-- internal_trades.csv
|   `-- clearinghouse_trades.csv
|-- output/                         # Created when a report is written
|-- sql/
|   |-- schema.sql
|   `-- reconcile_report.sql
`-- src/
    |-- reconcile.py
    `-- generate_and_benchmark.py
```

Both input files use the columns `trade_id,symbol,side,quantity,price,trade_date`. The Python engine indexes each feed by `trade_id`, compares symbol, side, quantity, and price, then writes `output/discrepancy_report.csv` with `trade_id,status,details`.

Statuses include `MATCHED`, `PRICE_MISMATCH`, `QTY_MISMATCH`, `SYMBOL_MISMATCH`, `SIDE_MISMATCH`, `MISSING_IN_INTERNAL`, and `MISSING_IN_CLEARINGHOUSE`. Price comparisons allow a tolerance of `1e-6`. If a trade has multiple differing fields, the status reflects the first in price, quantity, symbol, side order, and the details list all differences.

## Complexity

The production reconciliation builds hash maps keyed by trade ID and makes one pass over each feed. Expected lookup cost is O(1), so reconciliation is O(n + m) time and O(n + m) space for feeds containing `n` and `m` trades (O(n) when feed sizes are comparable). A nested-loop join searches the opposite feed for every trade, requiring O(n × m) time (O(n²) for similarly sized feeds). The benchmark runs the naive method only on a 5,000-row-per-feed subset, then runs the hash-map engine on the complete generated feeds.

## Run the Python engine

From the project directory:

```powershell
python src/reconcile.py
```

The supplied sample data covers an exact match (`TRD1001`), a price mismatch (`TRD1002`), a quantity mismatch (`TRD1003`), a trade missing from the clearinghouse (`TRD1004`), and a trade missing internally (`TRD1005`).

## Generate data and benchmark

```powershell
python src/generate_and_benchmark.py
```

This replaces both input CSVs with deterministic synthetic feeds of 100,000 rows each, containing approximately 5% deliberate breaks across price and quantity mismatches and source-only trades. It benchmarks the naive and hash-map approaches on 5,000-row feed subsets and reconciles the full inputs with the hash-map engine. The discrepancy report is also refreshed.

## Run the Oracle SQL*Plus scripts

Connect to the target Oracle schema, then run:

```sql
@sql/schema.sql
```

Load the two CSV files into `INTERNAL_TRADES` and `CLEARINGHOUSE_TRADES` using your Oracle import method. To run the SQL summary and full-outer-join reconciliation:

```sql
@sql/reconcile_report.sql
```

The schema script creates the trade tables and `RECONCILIATION_LOG`; the report script summarizes non-matched log statuses and independently classifies records from both trade tables.

## Sample console output

```text
STATUS                          COUNT
--------------------------------------
MATCHED                            1
PRICE_MISMATCH                     1
QTY_MISMATCH                       1
SYMBOL_MISMATCH                    0
SIDE_MISMATCH                      0
MISSING_IN_INTERNAL                1
MISSING_IN_CLEARINGHOUSE           1
--------------------------------------
Total unique trades processed: 5
Execution time: 0.XXX ms
Report written to: ...\output\discrepancy_report.csv
```
