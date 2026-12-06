# SQLTR: SQL dialect translator grown on an evolution arena

Assignment B of the Agentic LLM Systems course (ITMO × DeepPavlov, fall 2026). Own topic, approved.

The solver translates multi-statement SQL scripts between PostgreSQL/Greenplum and Trino
on Iceberg, in both directions. A translation counts only if, executed on the target engine,
it produces the same output tables as the source script on the source engine across four
data states. The metric is fully programmatic, no LLM in judging. The solution was grown
by evolution on the DeepPavlov arena on top of a SQLGlot baseline.

## The result in one table

Main campaign `sqltr-c1`, finished Nov 20 (30 of 50 proposals, operator early stop at the
1.0 plateau; finalization and private by the arena; artifact —
[results/campaign/sqltr-c1-final-2026-11-20.json](results/campaign/sqltr-c1-final-2026-11-20.json),
analysis — [docs/evolution.md](docs/evolution.md)).

| Candidate | Train (500) | Public | **Private (200)** | Holdout (24) |
|---|---|---|---|---|
| Baseline (SQLGlot) | 0.064 | - | 0.060 | 0.042 (1/24) |
| **cand-30 (winner)** | 1.000 | 1.000 | **1.000** | **0.750** (18/24) |
| cand-29 | 0.968 | 0.985 | 0.965 | 0.750 |
| cand-27 | 0.946 | 0.975 | 0.955 | 0.750 |

Headline: **private 0.060 → 1.000 (×16.7) for $1.43 of researcher work** (Claude Haiku 5.5
Medium, ~$0.05 per candidate). Holdout — 12 hand-written pairs outside the generator —
**×18 with zero semantic errors**: every executed script produced correct tables, the 6
remaining failures are untrained constructs. The cand-27/cand-28 tie on private (0.955)
was resolved by solver time (121.0 s vs 126.9 s) — the arena's regular tie-break.

Train figures were measured on a VM (Nov 8, 2 vCPU / 8 GB) by execution on real PostgreSQL
and Trino: [summary](results/baseline/train/summary.json), [stand materials](results/stand/).
Self-check: all 250 train pairs and all 12 holdout pairs give equal results on both engines.
On holdout the baseline solves 1 of 12 gp2trino and 0 of 12 trino2gp
([summary](results/baseline/holdout/summary.json)). All measurements with explanations —
in [results/README.md](results/README.md).

## Bonus campaign c3: compositional world + blind feedback (Nov 21–22)

A harder curriculum on two axes at once ([ADR 0010](docs/adr/0010-campaign-v2-compositional.md),
[ADR 0011](docs/adr/0011-campaign-c3-blind.md)): the generator composes two scenarios into
one script, and the metric hides the failure class — a failing example reports only the
score. Result — [sqltr-c3-final-2026-11-22.json](results/campaign/sqltr-c3-final-2026-11-22.json).

| | c1 (easy world, labeled errors) | **c3 (compositional, blind)** |
|---|---|---|
| Limit used | 30/50 | 30/30 |
| Train best | 1.000 | 0.800 |
| Private | 1.000 (baseline 0.060) | **0.740** (baseline 0.065) |
| **Holdout (outside the generator)** | 0.750 | **0.917** (trino2gp 1.000) |
| Researcher cost | $1.43 | $1.25 |

Two findings: (1) blind feedback costs regressions and idle slots (0.49 → 0.32 on
`split-array`, flat hypothesis runs) — inside the distribution the evolution slowed down;
(2) **the harder textbook taught transfer better** — on the 12 hand-written pairs the c3
winner beat the c1 champion (0.917 vs 0.750) with zero semantic errors. The difficulty
probe on 750 fresh families
([report](results/campaign/v2-difficulty-probe-2026-11-21.json)) justifies the blind axis:
the c1 champion transfers into the compositional world at 0.931 (gp2trino 1.0 — no
overfitting), i.e. with full error diagnostics the world would have stayed a checklist.

## Status (Dec 5, 2026, before checkpoint 3) — assignment B complete

- **Skill B-8 packaged and proven** ([skill/](skill/)): a verbatim snapshot of the cand-30
  champion + human CLI (`translate.py`), the single dependency pinned (`sqlglot==30.27.0`).
  Plugged into an open-source harness (smolagents): on a natural-language task the agent
  itself calls the skill tool, and the translation is verified programmatically on both
  engines — all three NL-tasks give equal tables ([results/harness/](results/harness/)),
  including a real-world corpus script translated by a deepseek agent (6/6 compared
  SELECTs equal).
- **External corpus**: five real Greenplum scripts from public GitHub repos (window
  analytics, NLP bigrams, arrays/JSONB, DDL) run on both engines against the baseline —
  [results/corpus/summary.md](results/corpus/summary.md): the champions are exact with
  zero semantic errors, the baseline fails semantically on ROUND over bare DECIMAL
  (`121` instead of `120.5`); the uncovered classes are the roadmap.
- **Defense materials**: checkpoint-3 deck —
  [docs/chp3-presentation.html](docs/chp3-presentation.html) (generator:
  [make_chp3_presentation.py](docs/make_chp3_presentation.py), every figure comes from the
  JSON artifacts). Checkpoint-2 notes — [docs/chp2-2026-11-20.md](docs/chp2-2026-11-20.md).
- Five upstream issues filed against SQLGlot with engine-verified reproducers
  (#9513–#9517: invalid md5 rendering both directions, DAYOFWEEK_ISO missing in Postgres,
  date-literal minus integer, an umbrella of eight further gaps).
- Out of scope for the course deadline: growing the uncovered classes into generator
  templates and rules (the field material is systematized in the corpus summary).

## How it works

