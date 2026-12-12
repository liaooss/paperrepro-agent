# Reproduction run — perovskite-tau

> **Status: REPRODUCED** — reproduced.  
> all 1 compared claim(s) match within tolerance  
> **Recommendation: use as a baseline** — The reported number reproduces within tolerance and the configuration is consistent.

Claims compared: MATCH:1 (tolerance 1.0 points).

## Claim comparison

| Claim | Metric | Paper | Measured | Delta (points) | Status |
|-------|--------|-------|----------|----------------|--------|
| T01 | Tolerance-factor tau classification accuracy on 576 ABX3 solids (fraction) | 0.92 | 91.67 | -0.33 | match |

## Domain adapter

- Domain: scientific_ml
- Task type: scientific_regression
- Metrics identified: accuracy, auprc, map, em, dice
- Confidence: 0.39
- Note: paper text mentions "materials science"
- Note: metrics found in text: accuracy, auprc, map, em, dice
- Note: datasets found in text: coco
- Note: manual confirmation required: no stdlib evaluator for auprc, map, em, dice
- Note: manual confirmation required

## Static risk findings

- **RC01 (major)** No dependency manifest: No requirements.txt, environment.yml, pyproject.toml or Dockerfile. The environment cannot be rebuilt from the release, so version drift is guaranteed.
- **RC03 (major)** Absolute filesystem paths in source: 6 hard-coded path(s) such as 'C:\\\\Users\\\\Chris\\\\Anaconda3\\\\lib\\\\site-packages\\\\matplotlib\\\\pyplot.py' point at the authors' machine. Any other checkout has to be patched before it runs.
- **RC13 (major)** Imports not declared in any manifest: 3 module(s) are imported but absent from every dependency file (numpy, pandas, sklearn). A clean environment will fail at import time.
- **RC08 (minor)** README does not say how to install or run: No pip/conda/make invocation was found in the README, so the intended environment and command are left to the reader to guess.
- **RC10 (info)** No tests: Nothing verifies the implementation against known-good behaviour, so a silent bug in the pipeline looks exactly like a reproduction failure.

## Consistency audit — paper versus code

| Parameter | Paper says | Code says | Result | Evidence |
|-----------|------------|-----------|--------|----------|
| split | training | — | PAPER_ONLY | `Title: New Tolerance Factor to Predict the Stability of Perovskite Oxides and Halides: "training set"` |

None of the paper's stated parameters could be matched to a value in the code, so this audit is inconclusive rather than clean.

## What was run

| | |
|---|---|
| Paper | `E:\Projects\new-project\examples\cases\perovskite-tau\result\paper\paper.html` |
| Repository | `.scratch\perovskite` |
| Backend | local |
| Commands | 1 (failed: 0) |
| Wall clock | 0.0 min |
| Local disk | 0.0 GB |
| Recipe source | curated |
| Level | L2 - released weights, no training |

## Evidence

- `accuracy: 0.9167`
- from `E:\Projects\new-project\examples\cases\perovskite-tau\result\attempt-1\artifacts\99-eval.log`

## Command log

| # | Command | Exit | Time | Log |
|---|---------|------|------|-----|
| 1 | `"E:\Projects\new-project\.scratch\perovskite\.paperrepro-venv\Scripts\python.exe" .paperrepro-harness/eval_tau.py --data` | 0 | 0s | 99-eval.log |

## Plan that was executed

