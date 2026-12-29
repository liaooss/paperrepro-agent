# Reproduction run — pima-dcc-rf-not-reproduced

> **Status: NOT_REPRODUCED** — not reproduced.  
> none of the 1 compared claim(s) match within tolerance  
> **Recommendation: do not use as a baseline** — The reported numbers did not reproduce under the conditions we could run.

## How to read this report

- **Reproduction status** is only about whether the paper's claimed numbers were measured under this run. It is not a judgment of the paper's quality.
- **Adoption recommendation** combines that status with execution viability and protocol limits: a reproduced result can still be unsafe to adopt, and a blocked run is not proof that the method is wrong.
- **Research-value evaluation** (novelty, significance, fit with your problem) is outside this tool's evidence. The viability score below measures execution viability, not scientific merit.

Claims compared: MISMATCH:1 (tolerance 2.0 points).

## Claim comparison

| Claim | Metric | Paper | Measured | Delta (points) | Status | Note |
|-------|--------|-------|----------|----------------|------|------|
| TARGET | Pima Indians Diabetes, Random Forest (default 100 trees, Platt-calibrated): test accuracy (fraction) | 0.892 | 77.92 | -11.28 | MISMATCH |  |

## Domain adapter

- Domain: scientific_ml
- Task type: unknown
- Metrics identified: accuracy, auroc
- Confidence: 0.15
- Note: metrics found in text: accuracy, auroc
- Note: manual confirmation required

## Static risk findings

- **RC01 (major)** No dependency manifest: No requirements.txt, environment.yml, pyproject.toml or Dockerfile. The environment cannot be rebuilt from the release, so version drift is guaranteed.
- **RC07 (major)** No executable entry point: No __main__ guard, CLI parser or conventional entry script (train.py, eval.py, ...). There is nothing obvious to run.
- **RC16 (major)** No README: There is no README, so the mapping from paper sections to commands is undocumented.
- **RC17 (major)** Paper claims with no code counterpart: 1 claim(s) have no implementation, dataset or value in the repository (TARGET). These results cannot be reproduced from this release.
- **RC06 (minor)** No random-seed control: Nothing in the repository fixes random, numpy or framework seeds, so a re-run samples a different point in the training distribution and the reported number cannot be reproduced exactly.
- **RC08 (minor)** README does not say how to install or run: No pip/conda/make invocation was found in the README, so the intended environment and command are left to the reader to guess.
- **RC09 (minor)** No configuration file; hyperparameters are hard-coded: No YAML/JSON/TOML config or hparams module was found, so the paper's hyperparameters have to be reverse-engineered from source code edits.
- **RC10 (info)** No tests: Nothing verifies the implementation against known-good behaviour, so a silent bug in the pipeline looks exactly like a reproduction failure.
- **RC15 (info)** No licence file: Without an explicit licence the code is all-rights-reserved by default, which blocks reuse and redistribution even when it runs.

## Consistency audit — paper versus code

No comparable configuration was found: the repository has no config file or config-like module that states these hyperparameters, so the paper's settings cannot be attributed to this code with evidence.

## What was run

| | |
|---|---|
| Paper | `E:\Projects\new-project\examples\cases\pima-dcc-rf-not-reproduced\result\paper\paper.html` |
| Repository | `E:\Projects\new-project\.scratch\pima-dcc` |
| Backend | local |
| Commands | 1 (failed: 0) |
| Wall clock | 0.0 min |
| Local disk | 0.0 GB |
| Recipe source | curated |
| Level | execution plan |

## Evidence

- `accuracy: 0.7792`
- from `E:\Projects\new-project\examples\cases\pima-dcc-rf-not-reproduced\result\attempt-1\artifacts\99-eval.log`

## Command log

| # | Command | Exit | Time | Log |
|---|---------|------|------|-----|
| 1 | `"E:\Projects\new-project\examples\cases\pima-dcc-rf-not-reproduced\result\attempt-1\.paperrepro-venv\Scripts\python.exe"` | 0 | 3s | 99-eval.log |

## Plan that was executed

