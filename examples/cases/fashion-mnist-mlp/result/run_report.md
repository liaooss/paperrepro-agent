# Reproduction run — fashion-mnist-mlp

> **Status: REPRODUCED** — reproduced.  
> all 1 compared claim(s) match within tolerance  
> **Recommendation: use as a baseline** — The reported number reproduces within tolerance and the configuration is consistent.

Claims compared: MATCH:1 (tolerance 3.0 points).

## Claim comparison

| Claim | Metric | Paper | Measured | Delta (points) | Status |
|-------|--------|-------|----------|----------------|--------|
| T01 | Fashion-MNIST test accuracy, MLP hidden=[100] | 0.871 | 87.93 | +0.83 | match |

## Static risk findings

- **RC01 (major)** No dependency manifest: No requirements.txt, environment.yml, pyproject.toml or Dockerfile. The environment cannot be rebuilt from the release, so version drift is guaranteed.
- **RC03 (major)** Absolute filesystem paths in source: 8 hard-coded path(s) such as 'C:\\Users\\l\\AppData\\Local\\Temp' point at the authors' machine. Any other checkout has to be patched before it runs.
- **RC07 (major)** No executable entry point: No __main__ guard, CLI parser or conventional entry script (train.py, eval.py, ...). There is nothing obvious to run.
- **RC13 (major)** Imports not declared in any manifest: 1 module(s) are imported but absent from every dependency file (numpy). A clean environment will fail at import time.
- **RC16 (major)** No README: There is no README, so the mapping from paper sections to commands is undocumented.
- **RC06 (minor)** No random-seed control: Nothing in the repository fixes random, numpy or framework seeds, so a re-run samples a different point in the training distribution and the reported number cannot be reproduced exactly.
- **RC08 (minor)** README does not say how to install or run: No pip/conda/make invocation was found in the README, so the intended environment and command are left to the reader to guess.
- **RC09 (minor)** No configuration file; hyperparameters are hard-coded: No YAML/JSON/TOML config or hparams module was found, so the paper's hyperparameters have to be reverse-engineered from source code edits.
- **RC10 (info)** No tests: Nothing verifies the implementation against known-good behaviour, so a silent bug in the pipeline looks exactly like a reproduction failure.
- **RC15 (info)** No licence file: Without an explicit licence the code is all-rights-reserved by default, which blocks reuse and redistribution even when it runs.

## Consistency audit — paper versus code

| Parameter | Paper says | Code says | Result | Evidence |
|-----------|------------|-----------|--------|----------|
| split | training | — | PAPER_ONLY | `Title: Fashion-MNIST: a Novel Image Dataset for Benchmarking Machine Learning Algorithms: "training set"` |

None of the paper's stated parameters could be matched to a value in the code, so this audit is inconclusive rather than clean.

## What was run

| | |
|---|---|
| Paper | `E:\Projects\new-project\examples\cases\fashion-mnist-mlp\result\paper\paper.html` |
| Repository | `.scratch\realcases\fm` |
| Backend | local |
| Commands | 1 (failed: 0) |
| Wall clock | 0.8 min |
| Local disk | 0.4 GB |
| Recipe source | curated |
| Level | execution plan |

## Evidence

- `accuracy: 0.8793`
- from `E:\Projects\new-project\examples\cases\fashion-mnist-mlp\result\attempt-1\artifacts\99-eval.log`

## Command log

| # | Command | Exit | Time | Log |
|---|---------|------|------|-----|
| 1 | `"E:\Projects\new-project\.scratch\realcases\fm\.paperrepro-venv\Scripts\python.exe" .paperrepro-harness/eval_mlp.py --da` | 0 | 49s | 99-eval.log |

## Plan that was executed

```
plan: fashion-mnist-mlp (source: curated)
  eval      : {python} {harness}/eval_mlp.py --data data/fashion --seed 42
  notes     : L3: trains MLPClassifier(hidden_layer_sizes=(100,), activation='relu') on Fashion-MNIST. harness mirrors benchmark/runner.py at commit b2617bb: StandardScaler fitted on train, shuffled train, 10k test split. The paper reports the mean of 5 shuffles; this recipe uses one fixed seed (42), so a few points of spread are expected. compare.py converts the fraction-valued target and measurement to percentage points before taking the delta. Dependencies (scikit-learn 1.10.0, numpy 2.5.5, scipy 1.18.1, pandas 3.1.2) are pre-installed in the reusable .paperrepro-venv; install is empty because pip cannot create temp directories under this sandbox. The IDX .gz data is vendored in data/fashion/ (all four files gzip-verified).
```

## Recommendation

**use as a baseline.** The reported number reproduces within tolerance and the configuration is consistent.

Conditions:

- cite the measured value, not the paper's, when you compare against it
- keep the recipe with your results so the comparison can be re-run

Re-running: about 1 min per run; a 3-seed comparison costs ~0.0 machine-hours, plus your own data preparation.

## Viability

| Dimension | Score | Note |
|-----------|-------|------|
| executability | 5.0/5 | run status ok |
| fidelity | 5.0/5 | 1/1 claims match |
| cost | 5.0/5 | 1 min, 0.4 GB on disk |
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
- Rationale / 理由: 复现结论为 reproduced（REPRODUCED）：all 1 compared claim(s) match within tolerance. 可复现性 5.00/5，科研参考价值 0.42/5，两者按不同证据独立评分。 原则：复现成功不等于学术价值高；无法复现不等于无价值；没有标准差或多 seeds 时不能声称统计显著。Reproduction success is not academic value; failure to reproduce is not evidence of no value; without standard deviation or multiple seeds we make no claim of statistical significance. 建议 CAUTIOUS：the run disagreed with the paper or the release contradicts it; value remains a separate question。

