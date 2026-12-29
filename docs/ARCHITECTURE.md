# Architecture

## One sentence

> Paper claim -> code location -> command that ran -> log line -> measured value
> -> delta -> judgement, with every arrow openable.

Everything below serves that chain.

## Layers

```
             ┌─────────────────────────────────────────────┐
   entry     │  CLI (assess/run/batch/tasks)  MCP  Web     │
             └───────────────────┬─────────────────────────┘
                                 │ same engine, no duplicated logic
             ┌───────────────────▼─────────────────────────┐
   control   │ orchestrator: task states, events, retries   │
             │ diagnosis: classify -> patch -> validate     │
             └───────────────────┬─────────────────────────┘
                                 │
             ┌───────────────────▼─────────────────────────┐
   case      │ execute.case.run_case                       │
             │ acquire -> adapt -> plan -> execute -> audit │
             │ -> compare -> status -> viability -> eval    │
             └───┬─────────┬──────────┬─────────┬──────────┘
                 │         │          │         │
   domain    ┌───▼───┐ ┌───▼────┐ ┌───▼────┐ ┌──▼────────┐
   modules   │ingest │ │ extract│ │  plan  │ │ adapters  │
             │paper  │ │ claims │ │ infer  │ │ 5 verticals│
             │repo   │ │        │ │        │ │  audit    │
             └───────┘ └────────┘ └────────┘ └───────────┘
                 │         │          │         │
   execution  ┌──▼─────────▼──────────▼─────────▼───────┐
              │ execute.runner  +  backends              │
              │ local venv | conda | docker              │
              └───┬──────────────────────┬───────────────┘
                  │                      │
   scoring    ┌──▼────────┐   ┌─────────▼──────┐   ┌────────────┐
              │ risk rules │   │ compare/status │   │ evaluation │
              └────────────┘   └────────────────┘   └────────────┘
```

## Module map

| Path | Responsibility | Invariant |
|---|---|---|
| `ingest/paper.py` | LaTeX/Markdown/HTML/PDF -> sections + tables | never invent a row that is not in the source |
| `ingest/repo.py` | walk the checkout, collect pointers | never execute repository code |
| `extract/claims.py` | numbers with meaning -> claim ledger | every claim carries a paper location |
| `plan/infer.py` | derive a recipe from README/entry points | refuse rather than guess |
| `execute/recipe.py` | the only thing that may be executed | declarative, reviewable, serialisable |
| `execute/backends.py` | isolated environments | no global installs, caches inside the run dir |
| `execute/runner.py` | run commands, record everything | a conclusion may not precede the log |
| `execute/parse.py` | metrics out of output | explicit regex beats heuristics |
| `execute/compare.py` | paper vs measured | unit normalisation is explicit |
| `execute/repair.py` | bounded environment repair | never touches model or training logic |
| `execute/queue.py` | shared durable background job queue | fixed argv only; logs and events are persisted |
| `execute/status.py` | five-state verdict | no evidence is not a negative result |
| `execute/viability.py` | should this be a baseline | dimensions are independent and named |
| `agents/` | nine deterministic role agents | structured results; no arbitrary shell |
| `adapters/` | five adapters that identify, collect, evaluate and compare | never invent commands or metrics |
| `audit/config_audit.py` | paper hyperparameters vs code | quotes both sides; AST defaults fill gaps |
| `risk/rules.py` | 17 static checks | pure functions of the scan |
| `verdict/score.py` | static R0-R3 | documented in RUBRIC.md and tested |
| `orchestrator/` | durable task states and events | every transition is recorded |
| `diagnosis/` | extended failure taxonomy and bounded patches | reviewed symbol map only; no algorithm edits |
| `evaluation/` | six-dimensional research reference score | reproducibility and academic value are independent |
| `mcp_server.py` | JSON-RPC over stdio | read-only by default; execution submits to the queue with opt-in + confirmation |
| `webapp.py` | localhost run/task/queue/comparison view | no arbitrary commands; jobs are validated queue submissions |
| `llm/client.py` | optional prose | may never introduce a fact |

## Data flow of one run

```
paper.html ──load_paper──► PaperDoc {sections, tables}
                              │
                              ├─extract_claims──► [Claim]  (paper location)
                              └─audit──► [ParamCheck] (paper value, code value)
repo/ ─────scan_repo────► RepoScan {files, manifests, entry points, refs}
                              │
recipe.json / infer_recipe ───┴──► Recipe {install, data, eval_cmd, metric}
                                        │
                                   execute_recipe
                                        │
                              artifacts/*.log + run.json + commands.jsonl
                                        │
                        extract_metrics ─┴─► {metric: value}
                                        │
                       compare_claims ────┴─► [ClaimOutcome]  MATCH/CLOSE/MISMATCH/NOT_RUN
                                        │
                  reproduction_status ────┴─► REPRODUCED | PARTIALLY | NOT | BLOCKED | INSUFFICIENT
                                        │
                     assess_viability ────┴─► 5 dimensions + recommendation
                                        │
                              render_run_markdown ──► run_report.md
```

## Core records

