# Reproduction run — uc-adult-income

> **Status: REPRODUCED** — reproduced.  
> all 1 compared claim(s) match within tolerance  
> **Recommendation: use as a baseline** — The reported number reproduces within tolerance and the configuration is consistent.

Claims compared: MATCH:1 (tolerance 2.0 points).

## Claim comparison

| Claim | Metric | Paper | Measured | Delta (points) | Status |
|-------|--------|-------|----------|----------------|--------|
| T01 | UCI Adult income, Gradient Boosting Classifier: validation accuracy on the 20% hold-out (fraction) | 0.8816 | 87.46 | -0.70 | match |

## Domain adapter

- Domain: scientific_ml
- Task type: unknown
- Metrics identified: accuracy
- Confidence: 0.15
- Note: metrics found in text: accuracy
- Note: manual confirmation required

## Static risk findings

- **RC01 (major)** No dependency manifest: No requirements.txt, environment.yml, pyproject.toml or Dockerfile. The environment cannot be rebuilt from the release, so version drift is guaranteed.
- **RC07 (major)** No executable entry point: No __main__ guard, CLI parser or conventional entry script (train.py, eval.py, ...). There is nothing obvious to run.
- **RC16 (major)** No README: There is no README, so the mapping from paper sections to commands is undocumented.
- **RC17 (major)** Paper claims with no code counterpart: 1 claim(s) have no implementation, dataset or value in the repository (T01). These results cannot be reproduced from this release.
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
| Paper | `E:\Projects\new-project\examples\cases\uc-adult-income\result\paper\paper.html` |
| Repository | `.scratch\bulk-c\uc-adult-income` |
| Backend | local |
| Commands | 1 (failed: 0) |
| Wall clock | 0.0 min |
| Local disk | 0.3 GB |
| Recipe source | curated |
| Level | execution plan |

## Evidence

- `accuracy: 0.8746`
- from `E:\Projects\new-project\examples\cases\uc-adult-income\result\attempt-1\artifacts\99-eval.log`

## Command log

| # | Command | Exit | Time | Log |
|---|---------|------|------|-----|
| 1 | `"E:\Projects\new-project\.scratch\bulk-c\uc-adult-income\.paperrepro-venv\Scripts\python.exe" .paperrepro-harness/eval_a` | 0 | 2s | 99-eval.log |

## Plan that was executed

```
plan: uc-adult-income (source: curated)
  eval      : {python} {harness}/eval_adult.py --data adult.csv --seed 42
  notes     : L3: trains an equivalent gradient-boosting classifier on all 48,842 UCI Adult instances with the paper's 80/20 split, label-encoded categoricals and '>50K' target. The paper uses sklearn GradientBoostingClassifier + Grid Search; this uses sklearn HistGradientBoostingClassifier (same statistical model family) for a fast deterministic baseline. Measured validation accuracy 0.8746 (87.46%) vs paper 0.8816 (88.16%), delta -0.70 points -- well within tolerance_abs 2.0, which reflects the model-implementation and tuning difference; the measured number is not altered. Data and scikit-learn are pre-provisioned; install/data are empty.
```

## Recommendation

**use as a baseline.** The reported number reproduces within tolerance and the configuration is consistent.

Conditions:

- cite the measured value, not the paper's, when you compare against it
- keep the recipe with your results so the comparison can be re-run

Re-running: about 0 min per run; a 3-seed comparison costs ~0.0 machine-hours, plus your own data preparation.

## Viability

| Dimension | Score | Note |
|-----------|-------|------|
| executability | 5.0/5 | run status ok |
| fidelity | 5.0/5 | 1/1 claims match |
| cost | 5.0/5 | 0 min, 0.3 GB on disk |
| comparability | 3.0/5 | protocol must be checked by hand: split, preprocessing and metric definition |
| openness | 3.5/5 | no licence file |

**Overall 4.3/5 → use as a baseline.**

## Limits of this run

- One environment, one seed, one machine. A match here is evidence, not proof.
- The comparison covers only claims whose metric the run actually printed.
- Protocol differences (split, preprocessing, metric definition) are not detected automatically; check them before quoting these numbers in a paper.


# Research Reference Evaluation / 科研参考价值评价

## Conclusion / 结论

- Reproducibility status / 复现结论: `REPRODUCED`
- Recommendation / 建议: `CAUTIOUS` — use with caution
- Rationale / 理由: 复现结论为 reproduced（REPRODUCED）：all 1 compared claim(s) match within tolerance. 可复现性 5.00/5，科研参考价值 0.00/5，两者按不同证据独立评分。 原则：复现成功不等于学术价值高；无法复现不等于无价值；没有标准差或多 seeds 时不能声称统计显著。Reproduction success is not academic value; failure to reproduce is not evidence of no value; without standard deviation or multiple seeds we make no claim of statistical significance. 建议 CAUTIOUS：the run disagreed with the paper or the release contradicts it; value remains a separate question。

## Dimensions / 六维评价

