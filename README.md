# data-validation-lite

Declarative dataframe checks with one readable report: column types, nullability, ranges, uniqueness, allowed values, regexes, extra columns and row counts. Built for the "fail the pipeline with a clear message" case, not as a rules engine.

## What is here

- `dvalidate/checks.py` - `Check` (column, kind, nullable, min, max, unique, allowed, regex), `Schema` (checks plus `allow_extra_columns` and `min_rows`), `Report` (`ok`, `summary()`, `raise_if_failed()`), `Failure`, `ValidationError`.
- `tests/test_checks.py` - a clean frame passes, and one test per rule: missing column, nulls, both range bounds, duplicate groups, allowed values, regex, dtype mismatch, extra columns, min rows, nullable columns with NaNs, plus the error types.
- `demo.py` - a 2000-row order feed with planted problems, the report, the same feed after fixing, and a 200,000-row timing run.

## Run it

```
pip install pandas pytest
python3 -m pytest -q
python3 demo.py
```

## Real output (`python3 demo.py`, this machine)

```
feed: 2000 rows, 5 columns (planted: 3 negative amounts, 5 bad statuses, two ids with 3 rows each, 2 null emails, 1 extra column)

FAILED: 5 problem(s) in 2000 rows
  - <frame>: extra_columns (1 column(s)) - not in the schema: ['debug_flag']
  - order_id: unique (6 row(s)) e.g. [9, 10, 11, 21, 22]
  - amount: >= 0.0 (3 row(s)) e.g. [3, 17, 401]
  - status: allowed (5 row(s)) e.g. [8, 9, 55, 700, 1500]
  - email: not_null (2 row(s)) e.g. [40, 41]

raise_if_failed -> ValidationError with 5 failures

after fixing the feed:
OK: 6 checks passed on 2000 rows

200,000 rows: 114 ms, ok=False, failure rules: ['>= 0.0', 'allowed', 'extra_columns', 'not_null', 'unique']
```

Tests: `12 passed in 0.23s`

## What the numbers say

- The report names every problem with a count and example row indices: 3 negative amounts, 5 disallowed statuses, 6 rows in duplicate groups, 2 null emails, 1 unexpected column. That is enough to go and fix the feed without opening the data.
- Duplicate detection reports *all* members of a duplicate group, not just the later copies: two ids appearing three times each gives 6 rows, with the first indices listed.
- After the fixes the same schema passes with no changes to the schema, which is the property you want: the check is the contract, not a description of today's data.
- 200,000 rows validate in 114 ms, so this can sit in front of a pipeline stage rather than in a nightly job.

## Limits

- pandas only, in memory, one dataframe at a time. No streaming or chunked validation.
- One check per column and no cross-column rules (e.g. `ship_date >= order_date`), no schema inference, no coercion or cleaning.
- `regex` uses `fullmatch`, so patterns must describe the whole value.
- The `kind` check is a dtype family test (`int` accepts integer dtypes, `number` accepts int or float); it does not look at the values, which is what the range checks are for.
