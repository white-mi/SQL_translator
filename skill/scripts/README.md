# scripts/ — the solver of the skill

| File | What it is |
|---|---|
| `solve.py` | A verbatim snapshot of `cand-30`, the winner of campaign `sqltr-c1` (318 lines, no manual edits). The `translate(script, direction)` function is the core; `main()` is the arena runner JSON contract (stdin `{"input": ...}` → stdout `{"answer": ...}`). |
| `sqlsplit.py` | Statement splitter — a copy from the metric package: a candidate is self-contained, the runner only sees `/candidate`. |
| `translate.py` | Human CLI: `--from/--to` + a file or stdin, translated script to stdout. |

Run (a single pinned dependency in `../requirements.txt`):

```bash
.venv/bin/python translate.py --from postgres --to trino script.sql
```

The module docstring of `solve.py` mentions `cand-02`: the arena researcher kept the file
skeleton from the early candidates and did not refresh the header; the content is the
final cand-30 (cross-checked against the campaign journal, 318 lines). Verification of
that claim lives in `skill/harness/`.
