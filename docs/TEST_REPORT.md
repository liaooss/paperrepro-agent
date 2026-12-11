# Test report

Last run: 2026-12-11, local Windows 11 / Python 3.14.8, and GitHub Actions
(Ubuntu + Windows, Python 3.10 / 3.12 / 3.13).

## Summary

```
Ran 284 tests in ~80s
OK
```

No network, no GPU and no external service is required for the suite. Tests that
need an interpreter create a throw-away virtualenv.

## Coverage by area

| Area | Tests | What is pinned |
|---|---|---|
| Text and metric vocabulary | 9 | header -> canonical metric, aliases, number parsing, word boundaries |
| Paper ingest | 9 | LaTeX tables and sections, Markdown tables, HTML headings/tables, error paths |
| Claim extraction | 9 | table claims, roles, dataset from caption, prose claims, de-duplication |
| Repository scan | 12 | entry points, manifests, readme, seeds, absolute paths, checkpoint refs |
| Claim alignment | 6 | E1/E2/E3/X decisions, actionable gaps, literal-value evidence |
| Risk rules | 12 | catalogue integrity, individual rules, no false blockers on the demo release |
| Static verdict | 8 | R0-R3 mapping, author-dependent blockers, confidence bounds |
| Static report/API | 9 | sections present, evidence pointers, JSON schema, plan checkboxes |
| CLI | 12 | exit codes, plan-only safety, batch reporting, error paths |
| Recipe | 7 | validation, defaults, shipped recipe |
| Execution runner + acquisition | 10 | command order, log paths, failure classification, PDF/tar safety |
| Metric parsing | 6 | regex precedence, JSON lines, generic scan, percent conversion |
| Comparison | 10 | fraction/point normalisation in both directions, MATCH/CLOSE/MISMATCH/NOT_RUN |
| Viability | 6 | dimension completeness, penalties, missing-asset verdict |
| Planning | 5 | README command chosen, setup lines rejected, config-driven pairing |
| Consistency audit | 16 | config and AST defaults, ten families, both-side evidence |
| Reproduction status | 6 | five states and their boundaries |
| Orchestrator | 17 | 12 states, transitions, persistence, events, retries, pause/resume, BLOCKED |
| Diagnosis and repair | 13 | extended taxonomy, reviewed symbol map, patch/backup/restore, api_rename |
| Domain adapters | 12 | five adapters, detect_domain, sourced augmentation, stdlib metrics |
| Research evaluation | 9 | six dimensions, four recommendations, independence of value and reproducibility |
| MCP | 23 | original tools, new read tools, opt-in execution, validation, structured output |
| Web view | 15 | markdown subset, escaping, tasks, comparison SVG, report centre, traversal |
| Recommendation | 8 | four outcomes, conditions, cost scaling, no-claim rule |
| Seeds | 6 | placeholder and flag forms, mean/std, failed seed, all-failed |
| Repair | 9 | unpin and mkdir strategies, restore, policy off, end-to-end loop |
| Backends | 7 | selection, missing CLI, unreachable daemon, clean runner status |
| Packaging | 4 | no BOM, valid TOML, entry point, python floor |
| LLM client | 9 | settings, graceful degradation, JSON robustness, evidence-citation validation |

## Not covered

| Gap | Why | Consequence |
|---|---|---|
| Docker success path in CI | verified by hand on 2026-11-21 (WSL2 + Docker Desktop) | DistilBERT case reproduces the same metric in a container |
| GPU execution | no GPU in CI | CUDA code paths untested |
| Real-network acquisition | CI is offline by design | tarball fallback and URL download tested with mocks |
| LLM live API | needs a key | client tested for degradation, JSON robustness and citation validation |
| Real case per domain adapter | needs datasets, paper tables and compute | adapters are structural only; no claim of five reproduced domains |
| 20-release benchmark and verdict precision/recall | measurement work, not code | not claimed as complete |

## Reproduce

```bash
python -m unittest discover -s tests -t tests -v
```

CI additionally runs the demo end to end and fails the job below verdict R2:

```bash
python -m paperrepro assess examples/demo/paper.md --repo examples/demo/code --smoke --fail-on R1
```
