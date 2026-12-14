# Reproduction run — smb-lte-blocked

> **Status: BLOCKED** — blocked by missing external assets.  
> the run stopped at DATA_UNAVAILABLE: urllib.error.HTTPError: HTTP Error 404: Not Found  
> **Recommendation: cannot be assessed** — We could not obtain a measurement, so this report makes no claim about the paper's reproducibility.

Claims compared: NOT_RUN:1 (tolerance 1.0 points).

## Claim comparison

| Claim | Metric | Paper | Measured | Delta (points) | Status |
|-------|--------|-------|----------|----------------|--------|
| T01 | Spatial Memory Benchmark STR success rate (%), LTE-based system | 45.3 | — | — | not run |

## Static risk findings

- **RC04 (blocker)** Checkpoints referenced but not released: 4 checkpoint file(s) are referenced by path but none exist in the repository (dinov2_vitb14_pretrain.pth, droid.pth, metric_depth_vit_small_800k.pth). Evaluation cannot start without them, and only the authors can publish them.
- **RC07 (major)** No executable entry point: No __main__ guard, CLI parser or conventional entry script (train.py, eval.py, ...). There is nothing obvious to run.
- **RC06 (minor)** No random-seed control: Nothing in the repository fixes random, numpy or framework seeds, so a re-run samples a different point in the training distribution and the reported number cannot be reproduced exactly.
- **RC08 (minor)** README does not say how to install or run: No pip/conda/make invocation was found in the README, so the intended environment and command are left to the reader to guess.
- **RC12 (minor)** GPU requirement undocumented: The code moves tensors to CUDA but no GPU model, memory size or driver version is stated, so the compute budget of a reproduction is unbounded.
- **RC10 (info)** No tests: Nothing verifies the implementation against known-good behaviour, so a silent bug in the pipeline looks exactly like a reproduction failure.
- **RC15 (info)** No licence file: Without an explicit licence the code is all-rights-reserved by default, which blocks reuse and redistribution even when it runs.

## Consistency audit — paper versus code

No comparable configuration was found: the repository has no config file or config-like module that states these hyperparameters, so the paper's settings cannot be attributed to this code with evidence.

## What was run

| | |
|---|---|
| Paper | `E:\Projects\new-project\examples\cases\smb-lte-blocked\result\paper\paper.html` |
| Repository | `.scratch\stmem` |
| Backend | local |
| Commands | 1 (failed: 1) |
| Wall clock | 0.3 min |
| Local disk | 0.0 GB |
| Recipe source | curated |
| Level | execution plan |

## Why it failed

- **Kind:** `DATA_UNAVAILABLE`
- **Evidence:** urllib.error.HTTPError: HTTP Error 404: Not Found

Failure kinds map to different remedies:

- `MISSING_WEIGHTS` / `DATA_UNAVAILABLE` — only the authors can fix this; ask them.
- `ENV_CONFLICT` — try `--backend docker`, or let the bounded repair drop a dead pin (it will say so in **Repair attempts**).
- `OOM` — reduce batch size or resolution; the claim may still be checkable.
- `TIMEOUT` — raise `--limit-minutes` or reduce the evaluation split.

## Command log

| # | Command | Exit | Time | Log |
|---|---------|------|------|-----|
| 1 | `"E:\Projects\new-project\.scratch\stmem\.paperrepro-venv\Scripts\python.exe" .paperrepro-harness/fetch_gold.py` | 1 | 1s | 99-eval.log |

## Plan that was executed

```
plan: smb-lte-blocked (source: curated)
  eval      : {python} {harness}/fetch_gold.py
  notes     : An L3 attempt that ends BLOCKED, honestly. The paper's Table 3 numbers (LTE 45.3% STR / 48.7% LOR) are scored against 600 held-out SMB queries with gold temporal spans and boxes. The official release at the pinned commit states in benchmark/README.md that 'SMB annotations and evaluation code are not released here' and 'there is no announced dataset-release date'. The harness verifies that statement in the checkout, then really requests the annotation files from the pinned commit; urllib raises HTTP Error 404: Not Found, which paperrepro classifies as DATA_UNAVAILABLE -> BLOCKED. This is not an environment failure we can repair: only the authors can release the assets. No metric is fabricated. The secondary claim (LOR 48.7) is documented in the README but not separately scored because the same gold set blocks both.
```

