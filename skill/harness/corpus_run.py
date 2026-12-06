"""Run a corpus of real Greenplum scripts through several solvers and compare engine results.

For each executable corpus script: build the source side on PostgreSQL (seed tables + the
script itself, both through the arena's gp_shim), collect the results of every SELECT/WITH
statement plus the list of created tables; then translate the script with each solver
(baseline / campaign-1 champion / campaign-2 winner - anything speaking the runner JSON contract) and do the
same on Trino in its own schema. A SELECT counts as equal when the normalized row sets match.

Usage: .venv/bin/python corpus_run.py --corpus-dir DIR --seeds-file FILE
       [--solver name=path/to/solve.py ...] [--skip name ...] [--out FILE]
"""

from __future__ import annotations

import argparse
import json
import subprocess
import sys
from datetime import date, datetime
from decimal import Decimal
from pathlib import Path

import psycopg
import trino
from trino.dbapi import connect as trino_connect

HERE = Path(__file__).resolve().parent
STAND_ENV = HERE.parent.parent / "stand" / ".env"

SELECT_RE = __import__("re").compile(r"^\s*(select|with)\b", __import__("re").I)
SANITIZE_RE = __import__("re").compile(r"[^a-z0-9_]")


def safe_schema(stem: str) -> str:
    """Turn a file stem into a valid schema name (letters, digits, underscore only)."""
    return SANITIZE_RE.sub("_", stem)[:24]


def statements(script: str) -> list[str]:
    """Split a script into statements with the skill's splitter (sqlsplit.py)."""
    sys.path.insert(0, str(HERE.parent / "scripts"))
    from sqlsplit import split_statements
    return split_statements(script)


def gp_shim(sql: str) -> str:
    """Strip Greenplum storage clauses so a gp-dialect script runs on PostgreSQL."""
    sys.path.insert(0, str(HERE.parent.parent / "case" / "metric"))
    from sqltr_metric.rewrite import gp_shim as shim
    return shim(sql)


def pg_password() -> str:
    """Read SQLTR_PG_ADMIN_PASSWORD from the stand env file."""
    for line in STAND_ENV.read_text(encoding="utf-8").splitlines():
        if line.startswith("SQLTR_PG_ADMIN_PASSWORD="):
            return line.split("=", 1)[1].strip()
    raise SystemExit("no SQLTR_PG_ADMIN_PASSWORD in stand/.env")


def norm(value: object) -> str:
    """Normalize one cell the same way for both engines (decimals: trailing zeros dropped)."""
    if value is None:
        return "\x00NULL"
    if isinstance(value, Decimal):
        return format(value.normalize(), "f")
    if isinstance(value, datetime):
        return value.isoformat(sep=" ")[:26]
    if isinstance(value, date):
        return value.isoformat()
    return str(value)


def code_head(stmt: str) -> str:
    """Return the first executable token of `stmt`, skipping `--` and `/* */` comment heads."""
    text = stmt.lstrip()
    while True:
        if text.startswith("--"):
            newline = text.find("\n")
            text = "" if newline < 0 else text[newline + 1:].lstrip()
        elif text.startswith("/*"):
            end = text.find("*/")
            text = "" if end < 0 else text[end + 2:].lstrip()
        else:
            return text.splitlines()[0] if text else ""


def run_side(script: str, schema: str, engine: str) -> dict:
    """Execute `script` inside a fresh `schema` on one engine; collect SELECTs, errors, tables."""
    if engine == "postgres":
        conn = psycopg.connect(host="127.0.0.1", port=15432, dbname="sqltr",
                               user="sqltr_admin", password=pg_password(), autocommit=True)
        cur = conn.cursor()
        cur.execute(f"DROP SCHEMA IF EXISTS {schema} CASCADE")
        cur.execute(f"CREATE SCHEMA {schema}")
        cur.execute(f"SET search_path TO {schema}")
    else:
        conn = trino_connect(host="127.0.0.1", port=18080, catalog="iceberg", user="sqltr_admin")
        cur = conn.cursor()
        cur.execute(f"DROP SCHEMA IF EXISTS {schema} CASCADE")
        cur.execute(f"CREATE SCHEMA {schema}")
        cur.execute(f"USE {schema}")
    selects: list[list[list[str]] | None] = []
    errors: list[str] = []
    for stmt in statements(script):
        if not stmt.strip():
            continue
        if SELECT_RE.match(code_head(stmt)):
            selects.append(None)  # placeholder: result or failure marker, index = statement order
        try:
            cur.execute(stmt)
            if selects and selects[-1] is None:
                selects[-1] = [[norm(v) for v in row] for row in cur.fetchall()]
        except Exception as err:  # noqa: BLE001 - a failed statement must not kill the script
            errors.append(f"{type(err).__name__}: {str(err).splitlines()[0][:120]}")
    if engine == "postgres":
        cur.execute("SELECT table_name FROM information_schema.tables WHERE table_schema = %s ORDER BY 1", (schema,))
    else:
        cur.execute(f"SELECT table_name FROM information_schema.tables WHERE table_schema = '{schema}' ORDER BY 1")
    tables = sorted(r[0] for r in cur.fetchall())
    conn.close()
    return {"selects": selects, "errors": errors, "tables": tables}


