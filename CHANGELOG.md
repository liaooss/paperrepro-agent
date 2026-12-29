# Changelog

All notable changes to this project are documented here. The format follows
[Keep a Changelog](https://keepachangelog.com/en/1.1.0/), and the project adheres
to [Semantic Versioning](https://semver.org/spec/v2.0.0.html).

## [0.22.0] - 2026-12-29

Comprehensive security hardening, runtime/accuracy fixes, and Phase 3
architecture alignment across planning, execution, orchestration, surfaces, and
evaluation.

### Security

- **Planning injection guards**: rejected shell metacharacters and absolute
  `--local-dir` traversal in `plan/infer.py`; removed substring bypasses,
  `-c` execution, and Windows `cmd.exe` metacharacters (`%`, `^`, `!`) from
  `plan/autonomous.py._grounded()`.
- **Safe dataset fetching and linking**: replaced `cmd /c mklink /J` and
  `cmd /c rmdir` with Win32 `_winapi.CreateJunction` / `os.rmdir`; rejected `..`
  and absolute destinations; hardened `_FETCH_SCRIPT` with destination
  confinement, redirect host checks, streaming downloads, archive size/member
  caps, non-regular tar member rejection, `safe(name)` for non-archives, and
  append-only `MANIFEST.txt`.
- **Recipe & scan boundaries**: validated `recipe.python`, numeric bounds,
  `metric_regex`, and `seeds` in `execute/recipe.py`; skipped symlinks and
  enforced repository-root containment in `ingest/repo.py`.
- **Web & MCP hardening**: enforced loopback `Host` / `Origin` checks, security
  headers, `.queue` blocking under `/file/`, and safe draining of rejected
  small POST bodies in `webapp.py`; added JSON-RPC request validation, line
  size limits, `confirm=false` rejection, and graceful queue shutdown in
  `mcp_server.py`.

### Fixed

- Wired `batch --yes`, `batch --orchestrated` (`runner=runner`), and
  `PAPERREPRO_AUTONOMY=0`; forwarded `data_root` into `autonomous_plan()` and
  honored `autonomy_llm_required` when LLM proposals fail grounding.
- Switched `DockerBackend.run()` to argv lists (`shell=False`) for Windows
  compatibility; skipped duplicate `install` inside Docker runs; preserved
  `uv` mode when reusing an existing `--without-pip` venv; recorded timed-out
  steps in `runner.py`.
- Fixed subdirectory patch restoration and backup preservation in
  `execute/repair.py` and `diagnosis/repairs.py` (with CRLF-safe `compile()`
  validation before writes); avoided auto-installing local module names;
  extended effective `limit_minutes` on timeout retries and enabled `NETWORK`
  timeout retry.
- Fixed `TaskQueue` `_PACKAGE_SRC`, UTF-8 subprocess decoding on Windows,
  thread-safe atomic writes with retries, cancel-vs-claim/start races, process
  tree termination, bounded EOF log tailing, and queue-dir output isolation.
- Fixed `mark_download_results()` marking successful downloads as failed,
  `mark_cached_datasets()` overwriting `user_provided` datasets, temporary
  harness/plan directory cleanup, and adapter-recovered metric status updates.
- Fixed `orchestrator` mapping `INSUFFICIENT_EVIDENCE` to `COMPLETED` and
  passing `RunAssessment` directly as `run` to post-run agents; fixed
  `ConsistencyAuditAgent` `UnboundLocalError`, missing `Path` import, and
  string `recipe` loading in `agents/roles.py`.
- Hardened metric parsing (`execute/parse.py`: word boundaries, scientific
  notation, positional groups, final-epoch wins, rejecting `bool`/`NaN`/`Inf`),
  comparison (`execute/compare.py`: scale only percent/ratio metrics),
  `adapters/base.py` aliases/capitalized-key leakage/negative `R²`, LaTeX
  `\%`/`\pm` and PDF `±` visual row matching, prose word boundaries and
  role-aware dedup in `extract/claims.py`, JSON config keys and AST long flags
  in `audit/config_audit.py`, AST-based `RC13` and `role == "paper"` `RC17` in
  `risk/rules.py`, `R3` blocker precedence in `verdict/score.py`, `smoke.py`
  URL requirements, `llm/client.py` cache keying/`raw_decode`, `research.py`
  stability (`ok >= 2`), and `benchmark/evaluate.py` recall/empty-manifest
  handling.

### Changed

- Aligned `E1`/`R3` rubric across `align/matcher.py` and `docs/RUBRIC.md` (no
  longer requires hardcoded paper literals in source code).
- Unified `viability` and `recommendation` consistency on `NOT_REPRODUCED`
  (`AVOID`) and low-viability `REPRODUCED` (`USE_WITH_CONDITIONS`); corrected
  per-seed cost estimation in `execute/case.py` and report prose.
- Refactored `execute/seeds.py` to prepare one isolated environment and run
  `install`/`data` once across all seeds.
- Synchronized `docs/DECISIONS.md`, `docs/ROADMAP.md`, and
  `docs/ARCHITECTURE.md` with current autonomous/deterministic-role behavior;
  updated `.gitignore` for `.venv*/`, `.uv-cache/`, and `paperrepro-plan-*/`.
- Full suite: 471 tests pass (16 new regression tests in
  `tests/test_regressions.py`); Ruff reports no findings.

## [0.21.10] - 2026-12-20

Fixes the MCP assess report for papers with no extracted claims.

### Fixed

- `assess_paper` reported `claims: ` (blank) instead of `claims: none` when no
  claims were available: `+` bound tighter than `or`. Added parentheses and a
  regression test.
- Full suite: 455 tests pass.

## [0.21.9] - 2026-12-20

Adds a focused bug-detection pass to the lint configuration.

### Fixed

- Batch submission in `cli.py` captured the loop variable `item` in a worker
  closure; `auto` and `yes` flags could be read from the wrong batch entry.
  The closure now reads the bound `entry` argument instead.
- Removed a dead `decide()` call from plan rendering and renamed unused
  unpacked values to `_` in claim/report/dataset code.

### Changed

- Ruff rule set extended with `B023` (loop-variable capture) and `RUF059`
  (silently dropped unpacked values); two intentional in-loop closures are
  annotated with `noqa` and a reason.
- Full suite: 454 tests pass; Ruff reports no findings.

## [0.21.8] - 2026-12-20

Closes a gap in module-target entry-point risk detection.

### Fixed

- `python -m pkg` on a package now inspects both `__init__.py` and
  `__main__.py`, so a hard-coded CUDA default in `__main__.py` is reported
  instead of being masked by a clean `__init__.py`.
- Full suite: 454 tests pass.

## [0.21.7] - 2026-12-20

Clarifies the test-coverage report.

### Changed

- The "Real case per domain adapter" gap no longer contradicts itself: CI
  skips real cases because they need datasets, paper tables and compute, while
  all five adapters have committed real cases in the repository.
- Full suite: 453 tests pass.

## [0.21.6] - 2026-12-20

Makes the existing Ruff configuration actually enforceable in CI.

### Changed

- Ruff is now a declared dev dependency and CI runs `ruff check src tests` on
  every matrix job. The rule set is pinned to `E4`, `E7`, `E9` and `F` so it
  catches real defects (syntax and pyflakes) without style noise.
- Removed unused imports and two placeholder f-strings across source and tests;
  the `helpers` import that installs `src/` on `sys.path` is explicitly kept.
- Full suite: 453 tests pass; Ruff reports no findings.

## [0.21.5] - 2026-12-20

Hardens evidence extraction, cache scanning, entry-point inference and reports.

### Fixed

- Claim values accept scientific notation and strip repeated bracketed
  annotations without discarding a value that is itself wrapped in brackets.
- Dataset cache scanning tolerates permission errors and stops after a bounded
  number of entries instead of failing the whole discovery pass.
- Packaging console scripts and Makefile targets are only used as experiment
  entry points when their names and source content support that claim.
- `python -m pkg.cli` targets resolve to their source file so missing
  `__main__` guards and hard-coded CUDA are reported and ranked like script
  targets.
- Reports without an adoption recommendation say so explicitly and limit their
  advice to execution viability.
- Full suite: 453 tests pass.

## [0.21.4] - 2026-12-20

Polishes metric selection, inferred claim evidence, and documentation.

### Fixed

- Metric inference from table captions now follows the order metrics are
  written, so "F1 and accuracy" selects F1 instead of the longest alias.
- Inferred table claims now carry `split` and a human-readable `raw_metric`
  from the surrounding prose instead of a synthetic `accuracy from Table N`.
- When no row can be attributed to the paper, baselines are no longer all
  promoted to `paper`; only a single unlabelled row group is treated as the
  paper's own result.
- Planning extracts claims once and passes the ranked candidates to the metric
  tie-break; derived metrics such as `top5_accuracy` are preferred over their
  base metric when both appear in code.
- README console output, benchmark caveat, Python 3.13 classifier and the
  `PlanError` message now match the current behaviour.
- Full suite: 446 tests pass.

## [0.21.3] - 2026-12-20

Closes the remaining review findings from the 0.21.0 series.

### Fixed

- `--reuse-host-env` is now reflected in `--plan-only`, accepted by
  `queue submit`, and read from persisted task metadata on orchestrator resume.
- Packaged scripts and Makefile targets from nested/vendored manifests no
  longer outrank the release's own README entry point.
- Docker environment values and the inner command are shell-quoted; combining
  `--reuse-host-env` with `--backend docker` is rejected explicitly.
- Data links created to satisfy `--data` in a user-supplied local repository
  are removed when the run finishes; the user's data directory is untouched.
- A recipe's `PYTHONPATH` is appended to, rather than replacing, the venv
  fallback path.
- Columns such as `2-hop Acc. ↑` are no longer extracted as accuracy claims;
  the full SGC paper table now keeps only the real headline value.
- Full suite: 441 tests pass.

## [0.21.2] - 2026-12-20

Tightens claim extraction and dataset inference on the cases found in review.

### Fixed

- Single-method tables (`Dataset | Ours`) are now extracted instead of being
  dropped entirely.
- A title mentioning a specific dataset no longer promotes a generic baseline
  row to the paper's own result: MNIST-1D no longer makes MNIST rows `paper`.
- Metric context is read from every mention of a table number, so a metric
  named only in the Results section is no longer missed when the Introduction
  also mentions the table.
- Checkpoint, log and result paths are no longer inferred as dataset roots.
- A specific dataset mention suppresses its generic prefix: MNIST-1D no longer
  also triggers a plain MNIST download.
- Minimal inline tables from MNIST-1D, APPNP, SGC and GCNII are now pinned as
  regression fixtures in `tests/test_claims.py`.
- Full suite: 433 tests pass.

## [0.21.1] - 2026-12-20

Fixes four regressions found in the post-0.21.0 review.

### Fixed

- A curated recipe's `claim_ids` can no longer select an unrelated auto claim
  instead of its explicit target; the target now uses a reserved `TARGET` id
  and wins over table-derived ids.
- Metric tie-breaking now reads `.ipynb` files (`notebook`), not the never-used
  `jupyter` language tag, so Notebook-only releases can resolve ties with code
  evidence.
- Repair now unpins a dead dependency version before considering a
  setuptools-scm workaround, and only treats failed commands as repair
  evidence; a successful `Collecting setuptools-scm` line no longer triggers
  `SETUPTOOLS_SCM_PRETEND_VERSION`.
- An application-level `operation timed out` classified as `NETWORK` still
  reaches the bounded `extend_timeout` repair.
- Full suite: 428 tests pass.

## [0.21.0] - 2026-12-20

Improves claim quality, resilience to flaky acquisition, and report semantics.

### Added

- Table claim extraction now handles models-as-columns and models-as-rows /
  datasets-as-columns layouts, and infers the metric from nearby table context.
  Headline accuracies from the real-paper regression (MNIST-1D `94`, APPNP
  `85.09`, SGC `81.0`, GCNII `85.5`) are now extracted as `accuracy`.
- `--reuse-host-env` opts into using the host site-packages via `PYTHONPATH`
  for releases whose dependency wheels cannot be downloaded.
- Repair can set `SETUPTOOLS_SCM_PRETEND_VERSION` for source archives without
  VCS metadata; repository cloning times out and falls back to a tarball.
- Reports now explain the difference between reproduction status, adoption
  recommendation, and research-value evaluation. Entry-point inference warns
  about missing `__main__` guards and hard-coded CUDA and ranks a clean
  candidate above an otherwise equivalent risky one.

### Fixed

- The uv cache stays under the selected output area instead of resolving above
  the workspace and failing on write-restricted hosts.
- Full suite: 423 tests pass locally.

## [0.20.1] - 2026-12-20

Makes curated recipes authoritative when automatic claim extraction is noisy.

### Fixed

- A recipe's explicit `target` is now added even when automatic extraction
  found another claim with the same metric but a different value. Identical
  targets are still not duplicated, and generated target ids avoid collisions
  with table-derived ids.
- `claim_ids` now filters the claims used for comparison, so a reviewed recipe
  can ignore false positives such as speed-up ratios printed under an accuracy
  arrow.

## [0.20.0] - 2026-12-17

Closes the remaining planning edge cases so a paper + repo pair runs end to end.

### Changed

- Metric ties (several metrics appearing equally often in paper tables) are now
  broken with code evidence: the metric the release actually computes wins,
  instead of an arbitrary first candidate. The plan records which metrics were
  found in code.
- Entry-point inference also reads packaging metadata (pyproject/setup console
  scripts) and Makefile run/eval/train targets. Such self-declared commands are
  trusted without demanding a train/eval-looking filename.
- A gated or unknown dataset already present at the path the code reads from is
  recognised from local evidence and reused, instead of being reported as an
  impossible download. Data genuinely requiring credentials is still never
  faked.
- Repair handles the "Could not find a version that satisfies the requirement"
  pip error (unpinning the dead version) and maps more common import names to
  their distributions (bs4, skimage, Crypto, ...).

### Fixed

- Directory links on localized Windows: decoding `mklink` output as strict UTF-8
  raised `UnicodeDecodeError` (not an `OSError`), aborting a run on non-English
  systems. Decoding is now tolerant.
- Gated dataset detection no longer treats an empty placeholder directory
  (only `.gitkeep`/README) as data present.
- Absolute paths in code are no longer rebased under the repository root when
  inferring a dataset destination.
- Packaged console scripts with a dotted module (`pkg.cli:main`) keep their
  full module path instead of only the final segment.

## [0.19.0] - 2026-12-17

Full-automatic alignment when the user downloads data themselves.

### Added

- When `--data <dir>` points somewhere other than the path the code reads,
  the engine now creates a directory junction (Windows) or symlink (POSIX) at
  the code-expected path so the data is found without copying files or editing
  source. It only links when the code path is absent, never overwrites real
  directories, and reports each link/skip in the plan. `--plan-only` stays
  side-effect free.

## [0.18.0] - 2026-12-16

Full-automatic planning for unconventional repositories.

### Changed

- Entry-point inference now reads the code itself: a script with strong
  train/eval signals (ML imports, training/evaluation calls, experiment
  arguments) is accepted as the entry point even when its name is unusual,
  removing the need for a hand-written recipe. A candidate with no such
  evidence is still refused rather than running an arbitrary script.
- Dataset download targets are inferred from path literals in the code
  (e.g. ``base_dir = 'datasets/TSB-AD-U/'`` -> dest ``datasets``), so public
  data lands where the release actually reads it instead of a guessed
  conventional directory.

## [0.17.0] - 2026-12-16

Three reliability fixes found while reproducing Time-RCD on a large, restricted
host.

### Changed

- Repository scanning skips data/output trees (`datasets`, `data`, `logs`,
  `wandb`, ...) and caps non-code files separately from source files, so a
  committed dataset no longer consumes the scan budget or makes a large repo
  take minutes to scan. Checkpoint/weight directories are still scanned so a
  referenced weight on disk is not reported as missing.
- Failure taxonomy splits `PERMISSION_DENIED` (a local file/directory is
  read-only or locked) out of `DATA_UNAVAILABLE`. A write-permission error is a
  fixable environment problem, not an author-only blocker, so it no longer
  produces a `BLOCKED` verdict.
- Inferred recipes now disclose ranked metric candidates with counts in the
  plan notes and flag a tie at the top, instead of presenting a single
  "most frequent" metric as certain.
- Dataset mentions confined to bundled example/tutorial notebooks no longer
  name datasets the release actually uses, preventing spurious downloads
  (e.g. MNIST in a vendored SageMaker demo).

### Added

- `PAPERREPRO_MAX_NONCODE_FILES` config knobs the non-code scan budget.

## [0.16.0] - 2026-12-16

Dataset ownership is now explicit, and the execution engine is more resilient
on hosts with restricted filesystems and package-manager quirks.

### Added

- CLI: `paperrepro run ... --data no|<directory>` selects between automatic
  public download and a user-owned dataset root. Missing datasets under a user
  root are downloaded from public sources and disclosed in the plan and report.
- Dataset reports distinguish `user-provided`, `public (cached)`,
  `public (downloaded)` and `non-public dataset`.
- README Hugging Face checkpoint downloads are inferred into recipe data steps,
  skip files already present, and follow the entry point's default uni/multi mode.

### Changed

- Local backends keep venvs and caches under the run directory, share the uv
  cache across runs, and fall back to the host interpreter when a copied venv
  interpreter cannot write into the paper checkout.
- `uv pip install` is used when available, with standard `python -m pip` kept as
  the fallback. Child processes use run-local temp directories and cleaned
  Python environment variables.

### Fixed

- Root-only manifests and README pip lines are preferred over nested demo
  manifests and generic entry points during automatic planning.
- Failed downloads are attributed to the datasets whose source URL failed,
  instead of marking every public dataset as failed.

## [0.15.0] - 2026-12-14

Full autonomous operation: a paper and a code address are now enough to plan,
execute, verify and evaluate a reproduction. This is an intentional change to
the safety model — inferred plans execute without `--yes` by default. Set
`PAPERREPRO_AUTONOMY=0` (or pass `--manual`) to restore the reviewed-plan gate.

### Added

- `plan/autonomous.py`: an LLM proposes a repository-grounded recipe from the
  extracted paper claims and code evidence; every command and metric is
  validated against the repository and an ungrounded proposal silently falls
  back to the deterministic planner. Provenance (source, rationale, evidence,
  warnings, `llm_used`) is stored in `results.json` and the run report.
- The `experiment_planner` role now uses the autonomous planner, and the
  orchestrator persists its planned recipe as `planned_recipe` so the runner
  executes exactly what the agent decided.
- Adaptive repair: `MISSING_MODULE` installs the mapped distribution and
  `TIMEOUT` extends the wall-clock budget for one retry. Recipe patches touch
  only `install`/`timeout_minutes`; the evaluation command, metric and every
  model/training parameter stay untouched.
- CLI: `paperrepro run <paper> --repo <code>` needs no recipe or `--yes`;
  `--plan-only` prints the plan; `--manual` restores the old gate; `--auto`
  forces deterministic planning. Queue submit, MCP `start_run` and Web
  `/api/queue` accept submissions without a recipe.
- Six new tests in `tests/test_autonomy.py` plus repair/MCP/Web coverage.

### Changed

- MCP `start_run` no longer requires `confirm=true`; the server-level
  `PAPERREPRO_MCP_ALLOW_EXECUTE=1` remains the single service gate, and
  arbitrary command strings from callers are still rejected.
- `queue submit --recipe` is now optional; queued workers plan autonomously.

### Risk notes

- An autonomous run executes commands proposed by an LLM and validated only
  against repository evidence. Review the plan with `--plan-only` on untrusted
  releases. Shell metacharacters are stripped from model proposals, and the
  "never change the science" repair invariant is preserved.

## [0.14.0] - 2026-12-14

Twelve more executed cases and the 20-release benchmark this project set as a
measurement goal. `BLOCKED` is now exercised by a real run, not only by unit
tests.

### Added

- Twelve executed tabular/scientific-ML cases, each with a paper-sourced table
  or prose claim, a committed harness and a real evaluation log: the `ua-*`
  four (WDBC SVM 0.9825 vs 0.98; Pima DNN 0.8052 vs 0.8021; UCI Wine OvR 0.9815
  vs 0.9815; Wine Quality MID 0.46758 vs 0.46216 MAE), the `ub-*` four (UCI
  Concrete RF 0.9031 vs 0.903 and SVR 0.6429 vs 0.643; Energy cooling RF 0.9687
  vs 0.969 and heating GP 0.9982 vs 0.998), and the `uc-*` four (Adult income GB
  0.8746 vs 0.8816; Iris MLP 0.9556 vs 0.956; WDBC MLP 0.9649 vs 0.9472; Wine
  from-scratch GD 0.9259 vs 0.9259). All twelve are `REPRODUCED` with MATCH and
  carry an independent `CAUTIOUS` reference label.
- `superconductor-tc`: a real gradient-boosting retrain on UCI Superconductivity
  (R^2 0.9224 vs 0.92, arXiv:1803.10260 Section 3.2.2/Fig. 9), `REPRODUCED`.
- `smb-lte-blocked`: the first real `BLOCKED` case. The paper's claimed 45.3% SMB
  LTE STR cannot be checked because the gold annotations and evaluation code are
  unpublished; a real fetch returns HTTP 404 and the engine reports
  `DATA_UNAVAILABLE` -> `BLOCKED`, with no metric invented.
- The benchmark now scores 20 committed cases with independent human labels:
  verdict accuracy 1.0 and reference agreement 1.0; the confusion matrix
  exercises `REPRODUCED`, `INSUFFICIENT_EVIDENCE` and `BLOCKED`.

### Fixed

- `classify_failure()` recognises `HTTP Error 404` as `DATA_UNAVAILABLE`, so an
  unpublished-data fetch routes to `BLOCKED` instead of a generic command
  failure.

### Documentation

- README, ROADMAP, TEST_REPORT, PROJECT_PLAN and REPRODUCTION_REPORT now describe
  the 20-case benchmark, the real `BLOCKED` path and the 0.14.0 state.

## [0.13.0] - 2026-12-12

Four new real reproduction cases covering the remaining four domains (CV,
time series, graph learning, scientific ML) and a deterministic benchmark that
scores machine verdicts against human labels. All five adapters now have a
committed real case.

### Added

- Four executed cases, each with a fixed-commit checkout, real data, an
  original execution log and a committed report: `fashion-mnist-mlp`
  (arXiv:1708.07747, accuracy 0.8793 vs 0.871), `dlinear-etth1`
  (arXiv:2205.13504, MSE 0.384 vs 0.375 at L=336/T=96), `gcn-cora`
  (arXiv:1609.02907, accuracy 82.9 vs 81.5), and `perovskite-tau`
  (arXiv:1801.07700, accuracy 0.9167 vs 92%). All four are `REPRODUCED`.
- Each new case ships a `prepare.py` that fetches the exact commit and verifies
  the data by SHA-256 with resumable downloads, so a fresh clone can re-run it.
- `benchmark/`: a deterministic scorer that reads committed `results.json`
  artifacts and compares machine verdicts with explicit human labels. Reports
  verdict accuracy, per-class precision/recall, a confusion matrix and
  reference-recommendation agreement; the report now also shows each case's
  paper value, measured value and delta copied from the committed outcome. CLI:
  `paperrepro benchmark --manifest FILE [--out DIR]`. Manifest and six-case
  report are in `docs/benchmark/`. The report explicitly notes that agreement
  on a small, same-analyst sample is not proof of tool correctness.

### Fixed

- `LocalBackend.prepare()`: tolerate a non-zero `python -m venv` exit when the
  interpreter and pip are usable (sandboxed Windows hosts can fail ensurepip's
  temp-directory cleanup after pip is installed). A genuinely broken venv still
  raises `BackendError`.
- `ExperimentProfile.to_dict()`: domain profiles produced by `--domain
  <name>` are now JSON-serializable, so a run with a domain adapter no longer
  crashes while writing `results.json`.
- Domain aliases are resolved before validation: `--domain cv`, `gnn`, `ts`,
  `sci_ml`, `generic` and hyphenated forms now work as the CLI help advertises,
  instead of being rejected as unknown adapters.
- `scientific_ml` adapter recognises classification `accuracy` as a result
  metric.
- `.gitignore`: commit raw execution logs under `examples/cases/**/result/` —
  these logs are evidence and must be reviewable, not ignored.
- Documentation reflects the six cases, five covered domains and 0.13.0 state
  (README, ROADMAP, ARCHITECTURE, TEST_REPORT, PROJECT_PLAN, case READMEs).

## [0.12.0] - 2026-12-11

The four remaining V2/V3 gaps become runnable features: role-based agents,
execution-capable adapters, an asynchronous MCP execution tool and a live web
task queue.

### Added

- `agents/`: nine deterministic role agents (orchestrator, paper analysis,
  code analysis, consistency audit, experiment planning, environment,
  execution, result analysis, research evaluation). Each produces a structured
  result persisted in the orchestrator event log; agents never receive a shell.
- `execute/queue.py`: a durable, cross-process background task queue with
  fixed-argv jobs, exclusive claims, streamed logs, events, status and cancel.
  CLI, MCP and Web share the same queue directory.
- Domain adapters now read result files (`metrics.json`, `results.json`,
  `*.jsonl`, logs), compute supported metrics with correct direction, compare
  paper vs measured values and fill only metrics that the log parser missed.
- MCP `start_run` is asynchronous and returns a job id. New tools:
  `get_run_status`, `get_run_logs`, `list_queue`, `cancel_run`. Execution remains
  opt-in via `PAPERREPRO_MCP_ALLOW_EXECUTE=1` and explicit confirmation.
- Web: `/queue` and `/queue/<id>` with auto-refresh, live logs and cancel;
  `POST /api/queue` accepts only validated run fields, never shell strings.
- CLI: `paperrepro queue --root DIR submit|list|status|cancel`.
- 38 tests (322 total).

### Notes

- The queue executes a fixed `paperrepro run` argv; it does not accept arbitrary
  commands. `PAPERREPRO_QUEUE_DIR` selects a shared queue root.

## [0.11.0] - 2026-12-11

V2/V3 capabilities: autonomous orchestration, conservative domain adapters,
expandable diagnosis and a unified research-reference evaluation.

### Added

- `orchestrator/`: durable tasks with 12 explicit states, an event log,
  pause/resume, bounded retries and diagnosis-aware routing of external
  dependency failures to `BLOCKED`.
- `diagnosis/`: failure classification extended with `API_RENAME`,
  `SYNTAX_ERROR` and `MISSING_MODULE`; an explicit, reviewed symbol map drives
  conservative `api_rename` patches with backup, diff and compile validation.
  Model and training logic remain off-limits to automatic repair.
- `adapters/`: one evidence-grounded `DomainAdapter` interface plus five
  adapters (CV, NLP, time series, graph learning, scientific ML). Adapters
  annotate recipes with sourced metadata and never invent commands.
- `evaluation/`: deterministic six-dimensional research-reference evaluation
  with five reproduction states and four recommendation levels; reproducibility
  and academic value are scored independently.
- CLI: `batch` from a JSON manifest, `adapters`, `tasks`, `task`, and
  `run --orchestrated/--domain/--task-store/--max-retries`.
- MCP: read-only task/evaluation/adapter/plan tools and an opt-in `start_run`
  tool (`PAPERREPRO_MCP_ALLOW_EXECUTE=1`, explicit confirmation, no shell).
- Web: task monitoring, comparison charts from `results.json`, report centre
  and escaped, path-checked file serving on localhost only.
- AST-based audit now reads `argparse` and function defaults from entry points;
  config files remain authoritative.
- 72 tests (284 total).

### Notes

- Domain adapters are structural and conservative. They do not claim that a
  real paper has been reproduced in every domain; that still requires a
  committed case with raw logs under `examples/cases/`.

## [0.10.1] - 2026-12-11

Core-engine correctness pass: the executed run now carries the same evidence
chain as the static assessment, and review steps cannot start an experiment.

### Fixed

- `run` never linked paper claims to repository evidence, so RC17 reported
  "no code counterpart" even for a claim that had just been reproduced. Claims
  are now linked before the risk rules run; run reports show the risk findings.
- Recipe commands ran data preparation before dependency installation, despite
  the printed plan showing the opposite order.
- `--plan-only` executed a curated recipe instead of printing the plan.
  `--auto --plan-only --yes` now also stays a review step.
- A paper value of `0.913` against a logged `91.3` was compared as `0.913` vs
  `9130`; both sides now use the same reference-based normalisation.
- LLM dataset suggestions could cite an evidence ID that was never shown to
  the model; only IDs present in the prompt are accepted.
- PDFs served from URLs without a `.pdf` suffix were saved as HTML and failed
  to parse; content sniffing now decides the suffix.
- GitHub tarball fallback now rejects absolute paths, `..` traversal and link
  members before extraction.
- `assess` no longer leaves a temporary directory behind for each downloaded
  paper.
- 8 tests (212 total).

## [0.10.0] - 2026-11-22

Phase 4 surfaces: an agent can read the evidence, a human can browse it.

### Added

- `paperrepro mcp`: MCP server over stdio (JSON-RPC 2.0, protocol 2024-11-05)
  with `assess_paper`, `list_runs`, `get_run`, `get_report`.
- `paperrepro web --runs DIR`: read-only HTTP view over run directories, with a
  rendered report page and a JSON API, bound to 127.0.0.1.
- 21 tests (204 total).

### Notes

- There is deliberately no MCP tool that executes a repository.

## [0.9.0] - 2026-11-22

The consistency audit gains the two remaining causes of "same code, different
number".

### Added

- `split`: paper's reported split vs the code's `split=` (val/validation and
  train/training normalised).
- `norm_mean`: per-channel normalisation triple, compared component-wise.
- 4 tests (183 total).

### Housekeeping

- Tags and GitHub releases added for 0.3.0 through 0.8.0.

## [0.8.0] - 2026-11-21

The Docker backend is verified on a real case, and three defects found by
running it are fixed.

### Fixed

- Recipe placeholders (`{pip}`, `{python}`) were not substituted inside the
  generated Dockerfile.
- The image name used Python's salted `hash()`, so every run rebuilt the image.
  It is now a SHA-1 of the recipe name.
- The build context included `.git` and the local virtualenv; a `.dockerignore`
  is now written for the build.

### Added

- Legacy-builder fallback when BuildKit cannot resolve the base image, with both
  attempts recorded in `artifacts/`.
- 2 tests (179 total).

### Verified

- DistilBERT/SST-2 under `--backend docker`: accuracy 0.9106, identical to the
  venv backend, 600 s cold (198 s build), 3.26 GB image.

## [0.7.0] - 2026-11-20

The report now answers the question it exists for: is this paper usable as a
baseline?

### Added

- `execute/recommendation.py` with four outcomes: `USE`,
  `USE_WITH_CONDITIONS`, `DO_NOT_USE`, `CANNOT_ASSESS`.
- Conditions attached to each outcome, naming the parameters that differ when
  the audit found a mismatch.
- A cost note: minutes per run and machine-hours for a multi-seed comparison.
- The recommendation leads the report and the console summary.
- 8 tests (177 total).

### Changed

- `BLOCKED` and `INSUFFICIENT_EVIDENCE` always map to `CANNOT_ASSESS`; the tool
  no longer hints at a verdict it could not measure.

## [0.6.0] - 2026-11-20

The consistency audit now covers preprocessing and metric definitions.

### Added

- `image_size`: compares the crop/resize the paper states with the config value.
- `f1_average`: compares macro / micro / weighted / binary averaging.
- Enum comparison normalises spelling variants before declaring a mismatch.
- 4 tests (169 total).

## [0.5.0] - 2026-11-20

Multi-seed runs: a reported number becomes a distribution.

### Added

- `recipe.seeds` / `recipe.seed_flag`: repeat the evaluation per seed, with each
  seed's artifacts under `seed-<n>/`.
- Mean and population standard deviation per metric, plus a **Stability across
  seeds** section that says whether the spread is small relative to the
  tolerance.
- 6 tests (165 total), including a failing seed that leaves the others intact.

### Notes

- Multi-seed runs deliberately skip the repair loop, so a repaired environment
  cannot differ between seeds.

## [0.4.0] - 2026-11-20

Phase 2: the engine repairs what is safe to repair, and plans differently for
config-driven repositories.

### Added

- Bounded repair loop (`--no-repair` to disable): drops a dead `pkg==version`
  pin, or creates a missing directory inside the checkout. Two attempts maximum.
- Each repair keeps a `.diff` patch and a backup under `repairs/`, runs in its
  own `attempt-N/` directory, and restores the checkout afterwards.
- Report section **Repair attempts**, and the numbers are labelled as coming
  from the repaired attempt.
- Config-driven plan inference: an entry point taking `--config` is paired with
  the config the release ships, and beats the bare script candidate.

### Fixed

- `mkdir` repair created the missing *file* as a directory; it now creates the
  parent when the path has a suffix.
- Repair left the checkout modified; `restore` now reverts the patched files.

## [0.3.1] - 2026-11-19

The second case: a release that cannot be verified, and a report that says so
without turning it into a verdict about the paper.

### Added

- examples/cases/mimic3-benchmarks/ - MIMIC-III benchmarks, static verdict R1
  (credential-gated data) and executed status INSUFFICIENT_EVIDENCE
  (ENV_CONFLICT, 	ensorflow==1.15.0 unavailable on the current interpreter).
- paperrepro assess accepts paper URLs, matching 
un.

### Fixed

- Viability can no longer recommend a run that produced no measurement.
- RC05 recognises credential-gated data sources (PhysioNet, data use agreements).
- The report no longer claims "every parameter agrees" when none could be compared.
- Learning-rate parsing no longer accepts a bare integer.
## [0.3.0] - 2026-11-19

PaperRepro. The project is renamed and the engine learns to plan, audit and
grade.

### Changed

- **Breaking:** distribution, package and CLI renamed `reprocheck` -> `paperrepro`;
  repository renamed to `paperrepro-agent`. Environment variables are now
  `PAPERREPRO_*`.
- Repository scanning on a monorepo went from ~10 min to ~25 s: compiled alias
  patterns, a file cap, and a size limit for metric/dataset searches.

### Added

- `paperrepro run --auto`: derives an execution plan from README commands and
  entry points, rejects setup lines (`python -m venv`, `pytest`) and repository
  chores (`convert_*`, `check_*`), and raises `PlanError` rather than guessing.
  An inferred plan requires `--yes`.
- Consistency audit: six hyperparameter families compared between the paper and
  config-like files, quoting both sides, restricted to configuration; ranges
  outside plausibility are ignored.
- Five-state reproduction status (`REPRODUCED`, `PARTIALLY_REPRODUCED`,
  `NOT_REPRODUCED`, `BLOCKED`, `INSUFFICIENT_EVIDENCE`), independent of the
  viability score.
- Report sections for status, consistency audit and the plan that ran.
- Documentation set: PROJECT_PLAN, ARCHITECTURE, DECISIONS, DEVELOPMENT_LOG,
  TEST_REPORT, REPRODUCTION_REPORT.
- 15 new tests (140 total).

## [0.2.0] - 2026-11-19

Execution: paperrepro no longer only judges whether a release *could* be
reproduced, it runs it and reports what it measured.

### Added

- `paperrepro run PAPER --repo PATH|URL --recipe FILE` 鈥?acquire the release,
  build an isolated environment, execute a recipe, parse the metric, compare it
  with the paper, and score baseline viability.
- Execution backends: `local` (venv), `conda` (pinned Python), `docker`
  (per-recipe image, GPU passthrough optional).
- Recipe format (JSON/YAML) with install/data/eval commands, metric regex,
  tolerances, budget, timeout, harness scripts and a declared `target` claim.
- Metric extraction with explicit-regex precedence, JSON-line and generic
  fallbacks; fraction/percentage normalisation before comparison.
- Comparison statuses `MATCH` / `CLOSE` / `MISMATCH` / `NOT_RUN` with tolerances
  in percentage points.
- Five-dimension viability score (executability, fidelity, cost, comparability,
  openness) and a `use as a baseline` / `usable with conditions` / `do not use`
  recommendation.
- Failure taxonomy: `ENV_CONFLICT`, `MISSING_WEIGHTS`, `DATA_UNAVAILABLE`,
  `OOM`, `NETWORK`, `TIMEOUT`, `NO_METRIC_PARSED`, `COMMAND_FAILED`,
  `BACKEND_UNAVAILABLE` 鈥?each with the log line that proves it.
- Repository acquisition with a tarball fallback when `git clone` fails, and
  cache isolation (`HF_HOME`, `TORCH_HOME`, ...) inside the run directory.
- First executed case: DistilBERT / SST-2 鈥?91.3 reported, 91.06 measured,
  delta -0.24, `MATCH`, viability 4.3/5 (`examples/cases/distilbert-sst2`).
- 34 new tests (125 total).

## [0.1.0] - 2026-11-19

First public release.

### Added

- `paperrepro assess PAPER --repo PATH` 鈥?end-to-end audit producing `report.md`,
  `scorecard.json` and `reproduction_plan.md`.
- Paper ingest for LaTeX, Markdown, HTML and (with the `pdf` extra) PDF.
- Claim extraction from results tables (metric columns, baseline rows kept as
  context) and from results prose.
- Static repository scanner: entry points, manifests, configs, seeds, metric and
  dataset references, absolute paths, checkpoint references, incomplete markers.
- Claim-to-code alignment with four evidence levels (E1/E2/E3/X) and actionable gaps.
- 17 deterministic risk rules, including two author-dependent blockers that drive
  verdict R1.
- Graded verdicts R0鈥揜3 with a documented, testable confidence formula.
- Optional OpenAI-compatible LLM enrichment for the summary and dataset hints,
  with evidence-citation validation and on-disk caching.
- `--smoke` compile/entry-point check, `--fail-on` for CI gating, `--json` output.
- 91 unit and end-to-end tests with no third-party dependencies.
- A deliberately imperfect demo release under `examples/demo`.

[0.1.0]: https://github.com/liaooss/paperrepro-agent/releases/tag/v0.1.0