## Recommendation

**cannot be assessed.** We could not obtain a measurement, so this report makes no claim about the paper's reproducibility.

Conditions:

- unblock: DATA_UNAVAILABLE: urllib.error.HTTPError: HTTP Error 404: Not Found
- unblock: no measured value to compare against the paper

Re-running: about 0 min per run; a 3-seed comparison costs ~0.0 machine-hours, plus your own data preparation.

## Viability

| Dimension | Score | Note |
|-----------|-------|------|
| executability | 1.0/5 | run status failed (DATA_UNAVAILABLE) |
| fidelity | 0.0/5 | no claim could be compared |
| cost | 2.5/5 | 0 min, 0.0 GB on disk (run did not complete; cost is a lower bound) |
| comparability | 3.0/5 | protocol must be checked by hand: split, preprocessing and metric definition |
| openness | 2.0/5 | no licence file |

**Overall 1.7/5 → do not use as a baseline yet.**

Blockers:

- DATA_UNAVAILABLE: urllib.error.HTTPError: HTTP Error 404: Not Found
- no measured value to compare against the paper

## Limits of this run

- One environment, one seed, one machine. A match here is evidence, not proof.
- The comparison covers only claims whose metric the run actually printed.
- Protocol differences (split, preprocessing, metric definition) are not detected automatically; check them before quoting these numbers in a paper.


# Research Reference Evaluation / 科研参考价值评价

## Conclusion / 结论

- Reproducibility status / 复现结论: `BLOCKED`
- Recommendation / 建议: `CANNOT_ASSESS` — cannot assess from the available evidence
- Rationale / 理由: 复现结论为 blocked by missing external assets（BLOCKED）：the run stopped at DATA_UNAVAILABLE: urllib.error.HTTPError: HTTP Error 404: Not Found. 可复现性 1.00/5，科研参考价值 1.62/5，两者按不同证据独立评分。 原则：复现成功不等于学术价值高；无法复现不等于无价值；没有标准差或多 seeds 时不能声称统计显著。Reproduction success is not academic value; failure to reproduce is not evidence of no value; without standard deviation or multiple seeds we make no claim of statistical significance. 建议 CANNOT_ASSESS：the run was blocked or produced no comparable evidence, so this report makes no reproducibility verdict。

## Dimensions / 六维评价

