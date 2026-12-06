"""Candidate cand-02: storage/distribution clause rules before SQLGlot transpile.

Runner contract (non-model harness): stdin {"input": "<json string>", "assets_dir": "/assets", ...},
stdout {"answer": "<translated script>"}. input = {"direction": "gp2trino"|"trino2gp", "script": "..."}.

Change against baseline: the whole script is first rewritten by a few rules for clauses SQLGlot
cannot parse (Greenplum DISTRIBUTED / appendonly WITH / range PARTITION; Trino WITH(format|partitioning)
and the iceberg. catalog prefix). Without them SQLGlot fails on the whole statement and the source is
kept as written, which the engines reject. Rules touch code only: string literals and comments are
masked before matching and restored afterwards.

The candidate never crashes: a failing rule falls back to the untouched script, a failing SQLGlot
statement is kept as written, and any other failure returns the source script unchanged.
"""

from __future__ import annotations

import json
import re
import sys
from pathlib import Path

# `from sqlsplit import ...` resolves to the file next to solve.py, whatever the cwd or flags
sys.path.insert(0, str(Path(__file__).resolve().parent))

# direction -> (SQLGlot read dialect, SQLGlot write dialect); Greenplum is handled as "postgres"
DIALECTS = {"gp2trino": ("postgres", "trino"), "trino2gp": ("trino", "postgres")}

_BALANCED = r"(?:[^()]|\((?:[^()]|\([^()]*\))*\))*"  # parentheses nested up to depth 3

# Greenplum-only clauses, removed before the statement goes to SQLGlot
_GP_DISTRIBUTED = re.compile(r"\bDISTRIBUTED\s+(?:BY\s*\(" + _BALANCED + r"\)|RANDOMLY|REPLICATED)", re.I)
_GP_PARTITION = re.compile(
    r"\bPARTITION\s+BY\s+RANGE\s*\(" + _BALANCED + r"\)\s*\(" + _BALANCED + r"\)", re.I
)
_WITH_OPTIONS = re.compile(r"\bWITH\s*\((" + _BALANCED + r")\)", re.I)
_GP_STORAGE_KEYS = re.compile(r"^\s*(appendonly|orientation|compresstype|compresslevel|fillfactor)\b", re.I)
_TRINO_STORAGE_KEYS = re.compile(r"^\s*(format|format_version|partitioning|location|sorted_by)\s*=", re.I)
_ICEBERG_PREFIX = re.compile(r"\biceberg\.(?=[A-Za-z_\"])", re.I)

_GP_TEMP_TABLE = re.compile(r"\bCREATE\s+(?:TEMPORARY|TEMP)\s+TABLE\b", re.I)
_TRINO_SPLIT = re.compile(r"\bSPLIT\s*\(", re.I)
_BAL_ARG = r"(?:[^(),]|\((?:[^()]|\([^()]*\))*\))+"
_TRINO_FORMAT_DT = re.compile(r"\bFORMAT_DATETIME\s*\((" + _BAL_ARG + r")\s*,\s*(__SQLSEG\d+__)\s*\)", re.I)
# Joda-style tokens used by Trino format_datetime -> PostgreSQL to_char patterns
_JODA_TO_PG = {"yyyy": "YYYY", "MM": "MM", "dd": "DD", "HH": "HH24", "mm": "MI", "ss": "SS"}
_JODA_TOKEN = re.compile(r"yyyy|MM|dd|HH|mm|ss")

_DATE_MINUS = re.compile(r"CAST\('([^']*)' AS DATE\)\s*-\s*(\d+)\b")

