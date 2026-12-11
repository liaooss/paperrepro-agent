# Test report

Last run: 2026-12-11, local Windows 11 / Python 3.14.8, and GitHub Actions
(Ubuntu + Windows, Python 3.10 / 3.12 / 3.13).

## Summary

```
Ran 212 tests in ~70s
OK
```

No network, no GPU and no external service is required for the suite. Tests that
need an interpreter create a throw-away virtualenv.

## Coverage by area

| Area | Tests | What is pinned |
|---|---|---|
| Text and metric vocabulary | 9 | header -> canonical metric, aliases, number parsing, word boundaries |
| Paper ingest | 9 | LaTeX tables and sections, Markdown tables, HTML headings/tables, error paths |
| Claim extraction | 9 | table claims, roles (paper vs baseline), dataset from caption, prose claims, de-duplication |
| Repository scan | 12 | entry points, manifests, readme, seeds, absolute paths, checkpoint references, notebook-only |
| Claim alignment | 6 | E1/E2/E3/X decisions, actionable gaps, literal-value evidence |
| Risk rules | 12 | catalogue integrity, individual rules, no false blockers on the demo release |
| Static verdict | 8 | R0-R3 mapping, author-dependent blockers, confidence bounds |
| Static report and API | 9 | sections present, evidence pointers, JSON schema, plan checkboxes |
| CLI | 11 | exit codes, output files, `--fail-on`, `--json`, `--quiet`, `--plan-only` never executes |
| Recipe | 7 | validation, defaults, shipped recipe |
| Execution runner | 10 | command recording, install-before-data order, failure classification, claim wiring, PDF/tar safety |
| Metric parsing | 6 | regex precedence, JSON lines, generic scan, percent conversion |
| Comparison | 10 | fraction/point normalisation in both directions, MATCH/CLOSE/MISMATCH/NOT_RUN, alias metrics |
| Viability | 6 | dimension completeness, penalties, missing-asset verdict |
| Planning | 5 | README command chosen, setup lines rejected, converter scripts rejected, metric from paper |
| Consistency audit | 13 | match/mismatch with both sides, scientific notation, image size, macro vs micro F1, split, normalisation triple, paper-only, code-only |
| Reproduction status | 6 | five states and their boundaries |
| MCP | 11 | initialize, ping, tools/list, notifications, unknown method/tool, four tools |
| Web view | 10 | markdown subset, escaping, index, API, report page, 404 and traversal |
| Recommendation | 8 | four outcomes, conditions, cost scaling, no-claim rule |
| Seeds | 6 | placeholder and flag forms, mean/std, a failed seed, all-failed |
| Repair | 9 | unpin and mkdir strategies, restore, policy off, end-to-end loop |
| Backends | 7 | selection, missing CLI, unreachable daemon, clean runner status |
| Packaging | 4 | no BOM, valid TOML, entry point, python floor |
| LLM client | 9 | settings, graceful degradation, JSON robustness, evidence-citation validation |

## Not covered

| Gap | Why | Consequence |
|---|---|---|
| Docker success path | verified by hand on 2026-11-21 (WSL2 + Docker Desktop), not in CI | distilbert case reproduces the same metric in a container |
| Docker failure path | covered | `tests/test_backends.py` pins the actionable message for a missing CLI, an unreachable daemon, and `status=error / BACKEND_UNAVAILABLE` from the runner |
| GPU execution | no GPU in CI | CUDA code paths untested |
| Real-network acquisition | CI is offline by design | tarball fallback tested only manually |
| LLM enrichment | needs a key | client tested for degradation, JSON robustness and evidence-citation validation; no live API call |

## Reproduce

```bash
python -m unittest discover -s tests -t tests -v
```

CI additionally runs the demo end to end and fails the job below verdict R2:

```bash
python -m paperrepro assess examples/demo/paper.md --repo examples/demo/code --smoke --fail-on R1
```
