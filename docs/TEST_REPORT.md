# Test report

Last run: 2026-12-20, local Windows 11 / Python 3.15.2, and GitHub Actions
(Ubuntu + Windows, Python 3.10 / 3.12 / 3.13).

## Summary

```
Ran 455 tests in ~23s
OK
```

No network, no GPU and no external service is required for the suite. Tests that
need an interpreter create a throw-away virtualenv. The uv cache is now kept
under the selected output area, so the suite also passes on hosts where the
workspace's parent directory is read-only.

## Real-case claim regression

Minimal inline tables from the four real papers are pinned in
`tests/test_claims.py`: MNIST-1D `94`, APPNP `85.09`, SGC `81.0`, and GCNII
`85.5` are all extracted as `accuracy`. Speed-up columns such as
`2-hop Acc. ↑` are rejected, so the full SGC paper no longer contributes its
eight old false positives; the curated target remains authoritative for that
case.

## Coverage by area

| Area | Tests | What is pinned |
|---|---|---|
| Text and metric vocabulary | 10 | header -> canonical metric, aliases, number parsing, word boundaries |
| Paper ingest | 16 | LaTeX tables and sections, Markdown tables, HTML headings/tables, error paths |
| Claim extraction | 24 | table layouts, metric order, split/raw metric, roles, speed-up filtering, scientific notation, repeated annotations, real-paper fixtures |
| Repository scan | 14 | entry points, manifests, readme, seeds, absolute paths, checkpoint refs |
| Claim alignment | 6 | E1/E2/E3/X decisions, actionable gaps, literal-value evidence |
| Risk rules | 12 | catalogue integrity, individual rules, no false blockers on the demo release |
| Static verdict | 8 | R0-R3 mapping, author-dependent blockers, confidence bounds |
| Static report/API | 9 | sections present, evidence pointers, JSON schema, plan checkboxes |
| CLI | 17 | exit codes, plan-only safety, batch and queue commands, host-env reuse |
| Recipe | 7 | validation, defaults, shipped recipe |
| Autonomous planning | 6 | grounded LLM proposals, deterministic fallback, unsafe-command rejection, serialisation |
| Execution runner | 22 | command order, failure classes, PDF/tar safety, target/claim_ids filtering |
| Dataset acquisition | 26 | public downloads, user roots, verified cache, permission-tolerant scanning, non-public detection, safe path inference, link cleanup |
| Diagnosis and repair | 13 | extended taxonomy, reviewed symbol map, patch/backup/restore, api_rename |
| Metric parsing | 6 | regex precedence, JSON lines, generic scan, percent conversion |
| Comparison | 10 | fraction/point normalisation in both directions, MATCH/CLOSE/MISMATCH/NOT_RUN |
| Viability | 6 | dimension completeness, penalties, missing-asset verdict |
| Planning | 30 | root-only manifests, validated package/Makefile entries, module-target guard/CUDA warnings (including `__main__.py`), setup rejection, notebook and derived metric tie-break |
| Consistency audit | 16 | config and AST defaults, ten families, both-side evidence |
| Reproduction status | 7 | five states and their boundaries |
| Orchestrator | 17 | 12 states, transitions, persistence, events, retries, pause/resume, BLOCKED |
| Role-based agents | 13 | nine roles, registry, structured results, orchestrator events |
| Domain adapters | 21 | five adapters, artifact collection, metric direction, compare, no invented data |
| Research evaluation | 9 | six dimensions, four recommendations, independence of value and reproducibility |
| Task queue | 6 | submission, streaming logs, persistence, cancel, host-env propagation, backend validation |
| MCP | 28 | read tools, opt-in async execution, status/logs/cancel, validation, empty-claims report |
| Web view | 24 | static views, tasks, comparison SVG, live queue, POST validation, traversal |
| Recommendation | 8 | four outcomes, conditions, cost scaling, no-claim rule |
| Seeds | 6 | placeholder and flag forms, mean/std, failed seed, all-failed |
| Repair | 18 | unpin, mkdir, pretend-version, restore, policy off, network timeout, end-to-end loop |
| Backends | 17 | selection, venv fallback, PYTHONPATH merge, shell-quoted env, run-local caches, daemon errors |
| Packaging | 4 | no BOM, valid TOML, entry point, python floor |
| LLM client | 9 | settings, graceful degradation, JSON robustness, evidence-citation validation |
| Benchmark | 4 | manifest labels, verdict precision/recall, report generation |
| Run report | 6 | dataset inventory, claim table, status/advice/value semantics, explicit no-advice text, console contract |

## Not covered

| Gap | Why | Consequence |
|---|---|---|
| Docker success path in CI | verified by hand on 2026-11-21 (WSL2 + Docker Desktop) | DistilBERT case reproduces the same metric in a container |
| GPU execution | no GPU in CI | CUDA code paths untested |
| Real-network acquisition | CI is offline by design | tarball fallback and URL download tested with mocks |
| LLM live API | needs a key | client tested for degradation, JSON robustness and citation validation |
| Real case per domain adapter | CI skips these: datasets, paper tables and compute are required | all five adapters have committed real cases (NLP, CV, time series, graph learning, scientific ML) |
| 20-release benchmark | measurement complete, not code | a 20-case benchmark reports verdict precision/recall; human labels are same-analyst, so agreement is not proof of general correctness |

## Reproduce

```bash
python -m unittest discover -s tests -v
python -m ruff check src tests
```

CI additionally runs the demo end to end and fails the job below verdict R2:

```bash
python -m paperrepro assess examples/demo/paper.md --repo examples/demo/code --smoke --fail-on R1
```