| Record | Holds | Why it exists |
|---|---|---|
| `Claim` | metric, value, dataset, role, paper evidence, level | the interface between paper and code |
| `Recipe` | install/data/eval commands, metric, tolerances, budget | the only executable unit |
| `RunResult` | status, failure kind, metrics, commands, duration, disk | makes the run auditable after the fact |
| `ClaimOutcome` | paper value, measured value, delta, status | the comparison, never a rounding |
| `Viability` | five dimensions + recommendation | separates "reproducible" from "usable" |
| `ParamCheck` | paper value, code value, both locations | the consistency audit |

## Why the engine has no web framework

The engine's output is a directory: `run_report.md`, `results.json`,
`artifacts/*.log`. A UI is a viewer over that directory. Building the viewer
first produces a product that looks finished and cannot answer a single
question; building the directory first means every surface later is a thin
adapter.

## Extension points

- **New rule** - `risk/rules.py`, register in `RULES`, test, document in RUBRIC.
- **New paper format** - `_parse_x` returning `PaperDoc`; nothing downstream cares.
- **New backend** - implement `prepare/run` in `backends.py`; `docker` and
  `conda` are the reference implementations.
- **New metric** - extend `METRIC_SYNONYMS`; comparison already normalises units.
- **New domain adapter** - only needed once a second vertical is added; the
  current plan/execute cycle is domain-agnostic.

## Docker backend

`docker` builds one image per recipe (`FROM python:<recipe.python>-slim`, the
install steps as `RUN`, the checkout `COPY`ed in), then runs each command with
the checkout bind-mounted at `/work` so datasets and caches survive the run.

Three things are deliberate:

- the image name is a SHA-1 of the recipe name, not `hash()`, so a re-run reuses
  the image instead of rebuilding;
- a `.dockerignore` is written before the build, keeping `.git` and the local
  virtualenv out of the context;
- if BuildKit fails to resolve the base image (a network-shaped failure), the
  build is retried once with the legacy builder, which uses the local image
  store. Both attempts are recorded.

## Consistency audit families

| Parameter | Kind | Why it is worth comparing |
|---|---|---|
| learning_rate, batch_size, epochs, weight_decay, dropout | number | the usual suspects, compared with a 1% relative tolerance |
| optimizer | name | Adam vs AdamW changes the result |
| image_size | number | "we resize to 224" vs `image_size: 256` is a silent mismatch |
| f1_average | enum | macro-F1 and micro-F1 are different numbers with the same name |
| split | enum | a validation number compared against a test number is apples to oranges |
| norm_mean | tuple | per-channel normalisation mean shifts every input |

The code side only reads configuration files and config-like modules; values
outside a plausible range are discarded rather than reported.

## Surfaces

Three surfaces read the same run directory; none of them owns business logic.

| Surface | Transport | Safety stance |
|---|---|---|
| CLI | argv | starts CLI runs and orchestrated tasks |
| MCP | JSON-RPC 2.0 over stdio | read-only by default; `start_run` needs opt-in, confirmation and an existing recipe |
| Web | HTTP on 127.0.0.1 | loopback `Host`/`Origin` validated, security headers set, `.queue` blocked from `/file/`; fixed-argv queue submission only |

The asymmetry is deliberate. An agent that can *start* an arbitrary run can also
start a container build at 3am; an agent that can *read* the evidence is useful
and harmless. Even the opt-in MCP execution tool accepts only a fixed argv,
never a shell string.

## Repair policy

A run may be repaired twice, and only in these ways:

| Strategy | Trigger | Effect | Guard |
|---|---|---|---|
| `unpin` | `ENV_CONFLICT` naming `pkg==version` | drop the pin that no longer resolves | patch + backup kept beside the run |
| `mkdir` | `FileNotFoundError` naming a path | create the missing directory | only inside the checkout; never a parent above it |
| `api_rename` | `API_RENAME` with an existing reviewed symbol-map entry | replace an exact old symbol with its reviewed new name | no fuzzy match, compile validation, patch + backup |

Anything else stops. The checkout is restored after the attempts (`restore`), so
a repair leaves no untracked edit behind; the patch and its backup are evidence in
`repairs/`, not a new release. A repaired run gets its own `attempt-N/` directory
and its own status, and the report says explicitly that the numbers come from the
repaired attempt.

## Known weak points

| Area | Current behaviour | Fix direction |
|---|---|---|
| Claim extraction | tables need a metric column; GLUE-style tables fall back to a declared `target` | parse captions and column groups |
| Planning | LLM proposes a repo-grounded recipe with deterministic fallback; provenance is recorded. Non-conventional layouts still need a recipe | richer repository grounding; confirm-before-run for untrusted sources |
| Audit precision | 10 families; config plus `argparse`/function defaults, not call-site keywords | AST audit of call-site keyword defaults |
| Failure repair | `unpin`, `mkdir`, reviewed `api_rename`, `install_module`, `extend_timeout`; model/loss/training parameters are never changed | more reviewed symbol maps only |
| Domain validation | five adapters, each with a committed real case (NLP, CV, time series, graph learning, scientific ML; plus a clinical failure case) | none outstanding |
| Static smoke | `--smoke` compiles sources and checks manifests; it does not execute the paper | never describe smoke as reproduction |

Execution order and review are explicit invariants: dependencies are installed
before data preparation, and `--plan-only` never starts a container build or an
evaluation, even when `--yes` is also present. The `run` path links claims to
repository evidence before risk rules, so RC17 cannot report "no code
counterpart" for a claim that the run just measured.