def translate(solver_path: Path, script: str, tmpdir: Path) -> str:
    """Run one solver (runner JSON contract on stdin) and return its answer."""
    payload = json.dumps({"input": json.dumps({"direction": "gp2trino", "script": script})})
    proc = subprocess.run([sys.executable, str(solver_path)], input=payload,
                          capture_output=True, text=True, timeout=180, cwd=tmpdir)
    if proc.returncode != 0:
        raise SystemExit(f"solver {solver_path} failed: {proc.stderr[:200]}")
    return json.loads(proc.stdout)["answer"]


def main(argv: list[str]) -> int:
    """Run the corpus comparison and write the JSON report."""
    parser = argparse.ArgumentParser()
    parser.add_argument("--corpus-dir", required=True)
    parser.add_argument("--seeds-file", required=True)
    parser.add_argument("--pg-extra-file", default=None,
                        help="PG-only stand prep (e.g. Greenplum built-ins like MEDIAN)")
    parser.add_argument("--solver", action="append", required=True,
                        help="name=path/to/solve.py (runner contract)")
    parser.add_argument("--skip", action="append", default=[])
    parser.add_argument("--out", default=str(HERE / "out" / "field_corpus_report.json"))
    args = parser.parse_args(argv)

    seeds = Path(args.seeds_file).read_text(encoding="utf-8")
    pg_extra = Path(args.pg_extra_file).read_text(encoding="utf-8") if args.pg_extra_file else ""
    solvers = {n: Path(p) for n, p in (s.split("=", 1) for s in args.solver)}
    corpus = sorted(p for p in Path(args.corpus_dir).glob("*.sql") if p.stem not in args.skip)
    tmpdir = HERE / "out"; tmpdir.mkdir(exist_ok=True)

    report = []
    for path in corpus:
        script = path.read_text(encoding="utf-8")
        stem = safe_schema(path.stem)
        src = run_side(seeds + pg_extra + "\n" + gp_shim(script), f"fc_{stem}_src", "postgres")
        entry = {"script": path.name, "pg_errors": src["errors"], "pg_selects": len(src["selects"]),
                 "pg_tables": src["tables"], "solvers": {}}
        for name, solver in solvers.items():
            tr_seed = translate(solver, seeds, tmpdir) if seeds.strip() else ""
            tr = run_side(tr_seed + "\n" + translate(solver, script, tmpdir),
                          f"fc_{stem[:16]}_{name[:6]}", "trino")
            pairs = [(i, a, b) for i, (a, b) in enumerate(zip(src["selects"], tr["selects"]))
                     if a is not None and b is not None]
            equal = sum(1 for _, a, b in pairs if sorted(a) == sorted(b))
            entry["solvers"][name] = {
                "selects_done": sum(1 for s in tr["selects"] if s is not None),
                "selects_compared": len(pairs), "selects_equal": equal,
                "trino_errors": tr["errors"][:6], "tables": tr["tables"],
                "tables_match": tr["tables"] == src["tables"],
            }
        report.append(entry)

    Path(args.out).write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")
    for e in report:
        line = f"{e['script']}: pg_selects={e['pg_selects']} pg_err={len(e['pg_errors'])} | "
        line += " | ".join(f"{n}: eq {s['selects_equal']}/{s['selects_compared']}, "
                           f"trino_err {len(s['trino_errors'])}, tables {'=' if s['tables_match'] else '!='}"
                           for n, s in e["solvers"].items())
        print(line)
    print(f"report: {args.out}")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