_TRINO_MD5 = re.compile(r"\bto_hex\s*\(\s*md5\s*\(\s*to_utf8\s*\(\s*(" + _BAL_ARG + r")\s*\)\s*\)\s*\)", re.I)
_MD5_DIGEST = re.compile(r"LOWER\(MD5_DIGEST\((" + _BAL_ARG + r")\)\)")
_MERGE_UPDATE = re.compile(r"MERGE INTO (\S+) AS (\w+) USING (\S+) AS (\w+) ON (.+?) WHEN MATCHED THEN UPDATE SET (.+?)\s*$", re.S)
_UNNEST_GENSERIES = re.compile(r"SELECT (\w+)\.(\w+) AS (\w+) FROM UNNEST\(GENERATE_SERIES\(((?:[^()]|\([^()]*\))*)\)\) AS (\w+)\((\w+)\)")
_DAYOFWEEK_ISO = re.compile(r"DAYOFWEEK_ISO\(([\w.]+)\)")
_TRINO_TRANSFORM = re.compile(r"\bTRANSFORM\((" + _BAL_ARG + r"),\s*(\w+) -> (" + _BAL_ARG + r")\)")
_TRINO_DATE_PART = re.compile(r"(?<![\w.])(year|month|day)\((" + _BAL_ARG + r")\)")
_TRINO_IF = re.compile(r"(?<![\w.])if\((" + _BAL_ARG + r"),\s*(" + _BAL_ARG + r"),\s*(" + _BAL_ARG + r")\)")
# Trino cardinality(filter(...)) -> PG ARRAY_LENGTH(ARRAY(SELECT ...), 1), which is NULL for an empty array; keep NULL for NULL input, 0 for empty
_ARRAY_LEN_SUBQ = re.compile(r"ARRAY_LENGTH\(ARRAY\(SELECT (\w+) FROM UNNEST\((STRING_TO_ARRAY\([^()]*\))\) AS (\w+)\((\w+)\)(.*?)\), 1\)")
# Trino array_join(transform(split(a, s), x -> f(x)), sep) -> NULL for NULL input; PG ARRAY_TO_STRING of an empty array gives ''
_ARRAY_JOIN_SUBQ = re.compile(r"ARRAY_TO_STRING\(ARRAY\(SELECT (.+?) FROM UNNEST\((STRING_TO_ARRAY\([^()]*\))\) AS (\w+)\((\w+)\)\), ('[^']*')\)")
_PG_MD5 = re.compile(r"\bMD5\((" + _BAL_ARG + r")\)")
_PG_AGE_YEAR = re.compile(r"EXTRACT\(YEAR FROM AGE\((" + _BAL_ARG + r"),\s*(" + _BAL_ARG + r")\)\)")
_PG_AGE_MONTH = re.compile(r"EXTRACT\(MONTH FROM AGE\((" + _BAL_ARG + r"),\s*(" + _BAL_ARG + r")\)\)")
_AGE_MONTHS_PAIR = re.compile(r"\(date_diff\('year', (" + _BAL_ARG + r"), (" + _BAL_ARG + r")\) \* 12 \+ \(date_diff\('month', \1, \2\) % 12\)\)")
_PG_DATE_MINUS_DATE = re.compile(r"\(CAST\('(\d{4}-\d{2}-\d{2})' AS DATE\) - ([A-Za-z_][\w.]*)\)")
_PG_LATERAL_UNNEST = re.compile(r"\bLATERAL\s+UNNEST\b", re.I)
_PG_DATE_MINUS_INTERVAL = re.compile(r"CAST\(\(CAST\('(\d{4}-\d{2}-\d{2})' AS DATE\) - INTERVAL '(\d+)' DAY\) AS DATE\)")
_PG_EPOCH_TS_DIFF = re.compile(r"TO_UNIXTIME\(CAST\(\(([A-Za-z_][\w.]*) - ([A-Za-z_][\w.]*)\) AS TIMESTAMP\)\)")
_PG_STRING_TO_ARRAY = re.compile(r"\bSTRING_TO_ARRAY\(", re.I)
_PG_UPDATE_FROM = re.compile(
    r"\bUPDATE\s+(\S+)\s+AS\s+(\w+)\s+SET\s+(.+?)\s+FROM\s+(\S+)\s+AS\s+(\w+)\s+WHERE\s+(.+?)\s*$",
    re.I | re.S,
)


