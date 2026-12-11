# Roadmap

Status as of 2026-12-11. Phases follow `docs/PROJECT_PLAN.md`.

## 0.10.1 - core-engine correctness pass (done)

- Claim linking is shared by `assess` and `run`; RC17 no longer fires against
  a claim that the execution just matched.
- Install now precedes data preparation; `--plan-only` is a review step for
  both curated and inferred recipes.
- Metric comparison normalises fraction/point units in both directions.
- Input acquisition rejects tar traversal; PDF detection reads the payload;
  LLM dataset suggestions must cite evidence shown in the prompt.

## Phase 1 - core reproduction engine (in progress)

| Item | Status |
|---|---|
| Paper ingest (LaTeX, Markdown, HTML, PDF via extra) | done |
| Claim ledger with paper locations | done |
| Repository scan and 17 static rules | done |
| Recipe format and three backends | done; docker verified on the DistilBERT case (same metric as venv) |
| Command recording, failure taxonomy | done |
| Metric extraction and comparison | done |
| Five-state reproduction status | done |
| Consistency audit (paper vs code) | first version, 6 parameter families |
| Report: Markdown + JSON + artifacts | done |
| Case that reproduces (DistilBERT / SST-2) | **done** |
| Case that fails honestly (MIMIC-III / ENV_CONFLICT) | **done** |
| Automatic plan inference | works on conventional repositories, refuses otherwise |
| BLOCKED path exercised by a real case (missing weights at runtime) | not yet - only unit tested |

**Exit criterion:** two real cases, one success and one honest failure, both
committed with artifacts. One of the two must run from an inferred plan.

## Phase 2 - autonomous planning and repair

- **Done:** config-driven plan inference - an entry point that takes
  `--config` is paired with the config the release ships, and beats the bare
  `run.py` candidate.
- **Done:** bounded repair for `ENV_CONFLICT` dead pins and missing directories;
  each attempt is a separate run, each edit kept as a patch and a backup, and
  the checkout is restored afterwards.
- **Done:** the report labels repaired numbers as coming from the repaired
  attempt, never as the original.
- **Next:** API-rename repair (`cannot import name X from Y`), which needs a
  symbol map and is not safe to guess yet.

## Phase 3 - evaluation system

- **Done:** multi-seed execution. `recipe.seeds` repeats the evaluation and
  the report shows mean, standard deviation, per-seed values, and whether the
  spread is small relative to the tolerance.
- **Done:** consistency audit covers ten families, including cropping/resize
  size, metric averaging (macro vs micro F1), dataset split, and per-channel
  normalisation constants.
- **Done:** the report ends with an explicit recommendation - `USE`,
  `USE_WITH_CONDITIONS`, `DO_NOT_USE` or `CANNOT_ASSESS` - plus the conditions
  attached to it and the machine-hours of keeping the baseline in a comparison
  table.

## Phase 4 - surfaces (done, first version)

- **Done:** MCP server over stdio with `assess_paper`, `list_runs`, `get_run`,
  `get_report`. Execution is intentionally not exposed.
- **Done:** read-only web view: run index, rendered report, `/api/runs`,
  path-checked and bound to `127.0.0.1`.
- **Next:** a task/queue surface, live logs, and a comparison chart.

## Phase 5 - domains

One adapter per vertical, each with a real case before the adapter counts as
done: time series anomaly detection, CV classification, GNN node classification,
NLP classification, scientific ML regression.

## Phase 6 - release

- Benchmark of 20 releases with human labels, published with the tool.
- Packaging, install guide, contribution guide, issue templates.
- A published precision/recall figure for the verdict itself.
