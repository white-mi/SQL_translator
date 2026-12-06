"""Field case: run the skill on a real Greenplum notebook and compare with the manual port (B-9, PR triage).

Reads two notebook YAMLs - the original gp version and the manual dlh/Trino port - extracts the
working gp steps (shebang "gp", enabled, not fully commented), translates each with the skill's
CLI, and classifies how the skill's output compares to the manual port on a fixed list of
construct classes. The report is written as JSON next to the inputs (raw, private) and a
SANITIZED markdown summary is printed to stdout: every schema.table name is replaced with a
placeholder before printing. Raw files never enter git; only the sanitized summary does.

Usage: .venv/bin/python field_case.py <gp_notebook.yaml> <dlh_notebook.yaml> [--translate]
Without --translate the script reuses existing out/field_step_*.sql files.
"""

from __future__ import annotations

import json
import re
import subprocess
import sys
from pathlib import Path

import yaml

HERE = Path(__file__).resolve().parent
OUT = HERE / "out"

# Construct classes tracked in the comparison: label -> regex over the ORIGINAL gp step text.
# "skill_rule" says whether the solver has a rule for the class (from docs/solution.md).
CLASSES = [
    ("distributed_by", r"\bDISTRIBUTED\s+BY\b", True),
    ("date_minus_date", r"[\w.]+\s*-\s*[\w.]+", True),  # refined below by context checks
    ("interval_literal", r"INTERVAL\s+'[^']*'", False),
    ("date_part_over_expr", r"date_part\s*\(", False),
    ("double_colon_cast", r"::\w+", False),
    ("analyze_stmt", r"\banalyze\b", False),
    ("grant_stmt", r"\bGRANT\b", False),
    ("bare_date_literal_cmp", r"[<>=]\s*'\d{4}-\d{2}-\d{2}'", False),
    ("schema_rename", r"\bprod_v_\w+\.", False),
    ("inline_comment", r"--", False),
]
DATE_ARITH = re.compile(r"[\w.\"()]+\s*-\s*[\w.\"()]+")
DATE_DIFF = re.compile(r"date_diff\s*\(", re.I)


def load_steps(path: Path, shebang: str) -> list[dict]:
    """Return enabled, non-empty notebook steps of one shebang kind, in file order."""
    notebook = yaml.safe_load(path.read_text(encoding="utf-8"))
    steps = []
    for para in notebook.get("paragraphs", []):
        if para.get("shebang") != shebang or not para.get("isEnabled"):
            continue
        code = para.get("code", "")
        if not code.strip():
            continue
        # a step whose every non-blank line is a comment carries no executable SQL
        body = [l for l in code.splitlines() if l.strip() and not l.strip().startswith("--")]
        if not body:
            continue
        steps.append({"sid": para.get("sid"), "title": para.get("title", ""), "code": code})
    return steps


def translate_step(code: str, index: int) -> str:
    """Translate one gp step with the skill CLI and return the Trino text."""
    src = OUT / f"field_step_{index:02d}_gp.sql"
    src.write_text(code, encoding="utf-8")
    dst = OUT / f"field_step_{index:02d}_trino.sql"
    result = subprocess.run(
        [sys.executable, str(HERE.parent / "scripts" / "translate.py"),
         "--from", "greenplum", "--to", "trino", str(src)],
        capture_output=True, text=True, timeout=120)
    if result.returncode != 0:
        raise SystemExit(f"translate failed on step {index}: {result.stderr}")
    dst.write_text(result.stdout, encoding="utf-8")
    return result.stdout


def pair_steps(gp_steps: list[dict], dlh_steps: list[dict]) -> list[tuple[dict, dict | None]]:
    """Pair gp steps with dlh steps by title (the manual port keeps the step titles)."""
    by_title = {s["title"].strip(): s for s in dlh_steps}
    return [(s, by_title.get(s["title"].strip())) for s in gp_steps]


def classify(gp_code: str, skill_out: str, manual: str | None) -> dict:
    """Classify each construct class: did the skill rewrite it, and what did the manual port do."""
    verdicts = {}
    for label, pattern, has_rule in CLASSES:
        in_gp = re.search(pattern, gp_code, re.I) is not None
        if not in_gp:
            continue
        if label == "date_minus_date":
            hits = [m for m in DATE_ARITH.findall(gp_code)]
            skill_rewrote = bool(hits) and len(DATE_DIFF.findall(skill_out)) >= len(
                DATE_DIFF.findall(gp_code))
        else:
            remaining = re.search(pattern, skill_out, re.I)
            skill_rewrote = remaining is None
        manual_rewrote = None
        if manual is not None:
            if label == "inline_comment":
                manual_rewrote = "--" not in manual
            else:
                manual_rewrote = re.search(pattern, manual, re.I) is None
        verdicts[label] = {
            "skill_rule_exists": has_rule,
            "skill_rewrote": skill_rewrote,
            "manual_rewrote": manual_rewrote,
        }
    return verdicts


def sanitize(text: str, mapping: dict[str, str]) -> str:
    """Replace every schema.table token found in the source notebooks with a placeholder."""
    for real, placeholder in mapping.items():
        text = text.replace(real, placeholder)
    return text


def build_placeholder_mapping(texts: list[str]) -> dict[str, str]:
    """Map each schema.table name appearing in the notebooks to schema_N.table_M placeholders."""
    mapping: dict[str, str] = {}
    seen_schemas: dict[str, int] = {}
    found = set()
    for text in texts:
        found.update(re.findall(r"\b[a-z][a-z0-9_]*\.[a-z][a-z0-9_]*\b", text.lower()))
    for name in sorted(found):
        schema = name.split(".")[0]
        n = seen_schemas.get(schema, 0) + 1
        seen_schemas[schema] = n
        idx = list(sorted(set(s for s in found if s.split(".")[0] == schema))).index(name) + 1
        mapping[name] = f"schema_{schema[:2]}{idx}.table_{idx}"
    return mapping


def main(argv: list[str]) -> int:
    """Run the field case comparison and print the sanitized markdown summary."""
    args = [a for a in argv if not a.startswith("--")]
    do_translate = "--translate" in argv
    if len(args) != 2:
        print(__doc__)
        return 2
    gp_path, dlh_path = (Path(a) for a in args)
    gp_steps = load_steps(gp_path, "gp")
    dlh_steps = load_steps(dlh_path, "dlh_trino")
    OUT.mkdir(exist_ok=True)

    rows = []
    for i, (gp, dlh) in enumerate(pair_steps(gp_steps, dlh_steps), start=1):
        out_file = OUT / f"field_step_{i:02d}_trino.sql"
        skill_out = translate_step(gp["code"], i) if do_translate else out_file.read_text(encoding="utf-8")
        rows.append({
            "step": i,
            "title": gp["title"],
            "gp_chars": len(gp["code"]),
            "skill_out_chars": len(skill_out),
            "manual_present": dlh is not None,
            "verdicts": classify(gp["code"], skill_out, dlh["code"] if dlh else None),
        })
        (OUT / f"field_step_{i:02d}_manual.sql").write_text(dlh["code"] if dlh else "", encoding="utf-8")

    report = {"source": gp_path.name, "steps": rows}
    (OUT / "field_report.json").write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")

    all_text = [s["code"] for s in gp_steps] + [s["code"] for s in dlh_steps]
    mapping = build_placeholder_mapping(all_text)
    print(sanitize(json.dumps(rows, ensure_ascii=False, indent=2), mapping))
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
