# Roadmap

Status as of 2026-12-29 (0.22.0). Phases follow `docs/PROJECT_PLAN.md`.

## 0.22.0 - security, correctness & architecture hardening (done)

- Hardened planning (`infer.py`, `autonomous.py`), dataset fetching/linking
  (`_winapi.CreateJunction` without `cmd /c`, redirect/size/path-traversal
  guards, streaming downloads), `Recipe` validation, symlink-safe repo scans,
  loopback `Host`/`Origin` CSRF defenses in Web UI, and strict JSON-RPC
  handling in MCP.
- Fixed critical runtime bugs: `batch --yes` & `--orchestrated` runner wiring,
  `PAPERREPRO_AUTONOMY=0`, `DockerBackend` argv execution on Windows,
  `LocalBackend` uv venv reuse, subdirectory `restore()`, `mark_download_results()`,
  `TaskQueue` UTF-8/atomic-write/cancel races, `orchestrator` status mapping &
  post-run agent context, and `parse.py`/`compare.py`/JSON audit accuracy.
- Aligned `E1`/`R3` evidence rubric across `matcher.py`, `score.py`, and
  `RUBRIC.md`; removed contradictions between `viability` and `recommendation`;
  reused a single prepared environment across multi-seed runs.

## 0.15.0 - full autonomous operation (done)

- `paperrepro run <paper> --repo <code>` now plans, executes, verifies and
  evaluates with no recipe and no `--yes`. The planner agent's recipe is the
  one the runner executes; provenance is recorded in `results.json`.
- LLM proposals are grounded against repository evidence with a deterministic
  fallback; `PAPERREPRO_AUTONOMY=0` / `--manual` restores the reviewed-plan gate.
- Adaptive repair adds `install_module` and `extend_timeout`; the science is
  never auto-modified. Queue/MCP/Web submissions accept an omitted recipe.

## 0.12.0 - runnable autonomy and live queue (done)

- Nine deterministic role agents are wired into the orchestrator; each result
  is persisted as a structured event, and no agent receives a shell.
- Domain adapters now read result files, compute domain metrics with correct
  direction and compare them with paper claims; they never invent data.
- Shared durable task queue: CLI, MCP and Web submit fixed-argv jobs to the
  same directory, with streamed logs, events, status and cancellation.
- MCP execution is asynchronous (`start_run` returns a job id) and adds
  `get_run_status`, `get_run_logs`, `list_queue` and `cancel_run`.
- Web adds `/queue` and `/queue/<id>` with auto-refresh and live logs, plus
  validated `POST /api/queue` submission and cancellation.
- 38 tests (322 total).

## 0.11.0 - V2/V3 capability pass (done)

- Autonomous orchestration: durable tasks, 12 explicit states, event log,
  pause/resume, bounded retries, diagnosis-aware `BLOCKED` routing.
- Failure diagnosis: extended taxonomy plus a reviewed symbol map for
  conservative `API_RENAME` patches; patches, backups and diffs are retained,
  and model/training logic is never auto-modified.
- Domain adapters: CV, NLP, time series, graph learning and scientific ML,
  behind one `DomainAdapter` interface. Adapters only annotate recipes with
  sourced metadata and never invent commands.
- Research evaluation: six independent dimensions, five reproduction states,
  four recommendation levels, deterministic evidence-based scoring.
- CLI: `batch`, `adapters`, `tasks`, `task`, `run --orchestrated`.
- MCP: task/evaluation/adapter/plan read tools; opt-in `start_run` with
  explicit confirmation and no shell execution.
- Web: task pages, comparison charts from `results.json`, report centre,
  path-checked localhost-only serving.
- Audit: `argparse`/function defaults are read from entry points; config files
  stay authoritative.

## Phase 1 - core reproduction engine (done)

| Item | Status |
|---|---|
| Paper ingest (LaTeX, Markdown, HTML, PDF via extra) | done |
| Claim ledger with paper locations | done |
| Repository scan and 17 static rules | done |
| Recipe format and three backends | done; Docker verified on DistilBERT/SST-2 |
| Command recording, failure taxonomy | done |
| Metric extraction and comparison | done, with fraction/point normalisation |
| Five-state reproduction status | done |
| Consistency audit (paper vs code) | 10 families + AST defaults |
| Report: Markdown + JSON + evaluation + artifacts | done |
| Case that reproduces (DistilBERT / SST-2) | done |
| Case that fails honestly (MIMIC-III / ENV_CONFLICT) | done |
| Automatic plan inference | works on conventional repositories, refuses otherwise |
| BLOCKED path exercised by a real case | done: `smb-lte-blocked` (unreleased SMB gold annotations -> DATA_UNAVAILABLE) |

## Phase 2 - autonomous planning and repair (done)

- Config-driven plan inference with config/entry-point pairing.
- Bounded repair for dead pins, missing directories and known API renames;
  each attempt is separate, patched, backed up, validated and restored.
- Orchestrator handles pause/resume/retry and stops on author-dependent blockers.
- `batch` executes multiple (paper, repo) pairs from one manifest.

## Phase 3 - evaluation system (done)

- Multi-seed execution with mean, standard deviation and spread warning.
- Ten-family consistency audit including split and normalisation constants.
- Baseline viability plus a separate six-dimension research-reference evaluation.
- Explicit principle: reproducibility and academic value are separate judgements.

## Phase 4 - surfaces (enhanced)

- CLI: assess, run, batch, queue, rules, tasks, task, adapters, mcp, web, version.
- MCP: default read-only; execution submits to the shared queue and requires
  `PAPERREPRO_MCP_ALLOW_EXECUTE=1` plus confirmation and an existing recipe.
- Web: localhost-only runs, tasks, comparison charts, reports and a live queue
  with submission, polling, logs and cancellation.

## Phase 5 - domains (framework done, all five domains covered)

Five adapters can now identify a task, collect real result files, evaluate
supported metrics with correct direction and compare them with paper claims.
A domain is still not claimed as validated until a real paper with committed
raw logs reproduces through that adapter. Committed real cases now cover all
five adapters: DistilBERT/SST-2 (NLP), Fashion-MNIST MLP (computer vision),
DLinear/ETTh1 (time series), GCN/Cora (graph learning) and Bartel perovskite τ
(scientific ML), plus MIMIC-III as an honest failure.

## Phase 6 - release (ongoing)

- Packaging, install guide, contribution guide and issue templates are in place.
- A 20-case benchmark with independent human labels now publishes verdict
  accuracy, per-class precision/recall and a confusion matrix (see
  `docs/benchmark/`). The 20-release measurement target is complete: 18
  `REPRODUCED`, one real `BLOCKED` and one `INSUFFICIENT_EVIDENCE`, with 1.0
  verdict accuracy and 1.0 reference agreement. This reports agreement on a
  same-analyst sample, not proof of general tool correctness.