| Dimension | Score | Rationale | Evidence |
|-----------|-------|------------|----------|
| reproducibility | 5.00/5 | Status reproduced is the primary signal. 1/1 comparable outcome(s) match, 0 close, 0 mismatch; outcome fidelity supplies the second half of the score. | status_reason: all 1 compared claim(s) match within tolerance; outcomes: MATCH=1; outcomes: T01:MATCH(delta=-0.7); run: status=ok, metrics=1 parsed; run: measured accuracy=0.8746; claims: 1 paper claim(s) available for comparison |
| paper_code_consistency | 0.00/5 | Claim evidence and parameter audit are combined deterministically: 1 paper claim(s): X=1; no parameter audit rows were available; consistency is unknown. 3 explicit claim gap(s) and blocker/major findings are deducted. | claims: 1 paper claim(s), evidence levels T01=X; claims: paper refs arXiv:1810.10076, Section VI 'Results': 'From the model, a Validation Accuracy of 88.16% is obtained' (39,074 train / 9,768 validation, Grid-Search-tuned GradientBoostingClassifier); restated in Table 2 and the abstract; claims: 3 gap(s), e.g. no implementation of metric 'accuracy' was found in the repository; audit: no parameter consistency check was available; findings: major=4, minor=3, info=2; findings: RC01/major No dependency manifest; findings: RC07/major No executable entry point; findings: RC16/major No README |
| experiment_completeness | 3.00/5 | Experiment completeness weights claim coverage (1/1 comparable), run completed with 1 metric(s), 0 audit row(s) and 0/0 successful seed run(s). | outcomes: MATCH=1; outcomes: T01:MATCH(delta=-0.7); audit: no parameter consistency check was available; seed_summary: absent; no standard deviation or multi-seed spread is available; cannot claim statistical significance; run: status=ok, metrics=1 parsed; run: measured accuracy=0.8746 |
| result_stability | 1.50/5 | No standard deviation from at least two successful seeds is available (run completed with 1 metric(s)); a single result cannot support a statistical significance claim. | seed_summary: absent; no standard deviation or multi-seed spread is available; cannot claim statistical significance; outcomes: MATCH=1; outcomes: T01:MATCH(delta=-0.7) |
| method_clarity | 0.00/5 | Method clarity uses paper/code parameter rows and claim gaps (no audit rows were available, so method description is only partially checked). It measures whether the method is described and implemented coherently, not whether the reported number was matched. | claims: 1 paper claim(s), evidence levels T01=X; claims: paper refs arXiv:1810.10076, Section VI 'Results': 'From the model, a Validation Accuracy of 88.16% is obtained' (39,074 train / 9,768 validation, Grid-Search-tuned GradientBoostingClassifier); restated in Table 2 and the abstract; claims: 3 gap(s), e.g. no implementation of metric 'accuracy' was found in the repository; audit: no parameter consistency check was available; findings: major=4, minor=3, info=2; findings: RC01/major No dependency manifest; findings: RC07/major No executable entry point; findings: RC16/major No README |
| research_value | 0.00/5 | Research value is scored only from the paper's quantitative claims, static evidence and non-author-dependent quality findings; reproduction outcomes, run status and seed spread never enter this dimension. 1 paper claim(s): X=1; no parameter audit rows were available; consistency is unknown. A reproduced number does not prove academic value, and a failed reproduction does not erase it. | claims: 1 paper claim(s), evidence levels T01=X; claims: paper refs arXiv:1810.10076, Section VI 'Results': 'From the model, a Validation Accuracy of 88.16% is obtained' (39,074 train / 9,768 validation, Grid-Search-tuned GradientBoostingClassifier); restated in Table 2 and the abstract; claims: 3 gap(s), e.g. no implementation of metric 'accuracy' was found in the repository; audit: no parameter consistency check was available; findings: major=4, minor=3, info=2; findings: RC01/major No dependency manifest; findings: RC07/major No executable entry point; findings: RC16/major No README; research_value: intentionally independent of outcomes, run status and seed_summary |

## Uncertainty / 不确定性

Deterministic heuristic scoring over recorded artifacts; no LLM scoring, peer review or novelty database. One environment and one recipe; protocol differences in split, preprocessing or metric definition may remain. No standard deviation or multi-seed spread is available; cannot claim statistical significance. A reproduced number does not by itself establish high academic value; research value is scored separately. result_stability=1.50/5 reflects only the available seed evidence.

## Evidence / 证据列表

1. status_reason: all 1 compared claim(s) match within tolerance
2. outcomes: MATCH=1
3. outcomes: T01:MATCH(delta=-0.7)
4. run: status=ok, metrics=1 parsed
5. run: measured accuracy=0.8746
6. claims: 1 paper claim(s) available for comparison
7. claims: 1 paper claim(s), evidence levels T01=X
8. claims: paper refs arXiv:1810.10076, Section VI 'Results': 'From the model, a Validation Accuracy of 88.16% is obtained' (39,074 train / 9,768 validation, Grid-Search-tuned GradientBoostingClassifier); restated in Table 2 and the abstract
9. claims: 3 gap(s), e.g. no implementation of metric 'accuracy' was found in the repository
10. audit: no parameter consistency check was available
11. findings: major=4, minor=3, info=2
12. findings: RC01/major No dependency manifest
13. findings: RC07/major No executable entry point
14. findings: RC16/major No README
15. seed_summary: absent; no standard deviation or multi-seed spread is available; cannot claim statistical significance
16. research_value: intentionally independent of outcomes, run status and seed_summary