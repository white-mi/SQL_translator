# External corpus: real Greenplum SQL from GitHub vs baseline / c1 / c2

Five public production-style Greenplum/PostgreSQL scripts (analytics-heavy: window
functions, NLP bigrams, arrays/JSONB, DDL), selected by "non-trivial, 50–260 lines,
executable on generative data without proprietary extensions". Sources are open repos
(open-source licenses; the script texts are not copied here — only this summary):

| Source | What is in it |
|---|---|
| `wenshao/sql-dialects` — window analytics | window functions: ROWS BETWEEN, LAG/LEAD, ranks, PERCENTILE_CONT, MEDIAN |
| `cantzakas/gptext_usecase` | an NLP pipeline: UNNEST in a self-join, array_agg(ORDER BY), a madlib step |
| `wenshao/sql-dialects` — array/map/struct | TEXT[], ARRAY_*, `@>`, ANY, JSONB `->`/`->>`, CREATE TYPE |
| `ClickHouse/ClickBench` (deepgreen) | wide benchmark DDL + EXTERNAL/INDEX |
| `RunningJon/outsourcer` | utility ETL DDL of a real tool |

## Method

`skill/harness/corpus_run.py`: seed tables are generated on PostgreSQL, **translated by
the same solver** and brought up on Trino in its own schema; the script executes statement
by statement on both sides; SELECT results are compared with statement-aligned pairing
(a failed statement does not shift the pairs). The JSON report sits next to the run
([report-2026-12-05.json](report-2026-12-05.json)).

## Results (generative seeds, PostgreSQL 16 + Trino 483/Iceberg)

| Script | baseline | c1_best (cand-30) | c2_best (correlated-unnest) |
|---|---|---|---|
| window analytics (8 SELECTs) | 5/6 comparable + **a semantic error** | **6/6** | **6/6** |
| NLP bigrams (1 comparable; the madlib tail fails on source PG) | 0/1, tables != | **1/1, tables match** | 1/1, match |
| arrays/JSONB (11 SELECTs) | 1/1 | 1/1 | 1/1 |
| DDL clickbench | tables != | tables = | tables = |
| DDL outsourcer | tables = | tables = | tables = |

The headline fact: **the baseline fails semantically on someone else's real script** —
`ROUND(AVG(x) OVER (…), 2)` yields `121` instead of `120.5` on Trino (bare `DECIMAL(38,0)`
drops the fractional part). The rule grown by the arena (cand-27/28, `DECIMAL(38,10)`)
fixes it: the champions are exact at 6/6. Zero semantic errors for c1 and c2 on the corpus.

## Classes covered by nobody (the roadmap)

- `PERCENTILE_CONT … WITHIN GROUP`, `MEDIAN` — the SQLGlot rendering does not execute on Trino (an upstream issue candidate);
- `SERIAL PRIMARY KEY` in DDL — Iceberg does not support it; downstream queries over the table fail;
- PG array literals `'{a,b}'` in INSERT, the `@>` operator, `CREATE TYPE` + ROW, JSONB in CTAS;
- extension functions (madlib), `EXTERNAL TABLE`, `CREATE INDEX`, psql meta-commands;
- a side effect of the DECIMAL rule: the text scale changes (`120.5` vs `120.5000000000`) —
  semantically equal, visible to textual diffs.