```
plan: pima-dcc-rf-not-reproduced (source: curated)
  eval      : {python} {harness}/eval_pima_dcc.py --data pima.csv --seed 42
  notes     : L3 clean leakage-free evaluation of the paper's default Random Forest baseline on Pima Indians Diabetes (arXiv:2505.22997v3 Section 6.3). The paper reports Accuracy 0.892 (ROC-AUC 0.933, PR-AUC 0.880) with 'per-class medians and per-class winsor bounds at q=0.005' and no hyperparameter tuning. Under clean, leakage-free fit-subset median imputation, default RandomForestClassifier(100) + Platt calibration falls far short across 30 seeds (mean 0.7323 +/- 0.0258, max 0.7879), giving an honest NOT_REPRODUCED verdict.
  env      : reuse host site-packages (--reuse-host-env)
```

## Recommendation

**do not use as a baseline.** The reported numbers did not reproduce under the conditions we could run.

Conditions:

- before discarding it, check the protocol: split, preprocessing and metric definition
- if the gap survives that check, treat the paper's numbers as unreliable for comparison

Re-running: about 0 min per run; a 3-seed comparison costs ~0.0 machine-hours, plus your own data preparation.

## Viability

| Dimension | Score | Note |
|-----------|-------|------|
| executability | 5.0/5 | run status ok |
| fidelity | 0.0/5 | 0/1 claims match; worst miss TARGET -11.28 points |
| cost | 5.0/5 | 0 min, 0.0 GB on disk |
| comparability | 3.0/5 | protocol must be checked by hand: split, preprocessing and metric definition |
| openness | 3.5/5 | no licence file |

**Overall 3.3/5 → do not use as a baseline yet.**

Blockers:

- TARGET differs by -11.28 points

## Limits of this run

- One environment, one seed, one machine. A match here is evidence, not proof.
- The comparison covers only claims whose metric the run actually printed.
- Protocol differences (split, preprocessing, metric definition) are not detected automatically; check them before quoting these numbers in a paper.


# Research Reference Evaluation / 科研参考价值评价

## Conclusion / 结论

- Reproducibility status / 复现结论: `NOT_REPRODUCED`
- Recommendation / 建议: `CAUTIOUS` — use with caution
- Rationale / 理由: 复现结论为 not reproduced（NOT_REPRODUCED）：none of the 1 compared claim(s) match within tolerance. 可复现性 0.50/5，科研参考价值 0.00/5，两者按不同证据独立评分。 原则：复现成功不等于学术价值高；无法复现不等于无价值；没有标准差或多 seeds 时不能声称统计显著。Reproduction success is not academic value; failure to reproduce is not evidence of no value; without standard deviation or multiple seeds we make no claim of statistical significance. 建议 CAUTIOUS：the run disagreed with the paper or the release contradicts it; value remains a separate question。

## Dimensions / 六维评价

