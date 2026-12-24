# Show only the risky rows in SQLite or Datasette

This is a read-only companion query for the four fictional requests in
[`examples/receipts/partial`](../examples/receipts/partial). It does not grade
answers and it does not replace `tools/reconcile.py`. The query counts records
by `custom_id` across all three sources. An ID outside the request set appears
first so you can check whether the files came from the same job.

Load the request and output JSONL files into Datasette Lite as tables named
`requests` and `output`, or import those two files into a local SQLite database
with those names. The query represents the one-row error file with the
`:failed_id` parameter. Do not also load the error file into the `events`
union. The examples below use `beta`, then `gamma`, then `epsilon`.

```sql
WITH events(id, source) AS (
  SELECT custom_id, 'request' FROM requests
  UNION ALL SELECT custom_id, 'output' FROM output
  UNION ALL SELECT :failed_id, 'error'
), counts AS (
  SELECT
    id,
    SUM(source = 'request') AS requested,
    SUM(source = 'output') AS outputs,
    SUM(source = 'error') AS errors
  FROM events
  GROUP BY id
  HAVING requested <> 1 OR outputs + errors <> 1
), classified AS (
  SELECT
    id,
    requested,
    outputs,
    errors,
    CASE
      WHEN requested = 0 THEN 'unexpected'
      WHEN requested <> 1 THEN 'duplicate_or_conflict'
      WHEN outputs + errors = 0 THEN 'missing'
      WHEN outputs = 0 AND errors = 1 THEN 'error'
      ELSE 'duplicate_or_conflict'
    END AS status
  FROM counts
)
SELECT id, requested, outputs, errors, status
FROM classified
ORDER BY
  CASE status
    WHEN 'unexpected' THEN 0
    WHEN 'duplicate_or_conflict' THEN 1
    WHEN 'error' THEN 2
    WHEN 'missing' THEN 3
    ELSE 4
  END,
  id;
```

This deliberately lists structural anomalies only. A single failed receipt that
belongs to one request is still structurally accounted for, so with
`:failed_id=beta` the only row is the missing `delta`. To inspect accounted-for
failures too, change the `HAVING` clause to
`requested <> 1 OR outputs + errors <> 1 OR errors > 0`.

The expected changes are deliberately small.

| `:failed_id` | Important rows | What it demonstrates |
| --- | --- | --- |
| `beta` | `delta` is `missing` | The error accounts for `beta` |
| `gamma` | `gamma` is `duplicate_or_conflict`, `beta` and `delta` are `missing` | An ID occurs in both output and error |
| `epsilon` | `epsilon` is `unexpected`, `beta` and `delta` are `missing` | A result belongs to no submitted request |

For Datasette Lite, load the two multi-line files with `json=` parameters and
keep the one-row error value in the `failed_id` URL parameter. The query is an
inspection aid only. Run the CLI against the original files before exporting
an index. The CLI rejects unexpected IDs and duplicate receipts, and it keeps
the full line-index report free of IDs and payloads.

The query uses only fictional IDs and local files. Do not paste production
prompts, responses, credentials, or job identifiers into a public SQL URL.
