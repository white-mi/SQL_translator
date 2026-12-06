"""Open-source harness (smolagents) running the skill on a natural-language task (B-8.2).

The agent gets an NL task like "translate this Greenplum script to Trino" and must call the
`translate_sql` tool, which is a thin wrapper over the skill's CLI (`../scripts/translate.py`,
the arena-grown cand-30 solver). The harness proves the agent discovers and uses the skill and
returns a valid result; the programmatic check of that result lives in `check.py` (B-8.3).

Usage: .venv/bin/python agent.py tasks/01_gp2trino.md
The model and its credentials come from harness/.env (LITELLM_MODEL, LITELLM_API_BASE,
LITELLM_API_KEY), which git ignores; the skill itself stays model-agnostic.
"""

from __future__ import annotations

import os
import subprocess
import sys
from pathlib import Path

from smolagents import CodeAgent, LiteLLMModel, tool

HERE = Path(__file__).resolve().parent
SKILL_CLI = HERE.parent / "scripts" / "translate.py"
ENV_FILE = HERE / ".env"
DEFAULT_MODEL = "deepseek/deepseek-chat"  # overridable via LITELLM_MODEL in harness/.env


def load_env(path: Path) -> None:
    """Apply `KEY=VALUE` lines from `path` into the environment without overriding real values."""
    if not path.exists():
        return
    for line in path.read_text(encoding="utf-8").splitlines():
        line = line.strip()
        if line and not line.startswith("#") and "=" in line:
            key, value = line.split("=", 1)
            os.environ.setdefault(key.strip(), value.strip())


@tool
def translate_sql(script_path: str, source_dialect: str, target_dialect: str, output_path: str) -> str:
    """Translate a SQL script between PostgreSQL/Greenplum and Trino (Iceberg), preserving results.

    This is the packaged skill "sql-dialect-translate" (grown on the DeepPavlov arena,
    campaign sqltr-c1 winner). Unrecognized constructs pass through untranslated instead of
    failing; see the skill's SKILL.md for the honest limits.

    Args:
        script_path: path to the SQL script file to translate (several statements, `;`-separated).
        source_dialect: dialect of the input: "postgres", "greenplum" or "trino".
        target_dialect: dialect of the output: "postgres", "greenplum" or "trino".
        output_path: path where the translated script will be written.

    Returns:
        A short status line: either "translated <path> (<from> -> <to>) into <out>" or the failure.
    """
    cmd = [sys.executable, str(SKILL_CLI), "--from", source_dialect,
           "--to", target_dialect, script_path]
    result = subprocess.run(cmd, capture_output=True, text=True, timeout=120)
    if result.returncode != 0:
        return f"translate_sql failed (exit {result.returncode}): {result.stderr.strip()}"
    Path(output_path).write_text(result.stdout, encoding="utf-8")
    return f"translated {script_path} ({source_dialect} -> {target_dialect}) into {output_path}"


KNOWN_PROVIDERS = ("openai/", "anthropic/", "deepseek/", "azure/", "bedrock/", "vertex_ai/", "watsonx/")


def resolve_model_id() -> str:
    """Return the litellm model id, prefixed with `openai/` when a custom base URL needs routing.

    A self-hosted or gateway endpoint (LITELLM_API_BASE) speaks the OpenAI protocol for whatever
    model name it serves, and litellm routes such names only under the `openai/` provider prefix.
    """
    model = os.environ.get("LITELLM_MODEL", DEFAULT_MODEL)
    if os.environ.get("LITELLM_API_BASE") and not model.startswith(KNOWN_PROVIDERS):
        return "openai/" + model
    return model


def build_agent() -> CodeAgent:
    """Assemble the CodeAgent with the skill as its only tool; model comes from the environment."""
    model = LiteLLMModel(
        model_id=resolve_model_id(),
        api_base=os.environ.get("LITELLM_API_BASE") or None,
        api_key=os.environ.get("LITELLM_API_KEY") or None,
    )
    return CodeAgent(tools=[translate_sql], model=model, additional_authorized_imports=[])


def main(argv: list[str]) -> int:
    """Run the task file given in argv (markdown with the NL assignment), print the final answer."""
    if len(argv) != 1 or not Path(argv[0]).exists():
        print(__doc__)
        return 2
    load_env(ENV_FILE)
    task = Path(argv[0]).read_text(encoding="utf-8")
    agent = build_agent()
    answer = agent.run(task, max_steps=30)
    print("\n=== FINAL ANSWER ===")
    print(answer)
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
