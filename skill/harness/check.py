"""Programmatic check of the NL-task results (B-8.3): run source and translation, compare tables.

For each task: execute the source script on its native engine and the agent-produced translation
on the target engine (both live through the ssh tunnel to the VM stand), then fetch the task's
output table from both engines, normalize every value to text and compare row sets. Writes a
JSON report to results/harness/ and exits 0 when the tables match.

Usage: .venv/bin/python check.py 01   (or 02)
Engines: PostgreSQL via 127.0.0.1:15432 (credentials from ../../stand/.env, git-ignored),
Trino via 127.0.0.1:18080, catalog iceberg. Schemas are created per run (hn_t<N>_*) and only
those own schemas are dropped.
"""

from __future__ import annotations

import json
import os
import sys
from datetime import date, datetime
from decimal import Decimal
from pathlib import Path

import psycopg
import trino
from trino.dbapi import connect as trino_connect

HERE = Path(__file__).resolve().parent
RESULTS = HERE.parent.parent / "results" / "harness"
STAND_ENV = HERE.parent.parent / "stand" / ".env"

TASKS = {
    "01": {
        "source": ("postgres", HERE / "input" / "01_gp_report.sql"),
        "translated": HERE / "out" / "01_gp_report_trino.sql",
        "table": "report_gp",
    },
    "02": {
        "source": ("trino", HERE / "input" / "02_trino_report.sql"),
        "translated": HERE / "out" / "02_trino_report_gp.sql",
        "table": "report_tr",
    },
}


def pg_password() -> str:
    """Read SQLTR_PG_ADMIN_PASSWORD from the stand env file (never printed, never committed)."""
    for line in STAND_ENV.read_text(encoding="utf-8").splitlines():
        if line.startswith("SQLTR_PG_ADMIN_PASSWORD="):
            return line.split("=", 1)[1].strip()
    raise SystemExit("stand/.env has no SQLTR_PG_ADMIN_PASSWORD; copy it from the VM stand")


def statements(script: str) -> list[str]:
    """Split a script into statements with the skill's own splitter (sqlsplit.py)."""
    sys.path.insert(0, str(HERE.parent / "scripts"))
    from sqlsplit import split_statements
    return split_statements(script)


def gp_shim(sql: str) -> str:
    """Strip Greenplum storage clauses so a gp-dialect script runs on PostgreSQL (arena's way)."""
    sys.path.insert(0, str(HERE.parent.parent / "case" / "metric"))
    from sqltr_metric.rewrite import gp_shim as shim
    return shim(sql)


def norm(value: object) -> str:
    """Normalize one cell to text the same way for both engines (date, decimal, None)."""
    if value is None:
        return "\x00NULL"
    if isinstance(value, Decimal):
        return format(value, "f")
    if isinstance(value, (date, datetime)):
        return value.isoformat()
    return str(value)


def run_pg(script: str, schema: str, table: str) -> list[tuple[str, ...]]:
    """Execute `script` inside a fresh `schema` on PostgreSQL, return the normalized `table` rows."""
    pg = psycopg.connect(host=os.environ.get("SQLTR_PG_HOST", "127.0.0.1"),
                         port=int(os.environ.get("SQLTR_PG_PORT", "15432")), dbname="sqltr",
                         user="sqltr_admin", password=pg_password(), autocommit=True)
    try:
        with pg.cursor() as cur:
            cur.execute(f"DROP SCHEMA IF EXISTS {schema} CASCADE")
            cur.execute(f"CREATE SCHEMA {schema}")
            cur.execute(f"SET search_path TO {schema}")
            for stmt in statements(gp_shim(script)):
                cur.execute(stmt)
            cur.execute(f"SELECT * FROM {table}")
            return [tuple(norm(v) for v in row) for row in cur.fetchall()]
    finally:
        pg.close()


def run_trino(script: str, schema: str, table: str) -> list[tuple[str, ...]]:
    """Execute `script` inside a fresh iceberg `schema` on Trino, return the normalized `table` rows."""
    tr = trino_connect(host=os.environ.get("SQLTR_TRINO_HOST", "127.0.0.1"),
                       port=int(os.environ.get("SQLTR_TRINO_PORT", "18080")),
                       catalog="iceberg", user="sqltr_admin")
    try:
        cur = tr.cursor()
        cur.execute(f"DROP SCHEMA IF EXISTS {schema} CASCADE")
        cur.execute(f"CREATE SCHEMA {schema}")
        cur.execute(f"USE {schema}")
        for stmt in statements(script):
            cur.execute(stmt)
        cur.execute(f"SELECT * FROM {table}")
        return [tuple(norm(v) for v in row) for row in cur.fetchall()]
    finally:
        tr.close()


def check(task_id: str) -> dict:
    """Run one task's source and translation on the engines, compare the output table."""
    spec = TASKS[task_id]
    source_engine, source_path = spec["source"]
    translated = spec["translated"].read_text(encoding="utf-8")
    source = source_path.read_text(encoding="utf-8")
    target_engine = "trino" if source_engine == "postgres" else "postgres"
    suffix = {"postgres": "gp", "trino": "tr"}[source_engine]

    if source_engine == "postgres":
        src_rows = run_pg(source, f"hn_t{task_id}_{suffix}", spec["table"])
        dst_rows = run_trino(translated, f"hn_t{task_id}_dst", spec["table"])
    else:
        src_rows = run_trino(source, f"hn_t{task_id}_{suffix}", spec["table"])
        dst_rows = run_pg(translated, f"hn_t{task_id}_dst", spec["table"])

    src_sorted, dst_sorted = sorted(src_rows), sorted(dst_rows)
    diff = [r for r in src_sorted if r not in dst_sorted] + \
           [r for r in dst_sorted if r not in src_sorted]
    return {
        "task": task_id,
        "source_engine": source_engine,
        "target_engine": target_engine,
        "table": spec["table"],
        "rows_source": len(src_rows),
        "rows_target": len(dst_rows),
        "equal": src_sorted == dst_sorted,
        "diff_sample": [list(r) for r in diff[:5]],
        "translated_from": str(spec["translated"].relative_to(HERE)),
    }


def main(argv: list[str]) -> int:
    """Check the task given in argv, write the JSON report, exit 0 on equal tables."""
    if len(argv) != 1 or argv[0] not in TASKS:
        print(__doc__)
        return 2
    report = check(argv[0])
    RESULTS.mkdir(parents=True, exist_ok=True)
    out = RESULTS / f"task{argv[0]}-{date.today().isoformat()}.json"
    out.write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")
    print(json.dumps(report, ensure_ascii=False, indent=2))
    print(f"report: {out}")
    return 0 if report["equal"] else 1


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
