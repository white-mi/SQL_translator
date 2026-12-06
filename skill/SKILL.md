---
name: sql-dialect-translate
description: Translate a SQL script between PostgreSQL/Greenplum and Trino (Iceberg) preserving results. Use when the user asks to port a script, a mart or an ETL step between these engines.
---

# Translating SQL scripts: PostgreSQL/Greenplum ↔ Trino

The skill packages a solver grown by evolution on the DeepPavlov arena (campaign `sqltr-c1`,
winner **cand-30**: train/public/private **1.000** vs 0.060 for the SQLGlot baseline;
holdout of hand-written pairs outside the generator — 0.750). The solver code sits here
verbatim, without manual edits: `scripts/solve.py`.

## When to use

- "Translate this script from Greenplum to Trino" and back (both directions).
- Migrating marts and ETL steps between a PostgreSQL-compatible MPP warehouse and a
  Trino lakehouse.
- A multi-statement script (`;`-separated) — translated statement by statement.

When NOT to use: other dialects (MySQL, Oracle, …), single SELECTs for cross-engine
compatibility, generating SQL from scratch.

## How to use

```bash
cd <skill directory>
python -m venv .venv && .venv/bin/pip install -r requirements.txt   # one dependency: sqlglot==30.27.0
.venv/bin/python scripts/translate.py --from postgres --to trino script.sql > script_trino.sql
.venv/bin/python scripts/translate.py --from trino --to greenplum - < script_trino.sql
```

The input is a script file (or stdin via `-`), the output is the translated script on
stdout. Dialect synonyms: `postgres` = `greenplum` (the solver reads Greenplum as
PostgreSQL). See also the arena runner JSON contract in `scripts/solve.py::main` — the
same file runs under the arena runner.

## How it works (to predict its behavior)

Pipeline: mask strings/comments → preprocess the input with regular rules (strip the DDL
clauses SQLGlot cannot parse: Greenplum `DISTRIBUTED BY`, `WITH (…)`, `PARTITION BY`;
Trino `WITH (format/partitioning)`, the `iceberg.` catalog prefix) → per-statement
`sqlglot.transpile` → postprocess the output with ~30 rules in two layers (date
arithmetic, `md5`/`to_utf8`/`to_hex`, `regexp_like` ↔ `~`, `UPDATE … FROM` ↔ `MERGE`,
`unnest`/`generate_series`, `DOUBLE`/`DECIMAL` types and more). The full class map is in
[docs/solution.md](../docs/solution.md).

**The solver never crashes:** an unrecognized construct passes through as is — the
translation is "silently incomplete", not an error. Verify the result by executing it on
the target engine.

## Honest limits (holdout, 24 hand-written pairs)

- Constructs outside the class map stay untranslated: nested `count_if(regexp_like(...))`,
  `timestamptz` in `GENERATE_SERIES`, rare interval forms, `JOIN USING` — 6 failures of 24.
- Zero semantic errors: every executed script produced correct tables (the metric compares
  output tables across 4 data states).
- The rules are tuned to the campaign generator's world; narrow patterns may not recognize
  hand-written variants. The second campaign (`sqltr-c3`, compositional scripts without
  error labels) produced a solver with better transfer (holdout 0.917) — see
  [docs/evolution.md](../docs/evolution.md); the packaged skill is the first campaign's
  champion as the final solution.
- **Verified on an external corpus** of real Greenplum scripts from public GitHub repos
  ([results/corpus/summary.md](../results/corpus/summary.md)): every comparable query was
  translated with zero semantic errors (the baseline fails semantically on ROUND on the
  same corpus). Not covered: date arithmetic over **columns** (`a − b` stays as is and
  will not execute on Trino — the rule only knows literal dates), `PERCENTILE_CONT`/`MEDIAN`,
  `SERIAL PRIMARY KEY` and other Iceberg DDL constraints, `analyze`/`grant`/pg-function
  calls (pass through), array operators `@>`, PG array literals `'{a,b}'`.
- Use explicit `DATE '…'` literals in `INSERT … VALUES`: a bare string stays a string, and
  Trino's strict typing rejects it for a date column.
