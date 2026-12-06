# Results

Unless stated otherwise, every number below was measured on Nov 8 on a VM (2 vCPU, 8 GB
RAM) by execution on real PostgreSQL 16.4 and Trino 483. Score is the share of examples
where all output tables matched the reference across all four data states.

Measurements before Nov 11 used the `sqltr-metric-v1` metric. Version `sqltr-metric-v2`
differs in one rule: a script that exceeds the executor temp-file limit in PostgreSQL
(`temp_file_limit`, 1 GB) scores 0 — like a script over the memory limit in Trino —
instead of failing the run as an infrastructure error. No answer in these measurements
hit the limit, so the numbers are the same.

Campaign `sqltr-c1` finished Nov 20: winners cand-30/cand-29/cand-27; **private
1.000 / 0.965 / 0.955 vs 0.060 for the baseline**, holdout 0.750 for all three vs 0.042 —
the outcome in [campaign/sqltr-c1-final-2026-11-20.json](campaign/sqltr-c1-final-2026-11-20.json),
the analysis in [docs/evolution.md](../docs/evolution.md).

## The essentials

| What | Result | File |
|---|---|---|
| Baseline on train, total | **0.064** (32 of 500) | [baseline/train/summary.json](baseline/train/summary.json) |
| Baseline on train, gp2trino | **0.012** (3 of 250) | same |
| Baseline on train, trino2gp | **0.116** (29 of 250) | same |
| Baseline on holdout, total | **1 of 24** (gp2trino 1 of 12, trino2gp 0 of 12) | [baseline/holdout/summary.json](baseline/holdout/summary.json) |
| Self-check: paired renders give equal results on both engines | train 250 of 250, holdout 12 of 12 | [stand/self_check.json](stand/self_check.json), [stand/holdout_self_check.json](stand/holdout_self_check.json) |
| Train references | 500 built, 0 skipped, 685 s | [stand/references_report.json](stand/references_report.json) |
| Arena deployment acceptance | 19 of 19 in 302 s | [acceptance/vm-2026-11-08.json](acceptance/vm-2026-11-08.json) |
| A candidate with reference translations through the arena, 500 examples | exactly **1.0** in 17 minutes: the chain is correct end to end | [stand/full-train-2026-11-08.json](stand/full-train-2026-11-08.json) |
| Baseline through the arena, 500 examples | 0.064 in 11 minutes, the same number as without the arena; a rerun with the metric cache — 9 minutes | same |
| Full-dress rehearsal with a fake model provider | 22 of 22, the agent fit in ~200 MB | [researcher/rehearsal-2026-11-08.json](researcher/rehearsal-2026-11-08.json) |
| First real model call through the gateway (`real_check.py`) | 8 of 8, prompt caching works, $0.002 | [researcher/real-check-2026-11-20.json](researcher/real-check-2026-11-20.json) |
| Capped researcher test on the real Haiku 5.5 | finished the search on its own: 2 candidates for $0.076, ~$0.04 per candidate | [researcher/capped-test-2026-11-20.json](researcher/capped-test-2026-11-20.json) |
| Campaign `sqltr-c1` (interim, Nov 20) | 15/50 proposals, train 0.064 → **0.706**, AUC/50 0.141 | [campaign/sqltr-c1-interim-2026-11-20.json](campaign/sqltr-c1-interim-2026-11-20.json) |
| **Campaign `sqltr-c1` — final** | 30/50, train/public/private **1.000** (winner cand-30), AUC/50 0.413, $1.43 | [campaign/sqltr-c1-final-2026-11-20.json](campaign/sqltr-c1-final-2026-11-20.json) |
| Compositional-world difficulty probe (operator, 750 families) | the c1 champion at 0.931 (gp2trino 1.0), baseline 0.047 | [campaign/v2-difficulty-probe-2026-11-21.json](campaign/v2-difficulty-probe-2026-11-21.json) |
| **Campaign `sqltr-c3` (blind) — final** | 30/30, private **0.740** vs 0.065, holdout **0.917**, AUC/30 0.519, $1.25 | [campaign/sqltr-c3-final-2026-11-22.json](campaign/sqltr-c3-final-2026-11-22.json) |
| Baseline on private (operator) | 0.060 — the split distributions are the same | same |
| Winners on holdout (operator) | 0.750 for all three; 6 failures are untrained constructs, 0 semantic | same |