| Dimension | Score | Rationale | Evidence |
|-----------|-------|------------|----------|
| reproducibility | 0.50/5 | Status not reproduced is the primary signal. 0/1 comparable outcome(s) match, 0 close, 1 mismatch; outcome fidelity supplies the second half of the score. | status_reason: none of the 1 compared claim(s) match within tolerance; outcomes: MISMATCH=1; outcomes: TARGET:MISMATCH(delta=-11.28); run: status=ok, metrics=1 parsed; run: measured accuracy=0.7792; claims: 1 paper claim(s) available for comparison |
| paper_code_consistency | 0.00/5 | Claim evidence and parameter audit are combined deterministically: 1 paper claim(s): X=1; no parameter audit rows were available; consistency is unknown. 3 explicit claim gap(s) and blocker/major findings are deducted. | claims: 1 paper claim(s), evidence levels TARGET=X; claims: paper refs arXiv:2505.22997v3, Section 6.3, Table 3 ('Random Forest (calibrated)': Accuracy 0.892, ROC-AUC 0.933, PR-AUC 0.880); claims: 3 gap(s), e.g. no implementation of metric 'accuracy' was found in the repository; audit: no parameter consistency check was available; findings: major=4, minor=3, info=2; findings: RC01/major No dependency manifest; findings: RC07/major No executable entry point; findings: RC16/major No README |
| experiment_completeness | 3.00/5 | Experiment completeness weights claim coverage (1/1 comparable), run completed with 1 metric(s), 0 audit row(s) and 0/0 successful seed run(s). | outcomes: MISMATCH=1; outcomes: TARGET:MISMATCH(delta=-11.28); audit: no parameter consistency check was available; seed_summary: absent; no standard deviation or multi-seed spread is available; cannot claim statistical significance; run: status=ok, metrics=1 parsed; run: measured accuracy=0.7792 |
| result_stability | 1.50/5 | No standard deviation from at least two successful seeds is available (run completed with 1 metric(s)); a single result cannot support a statistical significance claim. | seed_summary: absent; no standard deviation or multi-seed spread is available; cannot claim statistical significance; outcomes: MISMATCH=1; outcomes: TARGET:MISMATCH(delta=-11.28) |
| method_clarity | 0.00/5 | Method clarity uses paper/code parameter rows and claim gaps (no audit rows were available, so method description is only partially checked). It measures whether the method is described and implemented coherently, not whether the reported number was matched. | claims: 1 paper claim(s), evidence levels TARGET=X; claims: paper refs arXiv:2505.22997v3, Section 6.3, Table 3 ('Random Forest (calibrated)': Accuracy 0.892, ROC-AUC 0.933, PR-AUC 0.880); claims: 3 gap(s), e.g. no implementation of metric 'accuracy' was found in the repository; audit: no parameter consistency check was available; findings: major=4, minor=3, info=2; findings: RC01/major No dependency manifest; findings: RC07/major No executable entry point; findings: RC16/major No README |
| research_value | 0.00/5 | Research value is scored only from the paper's quantitative claims, static evidence and non-author-dependent quality findings; reproduction outcomes, run status and seed spread never enter this dimension. 1 paper claim(s): X=1; no parameter audit rows were available; consistency is unknown. A reproduced number does not prove academic value, and a failed reproduction does not erase it. | claims: 1 paper claim(s), evidence levels TARGET=X; claims: paper refs arXiv:2505.22997v3, Section 6.3, Table 3 ('Random Forest (calibrated)': Accuracy 0.892, ROC-AUC 0.933, PR-AUC 0.880); claims: 3 gap(s), e.g. no implementation of metric 'accuracy' was found in the repository; audit: no parameter consistency check was available; findings: major=4, minor=3, info=2; findings: RC01/major No dependency manifest; findings: RC07/major No executable entry point; findings: RC16/major No README; research_value: intentionally independent of outcomes, run status and seed_summary |

## Uncertainty / 不确定性

Deterministic heuristic scoring over recorded artifacts; no LLM scoring, peer review or novelty database. One environment and one recipe; protocol differences in split, preprocessing or metric definition may remain. No standard deviation or multi-seed spread is available; cannot claim statistical significance. Failure to reproduce here is not evidence that the work has no value; research value is scored separately. result_stability=1.50/5 reflects only the available seed evidence.

## Evidence / 证据列表

1. status_reason: none of the 1 compared claim(s) match within tolerance
2. outcomes: MISMATCH=1
3. outcomes: TARGET:MISMATCH(delta=-11.28)
4. run: status=ok, metrics=1 parsed
5. run: measured accuracy=0.7792
6. claims: 1 paper claim(s) available for comparison
7. claims: 1 paper claim(s), evidence levels TARGET=X
8. claims: paper refs arXiv:2505.22997v3, Section 6.3, Table 3 ('Random Forest (calibrated)': Accuracy 0.892, ROC-AUC 0.933, PR-AUC 0.880)
9. claims: 3 gap(s), e.g. no implementation of metric 'accuracy' was found in the repository
10. audit: no parameter consistency check was available
11. findings: major=4, minor=3, info=2
12. findings: RC01/major No dependency manifest
13. findings: RC07/major No executable entry point
14. findings: RC16/major No README
15. seed_summary: absent; no standard deviation or multi-seed spread is available; cannot claim statistical significance
16. research_value: intentionally independent of outcomes, run status and seed_summary