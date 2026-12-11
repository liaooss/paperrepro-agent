# Reproduction run — dlinear-etth1

> **Status: REPRODUCED** — reproduced.  
> all 1 compared claim(s) match within tolerance  
> **Recommendation: use as a baseline** — The reported number reproduces within tolerance and the configuration is consistent.

Claims compared: MATCH:1 (tolerance 2.0 points).

## Claim comparison

| Claim | Metric | Paper | Measured | Delta (points) | Status |
|-------|--------|-------|----------|----------------|--------|
| T01 | ETTh1 multivariate forecasting MSE (pred_len=96) | 0.375 | 38.41 | +0.91 | match |

## Static risk findings

- **RC01 (major)** No dependency manifest: No requirements.txt, environment.yml, pyproject.toml or Dockerfile. The environment cannot be rebuilt from the release, so version drift is guaranteed.
- **RC03 (major)** Absolute filesystem paths in source: 38 hard-coded path(s) such as 'C:\\Users\\l\\AppData\\Local\\Temp' point at the authors' machine. Any other checkout has to be patched before it runs.
- **RC13 (major)** Imports not declared in any manifest: 10 module(s) are imported but absent from every dependency file (exp, layers, matplotlib, models, numpy). A clean environment will fail at import time.
- **RC16 (major)** No README: There is no README, so the mapping from paper sections to commands is undocumented.
- **RC17 (major)** Paper claims with no code counterpart: 1 claim(s) have no implementation, dataset or value in the repository (T01). These results cannot be reproduced from this release.
- **RC08 (minor)** README does not say how to install or run: No pip/conda/make invocation was found in the README, so the intended environment and command are left to the reader to guess.
- **RC09 (minor)** No configuration file; hyperparameters are hard-coded: No YAML/JSON/TOML config or hparams module was found, so the paper's hyperparameters have to be reverse-engineered from source code edits.
- **RC12 (minor)** GPU requirement undocumented: The code moves tensors to CUDA but no GPU model, memory size or driver version is stated, so the compute budget of a reproduction is unbounded.
- **RC10 (info)** No tests: Nothing verifies the implementation against known-good behaviour, so a silent bug in the pipeline looks exactly like a reproduction failure.
- **RC15 (info)** No licence file: Without an explicit licence the code is all-rights-reserved by default, which blocks reuse and redistribution even when it runs.

## Consistency audit — paper versus code

| Parameter | Paper says | Code says | Result | Evidence |
|-----------|------------|-----------|--------|----------|
| learning_rate | — | 0.0001 | CODE_ONLY | `run_longExp.py:69` |
| batch_size | — | 32 | CODE_ONLY | `run_longExp.py:67` |
| dropout | — | 0.05 | CODE_ONLY | `run_longExp.py:56` |
| split | test | — | PAPER_ONLY | `D.1 Motivation of NLinear: "test set"` |

None of the paper's stated parameters could be matched to a value in the code, so this audit is inconclusive rather than clean.

## What was run

| | |
|---|---|
| Paper | `E:\Projects\new-project\examples\cases\dlinear-etth1\result\paper\paper.html` |
| Repository | `.scratch\realcases\ltsf` |
| Backend | local |
| Commands | 1 (failed: 0) |
| Wall clock | 0.2 min |
| Local disk | 1.1 GB |
| Recipe source | curated |
| Level | execution plan |

## Evidence

- `Namespace(is_training=1, train_only=False, model_id='ETTh1_336_96', model='DLinear', data='ETTh1', root_path='./dataset/', data_path='ETTh1.csv', features='M', target='OT', freq='h', checkpoints='./ch`
- from `E:\Projects\new-project\examples\cases\dlinear-etth1\result\attempt-1\artifacts\99-eval.log`

## Command log

| # | Command | Exit | Time | Log |
|---|---------|------|------|-----|
| 1 | `"E:\Projects\new-project\.scratch\realcases\ltsf\.paperrepro-venv\Scripts\python.exe" -u run_longExp.py --is_training 1 ` | 0 | 14s | 99-eval.log |

## Plan that was executed