## A approach probe outside the campaigns

A sub-agent on Claude Haiku 5.5 inside the researcher container, 3 candidates, train only.
This is not the project's outcome: a separate journal, the candidates did not enter the
campaign. Analysis and limits — in [docs/poc.md](../docs/poc.md), data — in
[poc/poc-2026-11-08.json](poc/poc-2026-11-08.json). Note: `c1`–`c3` here are the probe's
own candidate ids, unrelated to the campaign ids used elsewhere.

| Candidate | Full train (500) | gp2trino | trino2gp | Holdout (24) |
|---|---|---|---|---|
| baseline | 0.064 | 3/250 | 29/250 | 1/24 |
| c1 | 0.288 | 59/250 | 85/250 | 12/24 |
| c2 | 0.352 | 91/250 | 85/250 | 12/24 |
| c3 | **0.402** | 116/250 | 85/250 | **13/24** |

The agent's work took 12 minutes and 28 model calls, about $0.044 at API prices, or
$0.015 per candidate — computed from the sub-agent's journal, not a bill.

## The capped researcher test on the real model

Nov 20, rehearsal root, the real Claude Haiku 5.5 through the gateway, effort Medium, a
$2 gateway limit, a 2-solution journal. The researcher finished the search on its own in
a single run (~30 minutes): registered the baseline as the anchor, produced the first
descendant (`gp-ddl-strip`, 0.196 on train) and left a final report. Spend $0.076 by the
gateway journal (~$0.04 per candidate, a 50-candidate projection ~$1.9), not a single
prompt over the 100k threshold, peak memory 169 MB. The test's candidates and hints did
not enter the campaign. A probe at Max effort the same evening turned out unworkable
(22–128k output tokens per reasoning call) — the analysis in ADR 0007, the data in
[researcher/capped-test-2026-11-20.json](researcher/capped-test-2026-11-20.json).

## Why the baseline is so low

`sql_error` on 444 of 468 failing examples, the `MERGE` gate for Greenplum on 21, table
mismatches on 3. The breakdown by template and divergence class is in the
[summary](baseline/train/summary.json), the analysis in [docs/domain.md](../docs/domain.md).

## What lives where

| Directory | Inside |
|---|---|
| `baseline/train/` | SQLGlot baseline on train, both directions: score, breakdown by template and divergence class, failure causes, timing |
| `baseline/holdout/` | The same on the 12 hand-written pairs outside the generator |
| `stand/` | Stand evidence: self-check, references, the `bootstrap.sh` log, the candidate cost measurement |
| `acceptance/` | Arena deployment acceptance: on the VM with Trino, and a local PostgreSQL-only run of Nov 4 |
| `researcher/` | Reports of the fake-provider rehearsal, the first real-model check (`real_check.py`) and the capped researcher test |
| `campaign/` | Interim summaries of the running campaign `sqltr-c1`: the curve, AUC, cost |
| `poc/` | The numbers of the out-of-campaign approach probe |
| `archive/2026-11-04-local/` | The first measurements without Trino, superseded by the stand measurements, see below |

## Archive

`archive/2026-11-04-local/` holds the Nov 4 measurements made locally on a single
PostgreSQL. They remain as history and are no longer used:

- `baseline-gp2trino-offline.json` — an offline gp2trino estimate from before Trino
  existed: an upper bound of 0.024 by translations without Greenplum constructs. The real
  measurement gave 0.012.
- `baseline-trino2gp-summary.json` — trino2gp on PostgreSQL with paired-render references:
  0.116; the real measurement gave the same number.
- `holdout-baseline-trino2gp-summary.json` — holdout, trino2gp only: 0 of 12; the real
  measurement gave the same number.

Per-example raw results live in `raw/` and never enter git. Every number in these
summaries is reproducible with the commands from [README](../README.md) and
[stand/README.md](../stand/README.md).