```mermaid
flowchart LR
    G[Generator: 14 templates,<br/>paired GP and Trino renders] --> I[instances.jsonl<br/>families, split]
    W[Synthetic warehouse,<br/>4 data states] --> E[(PostgreSQL 16<br/>Trino + Iceberg)]
    I --> R[References: source script<br/>on the source engine]
    E --> R
    R --> D[dataset.jsonl,<br/>arena format]
    D --> A[Arena: researchers<br/>improve the solver]
    S[Solver: SQLGlot baseline,<br/>then evolved by the arena] --> A
    M[Metric: execute on the target<br/>engine, compare table hashes] --> A
    E --> M
```

## Layout

File by file, with notes on what the researcher sees — in [docs/repo-map.md](docs/repo-map.md).

```
case/                  arena case
  metric/              metric package: metric.json, score.py, sqltr_metric/, tests
  dataset/             data description and split, generate.py
  campaign/            campaign conditions (draft before the campaign prep)
  ways/baseline/       starting candidate: SQLGlot, arena runner contract
  harness/             sqltr-program harness: runner adapter, sqltr-runner:1 image (ADR 0008)
  acceptance/          synthetic arena deployment acceptance (19 checks), candidate cost
  deploy/              evaluators on one VM: operator.env, arena.sh
  researcher/          researcher image with Hermes, model gateway with spend limit, no-spend rehearsal (ADR 0007)
sqltr/                 generator, warehouse, references, local runner (python -m sqltr)
stand/                 docker compose: PostgreSQL 16 + Trino 483/Iceberg, VM scripts
docs/                  domain.md, arena.md, adr/, evolution.md, solution.md, talk.md
skill/                 the packaged skill: SKILL.md, scripts (verbatim champion + CLI), harness, tests
results/               measurement summaries; raw logs in results/**/raw (outside git)
operator/              seeds and public/private data (outside git, operator only)
```

## Reproducing

Locally (PostgreSQL only; the Trino part is skipped):

```bash
pip install -e . pytest
export SQLTR_PG_HOST=127.0.0.1                      # sqltr_admin owns the sqltr database
python -m sqltr --local setup-pg
python -m sqltr --local load-states --engine postgres
python -m pytest -q                                   # 80 tests: metric (incl. cheating solvers), generator, harness, holdout, model gateway, docstrings
python -m sqltr build-dataset --split train --families 250 --seed 20261101 --out data/train
python -m sqltr --local build-references --split-dir data/train
python -m sqltr --local run-local --split-dir data/train --directions trino2gp --no-cache --out results/local/train-trino2gp
```

On a VM (full stand, both directions):

```bash
bash stand/vm-setup.sh          # once: Docker, uv
cp stand/.env.example stand/.env && nano stand/.env
bash stand/bootstrap.sh         # stand, data, Trino references, self-check, baseline, tests
```

The operator generates public and private with secret seeds from `operator/seeds.json`
(the directory is outside git):

```bash
mkdir -p operator && python -c "import json, secrets; print(json.dumps({'public': secrets.randbits(62), 'private': secrets.randbits(62), 'secret': secrets.token_hex(16)}))" > operator/seeds.json
python -m sqltr build-dataset --split public  --families 100 --seed-file operator/seeds.json --exclude data/train/instances.jsonl --out operator/public
python -m sqltr build-dataset --split private --families 100 --seed-file operator/seeds.json --exclude data/train/instances.jsonl operator/public/instances.jsonl --out operator/private
```

Synthetic arena acceptance (brings up train/public/private, runs a mini-campaign to private):

```bash
python case/acceptance/run.py --arena /opt/arena --work /tmp/sqltr-accept --runner-image sqltr-runner:1 --local
```

Local run of Nov 4, PostgreSQL only: 19/19 checks ([report](results/acceptance/local-2026-11-04.json)).
On the VM Nov 8 with Trino and both directions: 19/19 in 302 s
([report](results/acceptance/vm-2026-11-08.json)). VM deployment — [case/deploy/README.md](case/deploy/README.md).

The skill itself runs anywhere with one pinned dependency:

```bash
cd skill && python -m venv .venv && .venv/bin/pip install -r requirements.txt
.venv/bin/python scripts/translate.py --from greenplum --to trino script.sql
```

## Models

Arena researchers and the solver's LLM fallback: Claude Haiku 5.5, effort Medium (chosen by
the Nov 20 measurements: ~$0.04 per candidate vs a non-working Max,
[ADR 0007](docs/adr/0007-models.md)). The Artificial Analysis index is 36 for Haiku 5.5 and
32 for DeepSeek V4.1 Flash (checked Oct 31, 2026), so course rule 0-1 is satisfied. The main
campaign runs a model-free solver; the LLM harness is attached after the gateway acceptance.
All researcher model calls go through a custom gateway with a spend limit: only the gateway
holds the key. The chain was verified incrementally: a rehearsal with a fake provider
([report](results/researcher/rehearsal-2026-11-08.json)), a real call
([real_check](results/researcher/real-check-2026-11-20.json)), a capped test
([report](results/researcher/capped-test-2026-11-20.json)), the live campaign
([interim](results/campaign/sqltr-c1-interim-2026-11-20.json)). The skill's harness agent
is model-agnostic: the packaged NL-tasks ran with deepseek via a LiteLLM gateway.

## Arena

The arena is pinned by the SHA-256 of its archive
`18519eee87328febd8f3f7ea772705bdf2400fbd4610ff9cb05adcc3a8c8a687`; the arena code is not
copied into the repository ([ADR 0001](docs/adr/0001-arena-pin.md)). How we understand the
arena and how the case maps onto its contract — in [docs/arena.md](docs/arena.md).