```
plan: dlinear-etth1 (source: curated)
  eval      : {python} -u run_longExp.py --is_training 1 --root_path ./dataset/ --data_path ETTh1.csv --model_id ETTh1_336_96 --model DLinear --data ETTh1 --features M --seq_len 336 --pred_len 96 --enc_in 7 --des Exp --itr 1 --batch_size 32 --learning_rate 0.005 --num_workers 0
  notes     : L3: trains DLinear from scratch on ETTh1. Appendix B.2 of the paper fixes look-back L=336 for LTSF-Linear, so --seq_len 336 --pred_len 96 is used (not the repo default seq_len=96). The release code was pinned at commit 0c113668a3b88c4c4ee586b8c5ec3e539c4de5a6; only a NumPy-2 compatibility fix (np.Inf -> np.inf in utils/tools.py) was applied to the scratch checkout. Dependencies (torch 2.15.0+cpu, numpy 2.5.5, pandas 3.1.2, matplotlib 3.11.2, scipy 1.18.1, scikit-learn 1.10.0) are pre-provisioned in the checkout's .paperrepro-venv; the install step is therefore empty. Cache env vars redirect torch/matplotlib caches inside the workdir because the sandbox denies file deletion outside it. Metric units: compare.py scales 0.375 to 37.5 points, so tolerance_abs=2.0 points corresponds to about 0.02 MSE.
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
| cost | 5.0/5 | 0 min, 1.1 GB on disk |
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
| reproducibility | 5.00/5 | Status reproduced is the primary signal. 1/1 comparable outcome(s) match, 0 close, 0 mismatch; outcome fidelity supplies the second half of the score. | status_reason: all 1 compared claim(s) match within tolerance; outcomes: MATCH=1; outcomes: T01:MATCH(delta=0.914); run: status=ok, metrics=1 parsed; run: measured mse=0.3841; claims: 1 paper claim(s) available for comparison |
| paper_code_consistency | 0.00/5 | Claim evidence and parameter audit are combined deterministically: 1 paper claim(s): X=1; 4 audit row(s): CODE_ONLY=3, PAPER_ONLY=1. 3 explicit claim gap(s) and blocker/major findings are deducted. | claims: 1 paper claim(s), evidence levels T01=X; claims: paper refs arXiv:2205.13504v3 Table 2, DLinear* row, ETTh1 T=96 column (MSE); claims: 3 gap(s), e.g. no implementation of metric 'mse' was found in the repository; audit: CODE_ONLY=3, PAPER_ONLY=1; findings: major=5, minor=3, info=2; findings: RC01/major No dependency manifest; findings: RC03/major Absolute filesystem paths in source; findings: RC13/major Imports not declared in any manifest |
| experiment_completeness | 4.00/5 | Experiment completeness weights claim coverage (1/1 comparable), run completed with 1 metric(s), 4 audit row(s) and 0/0 successful seed run(s). | outcomes: MATCH=1; outcomes: T01:MATCH(delta=0.914); audit: CODE_ONLY=3, PAPER_ONLY=1; seed_summary: absent; no standard deviation or multi-seed spread is available; cannot claim statistical significance; run: status=ok, metrics=1 parsed; run: measured mse=0.3841 |
| result_stability | 1.50/5 | No standard deviation from at least two successful seeds is available (run completed with 1 metric(s)); a single result cannot support a statistical significance claim. | seed_summary: absent; no standard deviation or multi-seed spread is available; cannot claim statistical significance; outcomes: MATCH=1; outcomes: T01:MATCH(delta=0.914) |
| method_clarity | 0.00/5 | Method clarity uses paper/code parameter rows and claim gaps (4 audit row(s) describe stated versus configured method). It measures whether the method is described and implemented coherently, not whether the reported number was matched. | claims: 1 paper claim(s), evidence levels T01=X; claims: paper refs arXiv:2205.13504v3 Table 2, DLinear* row, ETTh1 T=96 column (MSE); claims: 3 gap(s), e.g. no implementation of metric 'mse' was found in the repository; audit: CODE_ONLY=3, PAPER_ONLY=1; findings: major=5, minor=3, info=2; findings: RC01/major No dependency manifest; findings: RC03/major Absolute filesystem paths in source; findings: RC13/major Imports not declared in any manifest |
| research_value | 0.00/5 | Research value is scored only from the paper's quantitative claims, static evidence and non-author-dependent quality findings; reproduction outcomes, run status and seed spread never enter this dimension. 1 paper claim(s): X=1; 4 audit row(s): CODE_ONLY=3, PAPER_ONLY=1. A reproduced number does not prove academic value, and a failed reproduction does not erase it. | claims: 1 paper claim(s), evidence levels T01=X; claims: paper refs arXiv:2205.13504v3 Table 2, DLinear* row, ETTh1 T=96 column (MSE); claims: 3 gap(s), e.g. no implementation of metric 'mse' was found in the repository; audit: CODE_ONLY=3, PAPER_ONLY=1; findings: major=5, minor=3, info=2; findings: RC01/major No dependency manifest; findings: RC03/major Absolute filesystem paths in source; findings: RC13/major Imports not declared in any manifest; research_value: intentionally independent of outcomes, run status and seed_summary |

## Uncertainty / 不确定性

Deterministic heuristic scoring over recorded artifacts; no LLM scoring, peer review or novelty database. One environment and one recipe; protocol differences in split, preprocessing or metric definition may remain. No standard deviation or multi-seed spread is available; cannot claim statistical significance. A reproduced number does not by itself establish high academic value; research value is scored separately. result_stability=1.50/5 reflects only the available seed evidence.

## Evidence / 证据列表

1. status_reason: all 1 compared claim(s) match within tolerance
2. outcomes: MATCH=1
3. outcomes: T01:MATCH(delta=0.914)
4. run: status=ok, metrics=1 parsed
5. run: measured mse=0.3841
6. claims: 1 paper claim(s) available for comparison
7. claims: 1 paper claim(s), evidence levels T01=X
8. claims: paper refs arXiv:2205.13504v3 Table 2, DLinear* row, ETTh1 T=96 column (MSE)
9. claims: 3 gap(s), e.g. no implementation of metric 'mse' was found in the repository
10. audit: CODE_ONLY=3, PAPER_ONLY=1
11. findings: major=5, minor=3, info=2
12. findings: RC01/major No dependency manifest
13. findings: RC03/major Absolute filesystem paths in source
14. findings: RC13/major Imports not declared in any manifest
15. seed_summary: absent; no standard deviation or multi-seed spread is available; cannot claim statistical significance
16. research_value: intentionally independent of outcomes, run status and seed_summary