| Dimension | Score | Rationale | Evidence |
|-----------|-------|------------|----------|
| reproducibility | 1.00/5 | Status blocked by missing external assets is based on no comparable outcome; the score reflects the absence of measurement rather than a claim about paper quality. | status_reason: the run stopped at DATA_UNAVAILABLE: urllib.error.HTTPError: HTTP Error 404: Not Found; outcomes: NOT_RUN=1; outcomes: T01:NOT_RUN; run: status=failed, metrics=0 parsed, failure=DATA_UNAVAILABLE (urllib.error.HTTPError: HTTP Error 404: Not Found); claims: 1 paper claim(s) available for comparison |
| paper_code_consistency | 0.00/5 | Claim evidence and parameter audit are combined deterministically: 1 paper claim(s): E3=1; no parameter audit rows were available; consistency is unknown. 3 explicit claim gap(s) and blocker/major findings are deducted. | claims: 1 paper claim(s), evidence levels T01=E3; claims: paper refs arXiv:2609.04802v3 Table 3, row 'Ours (LTE)', column STR (%); claims: 3 gap(s), e.g. dataset 'SMB STR (300 queries)' is never referenced in the repository; audit: no parameter consistency check was available; findings: blocker=1, major=1, minor=3, info=2; findings: RC04/blocker Checkpoints referenced but not released; findings: RC07/major No executable entry point; findings: RC06/minor No random-seed control |
| experiment_completeness | 0.25/5 | Experiment completeness weights claim coverage (0/1 comparable), run status failed (DATA_UNAVAILABLE), 0 audit row(s) and 0/0 successful seed run(s). | outcomes: NOT_RUN=1; outcomes: T01:NOT_RUN; audit: no parameter consistency check was available; seed_summary: absent; no standard deviation or multi-seed spread is available; cannot claim statistical significance; run: status=failed, metrics=0 parsed, failure=DATA_UNAVAILABLE (urllib.error.HTTPError: HTTP Error 404: Not Found) |
| result_stability | 1.10/5 | No standard deviation from at least two successful seeds is available (run status failed (DATA_UNAVAILABLE)); a single result cannot support a statistical significance claim. | seed_summary: absent; no standard deviation or multi-seed spread is available; cannot claim statistical significance; outcomes: NOT_RUN=1; outcomes: T01:NOT_RUN |
| method_clarity | 0.00/5 | Method clarity uses paper/code parameter rows and claim gaps (no audit rows were available, so method description is only partially checked). It measures whether the method is described and implemented coherently, not whether the reported number was matched. | claims: 1 paper claim(s), evidence levels T01=E3; claims: paper refs arXiv:2609.04802v3 Table 3, row 'Ours (LTE)', column STR (%); claims: 3 gap(s), e.g. dataset 'SMB STR (300 queries)' is never referenced in the repository; audit: no parameter consistency check was available; findings: blocker=1, major=1, minor=3, info=2; findings: RC04/blocker Checkpoints referenced but not released; findings: RC07/major No executable entry point; findings: RC06/minor No random-seed control |
| research_value | 1.62/5 | Research value is scored only from the paper's quantitative claims, static evidence and non-author-dependent quality findings; reproduction outcomes, run status and seed spread never enter this dimension. 1 paper claim(s): E3=1; no parameter audit rows were available; consistency is unknown. A reproduced number does not prove academic value, and a failed reproduction does not erase it. | claims: 1 paper claim(s), evidence levels T01=E3; claims: paper refs arXiv:2609.04802v3 Table 3, row 'Ours (LTE)', column STR (%); claims: 3 gap(s), e.g. dataset 'SMB STR (300 queries)' is never referenced in the repository; audit: no parameter consistency check was available; findings: blocker=1, major=1, minor=3, info=2; findings: RC04/blocker Checkpoints referenced but not released; findings: RC07/major No executable entry point; findings: RC06/minor No random-seed control; research_value: intentionally independent of outcomes, run status and seed_summary |

## Uncertainty / 不确定性

Deterministic heuristic scoring over recorded artifacts; no LLM scoring, peer review or novelty database. One environment and one recipe; protocol differences in split, preprocessing or metric definition may remain. No standard deviation or multi-seed spread is available; cannot claim statistical significance. No comparable measurement was obtained; the dimension scores must not be read as a verdict on the paper. result_stability=1.10/5 reflects only the available seed evidence.

## Evidence / 证据列表

1. status_reason: the run stopped at DATA_UNAVAILABLE: urllib.error.HTTPError: HTTP Error 404: Not Found
2. outcomes: NOT_RUN=1
3. outcomes: T01:NOT_RUN
4. run: status=failed, metrics=0 parsed, failure=DATA_UNAVAILABLE (urllib.error.HTTPError: HTTP Error 404: Not Found)
5. claims: 1 paper claim(s) available for comparison
6. claims: 1 paper claim(s), evidence levels T01=E3
7. claims: paper refs arXiv:2609.04802v3 Table 3, row 'Ours (LTE)', column STR (%)
8. claims: 3 gap(s), e.g. dataset 'SMB STR (300 queries)' is never referenced in the repository
9. audit: no parameter consistency check was available
10. findings: blocker=1, major=1, minor=3, info=2
11. findings: RC04/blocker Checkpoints referenced but not released
12. findings: RC07/major No executable entry point
13. findings: RC06/minor No random-seed control
14. seed_summary: absent; no standard deviation or multi-seed spread is available; cannot claim statistical significance
15. research_value: intentionally independent of outcomes, run status and seed_summary