def _merge_from_update(m):
    # Only unqualified column names are allowed on the SET side of a Trino MERGE
    target, talias, sets, source, salias, cond = m.group(1), m.group(2), m.group(3), m.group(4), m.group(5), m.group(6)
    sets = re.sub(r"\b" + re.escape(talias) + r"\.", "", sets)
    return f"MERGE INTO {target} AS {talias} USING {source} AS {salias} ON ({cond}) WHEN MATCHED THEN UPDATE SET {sets}"
# Trino DELETE has no USING: DELETE FROM t r USING s c WHERE r.k = c.k -> DELETE FROM t WHERE k IN (SELECT c.k FROM s AS c)
_PG_DELETE_USING = re.compile(r"\bDELETE\s+FROM\s+(\S+)\s+(?:AS\s+)?(\w+)\s+USING\s+(\S+)\s+(?:AS\s+)?(\w+)\s+WHERE\s+([^;]+)", re.I)
_PG_GENSERIES_ALIAS = re.compile(r"\bgenerate_series\(([^()]*)\)\s+AS\s+(\w+)\((\w+)\)", re.I)
# Trino EXTRACT(DOW) is ISO 1..7 (Sunday=7); PG dow is 0..6 (Sunday=0)
_TRINO_EXTRACT_DOW = re.compile(r"\bEXTRACT\(DOW FROM ([\w.]+)\)")
_BARE_DECIMAL = re.compile(r"\bAS DECIMAL\)", re.I)
_JSON_CAST_EXTRACT = re.compile(r"JSON_EXTRACT_SCALAR\(CAST\(([\w.]+) AS JSON\), ")
_CORR_COUNT_UNNEST = re.compile(r"\(SELECT COUNT\(\*\) FROM UNNEST\(SPLIT\(((?:[^()]|\([^()]*\))*)\)\) AS (\w+)\((\w+)\) WHERE ((?:[^()]|\([^()]*\))*)\)")
_EQ_PAIR = re.compile(r"^\s*(\w+)\.(\w+)\s*=\s*(\w+)\.(\w+)\s*$")


def _delete_using_in(m):
    target, talias, source, salias, cond = m.group(1), m.group(2), m.group(3), m.group(4), m.group(5)
    cols_t, cols_s = [], []
    for pair in re.split(r"\s+AND\s+", cond.strip(), flags=re.I):
        p = _EQ_PAIR.match(pair)
        if not p:
            return m.group(0)
        a, ca, b, cb = p.groups()
        if a == talias and b == salias:
            cols_t.append(ca); cols_s.append(cb)
        elif a == salias and b == talias:
            cols_t.append(cb); cols_s.append(ca)
        else:
            return m.group(0)
    if not cols_t:
        return m.group(0)
    lhs = cols_t[0] if len(cols_t) == 1 else "(" + ", ".join(cols_t) + ")"
    sel = ", ".join(f"{salias}.{c}" for c in cols_s)
    return f"DELETE FROM {target} WHERE {lhs} IN (SELECT {sel} FROM {source} AS {salias})"
_DOUBLE_TYPE = re.compile(r"\bDOUBLE\b(?! PRECISION)")
_ARRAY_JOIN_DISTINCT = re.compile(
    r"ARRAY_TO_STRING\(ARRAY_SORT\(ARRAY_DISTINCT\(ARRAY_AGG\((" + _BAL_ARG + r")\)"
    r"(\s*FILTER\(WHERE (?:[^()]|\((?:[^()]|\([^()]*\))*\))+\))?\)\),\s*('[^']*'|" + _BAL_ARG + r")\)",
    re.I,
)


def _string_agg_distinct(m):
    # Group 2 is an optional FILTER clause; it must follow the aggregate call
    return "STRING_AGG(DISTINCT " + m.group(1) + ", " + m.group(3) + " ORDER BY " + m.group(1) + ")" + (m.group(2) or "")