```
plan: perovskite-tau (source: curated)
  eval      : {python} {harness}/eval_tau.py --data TableS1.csv
  notes     : L2-style evidence check: the release ships TableS1.csv with tau/t predictions already computed, so this case counts agreement between exp_label and tau_pred (no training, no featurization). The paper states 92% in a figure caption and abstract, not a numbered table cell; the recipe target records that exact provenance. compare.py normalises the fraction 0.92 to 92 points. The same file also yields Goldschmidt t accuracy 0.7378 (paper: 74%, Fig. 2A caption) printed as a secondary line. Data and pandas are pre-provisioned in the checkout; install/data are empty. Do not confuse the 92% in-sample figure with the 91% independent-generalisation number in the abstract.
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
| cost | 5.0/5 | 0 min, 0.0 GB on disk |
| comparability | 3.0/5 | protocol must be checked by hand: split, preprocessing and metric definition |
| openness | 5.0/5 | licence present |

**Overall 4.6/5 → use as a baseline.**

## Limits of this run

- One environment, one seed, one machine. A match here is evidence, not proof.
- The comparison covers only claims whose metric the run actually printed.
- Protocol differences (split, preprocessing, metric definition) are not detected automatically; check them before quoting these numbers in a paper.


# Research Reference Evaluation / 科研参考价值评价

## Conclusion / 结论

- Reproducibility status / 复现结论: `REPRODUCED`
- Recommendation / 建议: `CAUTIOUS` — use with caution
- Rationale / 理由: 复现结论为 reproduced（REPRODUCED）：all 1 compared claim(s) match within tolerance. 可复现性 5.00/5，科研参考价值 0.82/5，两者按不同证据独立评分。 原则：复现成功不等于学术价值高；无法复现不等于无价值；没有标准差或多 seeds 时不能声称统计显著。Reproduction success is not academic value; failure to reproduce is not evidence of no value; without standard deviation or multiple seeds we make no claim of statistical significance. 建议 CAUTIOUS：the run disagreed with the paper or the release contradicts it; value remains a separate question。

## Dimensions / 六维评价

| Dimension | Score | Rationale | Evidence |
|-----------|-------|------------|----------|
| reproducibility | 5.00/5 | Status reproduced is the primary signal. 1/1 comparable outcome(s) match, 0 close, 0 mismatch; outcome fidelity supplies the second half of the score. | status_reason: all 1 compared claim(s) match within tolerance; outcomes: MATCH=1; outcomes: T01:MATCH(delta=-0.33); run: status=ok, metrics=1 parsed; run: measured accuracy=0.9167; claims: 1 paper claim(s) available for comparison |
| paper_code_consistency | 0.40/5 | Claim evidence and parameter audit are combined deterministically: 1 paper claim(s): E3=1; 1 audit row(s): PAPER_ONLY=1. 2 explicit claim gap(s) and blocker/major findings are deducted. | claims: 1 paper claim(s), evidence levels T01=E3; claims: paper refs arXiv:1801.07700, Fig. 2B caption (tau < 4.18 gives 92% on 576 ABX3); underlying data in Table S1 columns exp_label vs tau_pred; claims: 2 gap(s), e.g. no implementation of metric 'accuracy' was found in the repository; audit: PAPER_ONLY=1; findings: major=3, minor=1, info=1; findings: RC01/major No dependency manifest; findings: RC03/major Absolute filesystem paths in source; findings: RC13/major Imports not declared in any manifest |
| experiment_completeness | 3.33/5 | Experiment completeness weights claim coverage (1/1 comparable), run completed with 1 metric(s), 1 audit row(s) and 0/0 successful seed run(s). | outcomes: MATCH=1; outcomes: T01:MATCH(delta=-0.33); audit: PAPER_ONLY=1; seed_summary: absent; no standard deviation or multi-seed spread is available; cannot claim statistical significance; run: status=ok, metrics=1 parsed; run: measured accuracy=0.9167 |
| result_stability | 1.50/5 | No standard deviation from at least two successful seeds is available (run completed with 1 metric(s)); a single result cannot support a statistical significance claim. | seed_summary: absent; no standard deviation or multi-seed spread is available; cannot claim statistical significance; outcomes: MATCH=1; outcomes: T01:MATCH(delta=-0.33) |
| method_clarity | 1.50/5 | Method clarity uses paper/code parameter rows and claim gaps (1 audit row(s) describe stated versus configured method). It measures whether the method is described and implemented coherently, not whether the reported number was matched. | claims: 1 paper claim(s), evidence levels T01=E3; claims: paper refs arXiv:1801.07700, Fig. 2B caption (tau < 4.18 gives 92% on 576 ABX3); underlying data in Table S1 columns exp_label vs tau_pred; claims: 2 gap(s), e.g. no implementation of metric 'accuracy' was found in the repository; audit: PAPER_ONLY=1; findings: major=3, minor=1, info=1; findings: RC01/major No dependency manifest; findings: RC03/major Absolute filesystem paths in source; findings: RC13/major Imports not declared in any manifest |
| research_value | 0.82/5 | Research value is scored only from the paper's quantitative claims, static evidence and non-author-dependent quality findings; reproduction outcomes, run status and seed spread never enter this dimension. 1 paper claim(s): E3=1; 1 audit row(s): PAPER_ONLY=1. A reproduced number does not prove academic value, and a failed reproduction does not erase it. | claims: 1 paper claim(s), evidence levels T01=E3; claims: paper refs arXiv:1801.07700, Fig. 2B caption (tau < 4.18 gives 92% on 576 ABX3); underlying data in Table S1 columns exp_label vs tau_pred; claims: 2 gap(s), e.g. no implementation of metric 'accuracy' was found in the repository; audit: PAPER_ONLY=1; findings: major=3, minor=1, info=1; findings: RC01/major No dependency manifest; findings: RC03/major Absolute filesystem paths in source; findings: RC13/major Imports not declared in any manifest; research_value: intentionally independent of outcomes, run status and seed_summary |

## Uncertainty / 不确定性

Deterministic heuristic scoring over recorded artifacts; no LLM scoring, peer review or novelty database. One environment and one recipe; protocol differences in split, preprocessing or metric definition may remain. No standard deviation or multi-seed spread is available; cannot claim statistical significance. A reproduced number does not by itself establish high academic value; research value is scored separately. result_stability=1.50/5 reflects only the available seed evidence.

## Evidence / 证据列表

1. status_reason: all 1 compared claim(s) match within tolerance
2. outcomes: MATCH=1
3. outcomes: T01:MATCH(delta=-0.33)
4. run: status=ok, metrics=1 parsed
5. run: measured accuracy=0.9167
6. claims: 1 paper claim(s) available for comparison
7. claims: 1 paper claim(s), evidence levels T01=E3
8. claims: paper refs arXiv:1801.07700, Fig. 2B caption (tau < 4.18 gives 92% on 576 ABX3); underlying data in Table S1 columns exp_label vs tau_pred
9. claims: 2 gap(s), e.g. no implementation of metric 'accuracy' was found in the repository
10. audit: PAPER_ONLY=1
11. findings: major=3, minor=1, info=1
12. findings: RC01/major No dependency manifest
13. findings: RC03/major Absolute filesystem paths in source
14. findings: RC13/major Imports not declared in any manifest
15. seed_summary: absent; no standard deviation or multi-seed spread is available; cannot claim statistical significance
16. research_value: intentionally independent of outcomes, run status and seed_summary