## Dimensions / 六维评价

| Dimension | Score | Rationale | Evidence |
|-----------|-------|------------|----------|
| reproducibility | 5.00/5 | Status reproduced is the primary signal. 1/1 comparable outcome(s) match, 0 close, 0 mismatch; outcome fidelity supplies the second half of the score. | status_reason: all 1 compared claim(s) match within tolerance; outcomes: MATCH=1; outcomes: T01:MATCH(delta=0.83); run: status=ok, metrics=1 parsed; run: measured accuracy=0.8793; claims: 1 paper claim(s) available for comparison |
| paper_code_consistency | 0.00/5 | Claim evidence and parameter audit are combined deterministically: 1 paper claim(s): E3=1; 1 audit row(s): PAPER_ONLY=1. 3 explicit claim gap(s) and blocker/major findings are deducted. | claims: 1 paper claim(s), evidence levels T01=E3; claims: paper refs arXiv:1708.07747 Table 3, MLPClassifier row, Fashion column; claims: 3 gap(s), e.g. dataset 'Fashion-MNIST' is never referenced in the repository; audit: PAPER_ONLY=1; findings: major=5, minor=3, info=2; findings: RC01/major No dependency manifest; findings: RC03/major Absolute filesystem paths in source; findings: RC07/major No executable entry point |
| experiment_completeness | 3.33/5 | Experiment completeness weights claim coverage (1/1 comparable), run completed with 1 metric(s), 1 audit row(s) and 0/0 successful seed run(s). | outcomes: MATCH=1; outcomes: T01:MATCH(delta=0.83); audit: PAPER_ONLY=1; seed_summary: absent; no standard deviation or multi-seed spread is available; cannot claim statistical significance; run: status=ok, metrics=1 parsed; run: measured accuracy=0.8793 |
| result_stability | 1.50/5 | No standard deviation from at least two successful seeds is available (run completed with 1 metric(s)); a single result cannot support a statistical significance claim. | seed_summary: absent; no standard deviation or multi-seed spread is available; cannot claim statistical significance; outcomes: MATCH=1; outcomes: T01:MATCH(delta=0.83) |
| method_clarity | 1.00/5 | Method clarity uses paper/code parameter rows and claim gaps (1 audit row(s) describe stated versus configured method). It measures whether the method is described and implemented coherently, not whether the reported number was matched. | claims: 1 paper claim(s), evidence levels T01=E3; claims: paper refs arXiv:1708.07747 Table 3, MLPClassifier row, Fashion column; claims: 3 gap(s), e.g. dataset 'Fashion-MNIST' is never referenced in the repository; audit: PAPER_ONLY=1; findings: major=5, minor=3, info=2; findings: RC01/major No dependency manifest; findings: RC03/major Absolute filesystem paths in source; findings: RC07/major No executable entry point |
| research_value | 0.42/5 | Research value is scored only from the paper's quantitative claims, static evidence and non-author-dependent quality findings; reproduction outcomes, run status and seed spread never enter this dimension. 1 paper claim(s): E3=1; 1 audit row(s): PAPER_ONLY=1. A reproduced number does not prove academic value, and a failed reproduction does not erase it. | claims: 1 paper claim(s), evidence levels T01=E3; claims: paper refs arXiv:1708.07747 Table 3, MLPClassifier row, Fashion column; claims: 3 gap(s), e.g. dataset 'Fashion-MNIST' is never referenced in the repository; audit: PAPER_ONLY=1; findings: major=5, minor=3, info=2; findings: RC01/major No dependency manifest; findings: RC03/major Absolute filesystem paths in source; findings: RC07/major No executable entry point; research_value: intentionally independent of outcomes, run status and seed_summary |

## Uncertainty / 不确定性

Deterministic heuristic scoring over recorded artifacts; no LLM scoring, peer review or novelty database. One environment and one recipe; protocol differences in split, preprocessing or metric definition may remain. No standard deviation or multi-seed spread is available; cannot claim statistical significance. A reproduced number does not by itself establish high academic value; research value is scored separately. result_stability=1.50/5 reflects only the available seed evidence.

## Evidence / 证据列表

1. status_reason: all 1 compared claim(s) match within tolerance
2. outcomes: MATCH=1
3. outcomes: T01:MATCH(delta=0.83)
4. run: status=ok, metrics=1 parsed
5. run: measured accuracy=0.8793
6. claims: 1 paper claim(s) available for comparison
7. claims: 1 paper claim(s), evidence levels T01=E3
8. claims: paper refs arXiv:1708.07747 Table 3, MLPClassifier row, Fashion column
9. claims: 3 gap(s), e.g. dataset 'Fashion-MNIST' is never referenced in the repository
10. audit: PAPER_ONLY=1
11. findings: major=5, minor=3, info=2
12. findings: RC01/major No dependency manifest
13. findings: RC03/major Absolute filesystem paths in source
14. findings: RC07/major No executable entry point
15. seed_summary: absent; no standard deviation or multi-seed spread is available; cannot claim statistical significance
16. research_value: intentionally independent of outcomes, run status and seed_summary