_TRINO_DATE_ADD = re.compile(r"\bdate_add\(\s*'day'\s*,\s*(-?\d+)\s*,\s*(DATE '\d{4}-\d{2}-\d{2}')\s*\)")
_TO_HEX_MD5 = re.compile(r"\bTO_HEX\(MD5\((" + _BAL_ARG + r")\)\)")
_TRINO_REGEXP_LIKE = re.compile(r"\bregexp_like\s*\(\s*(" + _BAL_ARG + r")\s*,\s*(__SQLSEG\d+__)\s*\)", re.I)
_TRINO_JSON_SCALAR = re.compile(r"\bjson_extract_scalar\s*\(\s*(" + _BAL_ARG + r")\s*,\s*(__SQLSEG\d+__)\s*\)", re.I)
# TRY_CAST(x AS BIGINT) returns NULL on bad input; PostgreSQL has no TRY_CAST, so guard with a regex test
_TRINO_TRY_CAST = re.compile(r"\bTRY_CAST\s*\(\s*(" + _BAL_ARG + r")\s+AS\s+(BIGINT|INTEGER|INT)\s*\)", re.I)


def _try_cast_int(m):
    x, t = m.group(1).strip(), m.group(2).upper()
    return f"(CASE WHEN regexp_like(CAST({x} AS VARCHAR), '^\\s*[+-]?\\d+\\s*$') THEN CAST({x} AS {t}) END)"

_PLACEHOLDER = re.compile(r"__SQLSEG(\d+)__")


def _mask(script: str) -> tuple[str, list[str]]:
    """Replace string literals and comments with placeholders; return (masked, pieces)."""
    from sqlsplit import segments

    pieces: list[str] = []
    out: list[str] = []
    for seg in segments(script):
        if seg.kind == "code":
            out.append(seg.text)
        else:
            out.append(f"__SQLSEG{len(pieces)}__")
            pieces.append(seg.text)
    return "".join(out), pieces


def _unmask(text: str, pieces: list[str]) -> str:
    return _PLACEHOLDER.sub(lambda m: pieces[int(m.group(1))], text)


def _drop_with_options(text: str, option_keys: re.Pattern) -> str:
    """Remove WITH (...) option lists whose first option matches option_keys."""

    def repl(m: re.Match) -> str:
        return "" if option_keys.match(m.group(1)) else m.group(0)

    return _WITH_OPTIONS.sub(repl, text)


def _format_datetime(m: re.Match, pieces: list[str]) -> str:
    """Trino format_datetime(ts, 'joda') -> TO_CHAR(ts, 'pg'); the literal is rewritten in `pieces`."""
    idx = int(_PLACEHOLDER.fullmatch(m.group(2)).group(1))
    lit = pieces[idx]
    if not (lit.startswith("'") and lit.endswith("'") and len(lit) >= 2):
        return m.group(0)  # not a plain string literal: leave the call alone
    pieces[idx] = "'" + _JODA_TOKEN.sub(lambda t: _JODA_TO_PG[t.group(0)], lit[1:-1]) + "'"
    return f"TO_CHAR({m.group(1).strip()}, {m.group(2)})"


def _json_scalar(m: re.Match, pieces: list[str]) -> str:
    """Trino json_extract_scalar(x, '$.key') -> PostgreSQL (x::json ->> 'key') for a plain top-level key."""
    idx = int(_PLACEHOLDER.fullmatch(m.group(2)).group(1))
    key = re.fullmatch(r"'\$\.(\w+)'", pieces[idx])
    if key is None:
        return m.group(0)
    return f"({m.group(1).strip()}::json ->> '{key.group(1)}')"


def rewrite(script: str, direction: str) -> str:
    """Return `script` with storage/distribution clauses and catalog prefixes rewritten for `direction`."""
    masked, pieces = _mask(script)
    if direction == "gp2trino":
        masked = _GP_DISTRIBUTED.sub("", masked)
        masked = _GP_PARTITION.sub("", masked)
        masked = _drop_with_options(masked, _GP_STORAGE_KEYS)
        masked = _GP_TEMP_TABLE.sub("CREATE TABLE", masked)
        masked = _PG_DELETE_USING.sub(_delete_using_in, masked)
        # FROM generate_series(...) AS g(c): PG gives a scalar column, Trino UNNEST rejects g.c
        for _, _alias, _col in _PG_GENSERIES_ALIAS.findall(masked):
            masked = re.sub(r"\b" + _alias + r"\." + _col + r"\b", _alias, masked, flags=re.I)
    elif direction == "trino2gp":
        masked = _drop_with_options(masked, _TRINO_STORAGE_KEYS)
        masked = _ICEBERG_PREFIX.sub("", masked)
        masked = _TRINO_SPLIT.sub("STRING_TO_ARRAY(", masked)
        masked = _TRINO_FORMAT_DT.sub(lambda m: _format_datetime(m, pieces), masked)
        masked = _TRINO_MD5.sub(r"md5(\1)", masked)
        masked = _TRINO_REGEXP_LIKE.sub(r"(\1 ~ \2)", masked)
        masked = _TRINO_JSON_SCALAR.sub(lambda m: _json_scalar(m, pieces), masked)
        masked = _TRINO_TRY_CAST.sub(_try_cast_int, masked)
    return _unmask(masked, pieces)


def translate_statement(statement: str, read: str, write: str) -> str:
    """Return one statement transpiled by SQLGlot from dialect `read` to dialect `write`.

    Unsupported-feature checks are off (ErrorLevel.IGNORE), so constructs the target dialect
    lacks are emitted anyway. Several output statements are joined with semicolons; no output
    returns `statement` unchanged. SQLGlot errors propagate to the caller.
    """
    import sqlglot
    from sqlglot.errors import ErrorLevel

    out = sqlglot.transpile(statement, read=read, write=write, unsupported_level=ErrorLevel.IGNORE)
    text = ";\n".join(s for s in out if s.strip())
    return text or statement


def translate(script: str, direction: str) -> str:
    """Return `script` translated for `direction`: rule rewrite, then SQLGlot statement by statement.

    The rewritten script is split with sqlsplit.split_statements; a statement on which
    translate_statement raises is kept as written. The parts are joined with ";" and a blank line
    and end with ";"; a script without statements gives "". Raises KeyError for an unknown direction.
    """
    from sqlsplit import split_statements

    read, write = DIALECTS[direction]
    try:
        script = rewrite(script, direction)
    except Exception:  # noqa: BLE001 - rules are best effort, fall back to the source
        pass
    parts = []
    for statement in split_statements(script):
        try:
            parts.append(translate_statement(statement, read, write))
        except Exception:  # noqa: BLE001 - keep the statement on any transpiler error
            parts.append(statement)
    if direction == "gp2trino":
        # Trino has no date - integer operator: SQLGlot leaves "CAST('d' AS DATE) - N"; use date_add
        parts = [_DATE_MINUS.sub(r"date_add('day', -\2, CAST('\1' AS DATE))", p) for p in parts]
        # Trino md5 takes varbinary: SQLGlot emits TO_HEX(MD5(x)) or MD5(x); both need to_utf8
        parts = [_TO_HEX_MD5.sub(r"to_hex(md5(to_utf8(\1)))", p) for p in parts]
        parts = [_PG_MD5.sub(r"to_hex(md5(to_utf8(\1)))", p) for p in parts]
        # Trino has no age(): PG EXTRACT(YEAR|MONTH FROM AGE(a, b)) -> date_diff from b to a (month part is mod 12)
        parts = [_PG_AGE_YEAR.sub(r"date_diff('year', \2, \1)", p) for p in parts]
        parts = [_PG_AGE_MONTH.sub(r"(date_diff('month', \2, \1) % 12)", p) for p in parts]
        # PG age() month count = 12*dYear + dMonth - [day(end) < day(start)]; Trino date_diff('month') clamps month-end dates differently
        parts = [_AGE_MONTHS_PAIR.sub(lambda m: "((YEAR(" + m.group(2) + ") - YEAR(" + m.group(1) + ")) * 12 + (MONTH(" + m.group(2) + ") - MONTH(" + m.group(1) + ")) - (CASE WHEN DAY(" + m.group(2) + ") < DAY(" + m.group(1) + ") THEN 1 ELSE 0 END))", p) for p in parts]
        # PG UPDATE t AS a SET .. FROM s AS b WHERE cond -> Trino MERGE (Trino UPDATE has no alias or FROM)
        parts = [_PG_UPDATE_FROM.sub(_merge_from_update, p) for p in parts]
        # PG date - date is an integer (days); Trino gives interval day to second, which Iceberg cannot store
        parts = [_PG_DATE_MINUS_DATE.sub(r"date_diff('day', \2, CAST('\1' AS DATE))", p) for p in parts]
        # Trino has no LATERAL keyword before UNNEST and no string_to_array (split is the analogue)
        parts = [_PG_LATERAL_UNNEST.sub("UNNEST", p) for p in parts]
        parts = [_PG_STRING_TO_ARRAY.sub("SPLIT(", p) for p in parts]
        # PG CAST((DATE 'd' - INTERVAL 'N day') AS DATE): Trino's date - interval is a timestamp, which fails when cast; date_add keeps a DATE
        parts = [_PG_DATE_MINUS_INTERVAL.sub(r"date_add('day', -\2, CAST('\1' AS DATE))", p) for p in parts]
        # PG extract(epoch from (ts1 - ts2)): Trino timestamp - timestamp is an interval that cannot be cast to timestamp
        parts = [_PG_EPOCH_TS_DIFF.sub(r"date_diff('second', \2, \1)", p) for p in parts]
        # PG extract(dow) -> SQLGlot EXTRACT(DOW FROM x): Trino is ISO 1..7, PG is 0=Sunday
        parts = [_TRINO_EXTRACT_DOW.sub(r"(DAY_OF_WEEK(\1) % 7)", p) for p in parts]
        # PG ::numeric -> SQLGlot CAST(x AS DECIMAL): Trino bare DECIMAL is DECIMAL(38,0), which truncates ratios
        parts = [_BARE_DECIMAL.sub(r"AS DECIMAL(38, 10))", p) for p in parts]
        # PG attrs::json ->> key -> SQLGlot JSON_EXTRACT_SCALAR(CAST(x AS JSON), ...); trino sources use json_extract_scalar(x, ...) on the raw column
        parts = [_JSON_CAST_EXTRACT.sub(r"JSON_EXTRACT_SCALAR(\1, ", p) for p in parts]
        # Trino does not allow correlated subqueries over UNNEST: (SELECT COUNT(*) FROM UNNEST(SPLIT(a, s)) AS u(x) WHERE cond) -> CARDINALITY(FILTER(SPLIT(a, s), x -> cond))
        parts = [_CORR_COUNT_UNNEST.sub(lambda m: "CARDINALITY(FILTER(SPLIT(" + m.group(1) + "), " + m.group(3) + " -> " + m.group(4).replace(m.group(2) + "." + m.group(3), m.group(3)) + "))", p) for p in parts]
    if direction == "trino2gp":
        # SQLGlot maps Trino md5 to MD5_DIGEST (varbinary), which PostgreSQL lacks; the rule above emitted md5(x)
        parts = [_MD5_DIGEST.sub(r"MD5(\1)", p) for p in parts]
        # PostgreSQL target rejects MERGE (dialect gate): rewrite the SQLGlot MERGE to UPDATE ... FROM
        parts = [_MERGE_UPDATE.sub(r"UPDATE \1 AS \2 SET \6 FROM \3 AS \4 WHERE \5", p) for p in parts]
        # Trino sequence(DATE..) -> SQLGlot UNNEST(GENERATE_SERIES(..)); PG generate_series is a set, not an array, and yields timestamp
        parts = [_UNNEST_GENSERIES.sub(r"SELECT CAST(\1.\2 AS DATE) AS \3 FROM GENERATE_SERIES(\4) AS \5(\6)", p) for p in parts]
        # Trino day_of_week (ISO 1..7) -> PG ISO day of week (7 = Sunday); % 7 then matches Trino's Sunday = 0
        parts = [_DAYOFWEEK_ISO.sub(r"EXTRACT(ISODOW FROM \1)", p) for p in parts]
        # Trino lambda TRANSFORM(arr, x -> f(x)) -> PostgreSQL ARRAY(SELECT f(x) FROM UNNEST(arr) AS _tr(x))
        parts = [_TRINO_TRANSFORM.sub(lambda m: "ARRAY(SELECT " + m.group(3) + " FROM UNNEST(" + m.group(1) + ") AS _tr(" + m.group(2) + "))", p) for p in parts]
        # Trino year()/month()/day() -> PostgreSQL EXTRACT; Trino if(c, a, b) -> CASE
        parts = [_TRINO_DATE_PART.sub(lambda m: "EXTRACT(" + m.group(1).upper() + " FROM " + m.group(2) + ")", p) for p in parts]
        parts = [_TRINO_IF.sub(lambda m: "CASE WHEN " + m.group(1) + " THEN " + m.group(2) + " ELSE " + m.group(3) + " END", p) for p in parts]
        parts = [_ARRAY_LEN_SUBQ.sub(lambda m: "CASE WHEN " + m.group(2) + " IS NULL THEN NULL ELSE COALESCE(ARRAY_LENGTH(ARRAY(SELECT " + m.group(1) + " FROM UNNEST(" + m.group(2) + ") AS " + m.group(3) + "(" + m.group(4) + ")" + m.group(5) + "), 1), 0) END", p) for p in parts]
        parts = [_ARRAY_JOIN_SUBQ.sub(lambda m: "CASE WHEN " + m.group(2) + " IS NULL THEN NULL ELSE ARRAY_TO_STRING(ARRAY(SELECT " + m.group(1) + " FROM UNNEST(" + m.group(2) + ") AS " + m.group(3) + "(" + m.group(4) + ")), " + m.group(5) + ") END", p) for p in parts]
        # PostgreSQL has no type DOUBLE; NUMERIC has round(numeric, int), DOUBLE PRECISION does not
        parts = [_DOUBLE_TYPE.sub("NUMERIC", p) for p in parts]
        # Trino date_add('day', N, DATE 'd') left by SQLGlot -> (DATE 'd' + INTERVAL 'N day')
        parts = [_TRINO_DATE_ADD.sub(r"(\2 + INTERVAL '\1 day')", p) for p in parts]
        # array_join(array_sort(array_distinct(array_agg(x) FILTER(...))), sep) has no PG analogue; STRING_AGG(DISTINCT ...) gives the same set in sorted order (NULL on empty in both)
        parts = [_ARRAY_JOIN_DISTINCT.sub(_string_agg_distinct, p) for p in parts]
    return ";\n\n".join(parts) + (";\n" if parts else "")


def main() -> None:
    """Read the runner payload from stdin and print {"answer": ...} to stdout.

    Any error while reading or translating is swallowed: the answer is then the source script,
    or "" if the input could not be read.
    """
    answer = ""
    try:
        payload = json.load(sys.stdin)
        task = json.loads(payload["input"])
        answer = task.get("script", "")
        answer = translate(answer, task["direction"])
    except Exception:  # noqa: BLE001 - always produce a valid answer object
        pass
    sys.stdout.write(json.dumps({"answer": answer}, ensure_ascii=False))


if __name__ == "__main__":
    main()
