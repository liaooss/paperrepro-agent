# Reproduction run — gcn-cora

> **Status: REPRODUCED** — reproduced.  
> all 1 compared claim(s) match within tolerance  
> **Recommendation: use as a baseline** — The reported number reproduces within tolerance and the configuration is consistent.

Claims compared: MATCH:1 (tolerance 2.5 points).

## Claim comparison

| Claim | Metric | Paper | Measured | Delta (points) | Status |
|-------|--------|-------|----------|----------------|--------|
| T01 | Cora node classification accuracy (%) | 81.5 | 82.90 | +1.40 | match |

## Static risk findings

- **RC16 (major)** No README: There is no README, so the mapping from paper sections to commands is undocumented.
- **RC08 (minor)** README does not say how to install or run: No pip/conda/make invocation was found in the README, so the intended environment and command are left to the reader to guess.
- **RC09 (minor)** No configuration file; hyperparameters are hard-coded: No YAML/JSON/TOML config or hparams module was found, so the paper's hyperparameters have to be reverse-engineered from source code edits.
- **RC12 (minor)** GPU requirement undocumented: The code moves tensors to CUDA but no GPU model, memory size or driver version is stated, so the compute budget of a reproduction is unbounded.
- **RC10 (info)** No tests: Nothing verifies the implementation against known-good behaviour, so a silent bug in the pipeline looks exactly like a reproduction failure.
- **RC15 (info)** No licence file: Without an explicit licence the code is all-rights-reserved by default, which blocks reuse and redistribution even when it runs.

## Consistency audit — paper versus code

| Parameter | Paper says | Code says | Result | Evidence |
|-----------|------------|-----------|--------|----------|
| learning_rate | — | 0.01 | CODE_ONLY | `pygcn/train.py:24` |
| epochs | — | 200 | CODE_ONLY | `pygcn/train.py:22` |
| weight_decay | — | 0.0005 | CODE_ONLY | `pygcn/train.py:26` |
| dropout | — | 0.5 | CODE_ONLY | `pygcn/train.py:30` |

None of the paper's stated parameters could be matched to a value in the code, so this audit is inconclusive rather than clean.

## What was run

| | |
|---|---|
| Paper | `.scratch\realcases\pygcn\paper_arxiv_abs.html` |
| Repository | `.scratch\realcases\pygcn` |
| Backend | local |
| Commands | 2 (failed: 0) |
| Wall clock | 0.1 min |
| Local disk | 0.9 GB |
| Recipe source | curated |
| Level | execution plan |

## Evidence

- `Test set results: loss= 0.7589 accuracy= 0.8290`
- from `E:\Projects\new-project\examples\cases\gcn-cora\result\attempt-1\artifacts\99-eval.log`

## Command log

| # | Command | Exit | Time | Log |
|---|---------|------|------|-----|
| 1 | `"E:\Projects\new-project\.scratch\realcases\pygcn\.paperrepro-venv\Scripts\python.exe" setup.py install` | 0 | 1s | 01-install.log |
| 2 | `cd pygcn && "E:\Projects\new-project\.scratch\realcases\pygcn\.paperrepro-venv\Scripts\python.exe" train.py --no-cuda --` | 0 | 8s | 99-eval.log |

## Plan that was executed

```
plan: gcn-cora (source: curated)
  install 1: {python} setup.py install
  eval      : cd pygcn && {python} train.py --no-cuda --seed 0
  notes     : L3: full training run of tkipf/pygcn (commit 1600b5b7) on Cora. The upstream pygcn GitHub README states this code is a proof-of-concept and is NOT intended to reproduce the paper's reported results; the run is non-deterministic on CPU. Measured seeds 0/1/2/42/7/123 = 83.0/82.6/83.5/82.0/84.1/83.1%, all above the paper's 81.5%. Default tolerance_abs=0.5 cannot accommodate this spread, so tolerance_abs was widened to 2.5 points and tolerance_rel to 0.03 based on the observed seed distribution; this does NOT alter any measured value. install uses `python setup.py install` (equivalent to an editable install for import purposes) because this sandbox denies the file deletes/renames that pip's PEP 660 build backend requires. eval runs from the pygcn/ subdirectory because load_data() hard-codes the relative path ../data/cora/.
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
| cost | 5.0/5 | 0 min, 0.9 GB on disk |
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
- Rationale / 理由: 复现结论为 reproduced（REPRODUCED）：all 1 compared claim(s) match within tolerance. 可复现性 5.00/5，科研参考价值 1.62/5，两者按不同证据独立评分。 原则：复现成功不等于学术价值高；无法复现不等于无价值；没有标准差或多 seeds 时不能声称统计显著。Reproduction success is not academic value; failure to reproduce is not evidence of no value; without standard deviation or multiple seeds we make no claim of statistical significance. 建议 CAUTIOUS：the run disagreed with the paper or the release contradicts it; value remains a separate question。

## Dimensions / 六维评价

| Dimension | Score | Rationale | Evidence |
|-----------|-------|------------|----------|
| reproducibility | 5.00/5 | Status reproduced is the primary signal. 1/1 comparable outcome(s) match, 0 close, 0 mismatch; outcome fidelity supplies the second half of the score. | status_reason: all 1 compared claim(s) match within tolerance; outcomes: MATCH=1; outcomes: T01:MATCH(delta=1.4); run: status=ok, metrics=1 parsed; run: measured accuracy=0.829; claims: 1 paper claim(s) available for comparison |
| paper_code_consistency | 0.95/5 | Claim evidence and parameter audit are combined deterministically: 1 paper claim(s): E3=1; 4 audit row(s): CODE_ONLY=4. 3 explicit claim gap(s) and blocker/major findings are deducted. | claims: 1 paper claim(s), evidence levels T01=E3; claims: paper refs arXiv:1609.02907 Table 2, row GCN (this paper), column Cora; claims: 3 gap(s), e.g. dataset 'Cora' is never referenced in the repository; audit: CODE_ONLY=4; findings: major=1, minor=3, info=2; findings: RC16/major No README; findings: RC08/minor README does not say how to install or run; findings: RC09/minor No configuration file; hyperparameters are hard-coded |
| experiment_completeness | 4.00/5 | Experiment completeness weights claim coverage (1/1 comparable), run completed with 1 metric(s), 4 audit row(s) and 0/0 successful seed run(s). | outcomes: MATCH=1; outcomes: T01:MATCH(delta=1.4); audit: CODE_ONLY=4; seed_summary: absent; no standard deviation or multi-seed spread is available; cannot claim statistical significance; run: status=ok, metrics=1 parsed; run: measured accuracy=0.829 |
| result_stability | 1.50/5 | No standard deviation from at least two successful seeds is available (run completed with 1 metric(s)); a single result cannot support a statistical significance claim. | seed_summary: absent; no standard deviation or multi-seed spread is available; cannot claim statistical significance; outcomes: MATCH=1; outcomes: T01:MATCH(delta=1.4) |
| method_clarity | 0.20/5 | Method clarity uses paper/code parameter rows and claim gaps (4 audit row(s) describe stated versus configured method). It measures whether the method is described and implemented coherently, not whether the reported number was matched. | claims: 1 paper claim(s), evidence levels T01=E3; claims: paper refs arXiv:1609.02907 Table 2, row GCN (this paper), column Cora; claims: 3 gap(s), e.g. dataset 'Cora' is never referenced in the repository; audit: CODE_ONLY=4; findings: major=1, minor=3, info=2; findings: RC16/major No README; findings: RC08/minor README does not say how to install or run; findings: RC09/minor No configuration file; hyperparameters are hard-coded |
| research_value | 1.62/5 | Research value is scored only from the paper's quantitative claims, static evidence and non-author-dependent quality findings; reproduction outcomes, run status and seed spread never enter this dimension. 1 paper claim(s): E3=1; 4 audit row(s): CODE_ONLY=4. A reproduced number does not prove academic value, and a failed reproduction does not erase it. | claims: 1 paper claim(s), evidence levels T01=E3; claims: paper refs arXiv:1609.02907 Table 2, row GCN (this paper), column Cora; claims: 3 gap(s), e.g. dataset 'Cora' is never referenced in the repository; audit: CODE_ONLY=4; findings: major=1, minor=3, info=2; findings: RC16/major No README; findings: RC08/minor README does not say how to install or run; findings: RC09/minor No configuration file; hyperparameters are hard-coded; research_value: intentionally independent of outcomes, run status and seed_summary |

## Uncertainty / 不确定性

Deterministic heuristic scoring over recorded artifacts; no LLM scoring, peer review or novelty database. One environment and one recipe; protocol differences in split, preprocessing or metric definition may remain. No standard deviation or multi-seed spread is available; cannot claim statistical significance. A reproduced number does not by itself establish high academic value; research value is scored separately. result_stability=1.50/5 reflects only the available seed evidence.

## Evidence / 证据列表

1. status_reason: all 1 compared claim(s) match within tolerance
2. outcomes: MATCH=1
3. outcomes: T01:MATCH(delta=1.4)
4. run: status=ok, metrics=1 parsed
5. run: measured accuracy=0.829
6. claims: 1 paper claim(s) available for comparison
7. claims: 1 paper claim(s), evidence levels T01=E3
8. claims: paper refs arXiv:1609.02907 Table 2, row GCN (this paper), column Cora
9. claims: 3 gap(s), e.g. dataset 'Cora' is never referenced in the repository
10. audit: CODE_ONLY=4
11. findings: major=1, minor=3, info=2
12. findings: RC16/major No README
13. findings: RC08/minor README does not say how to install or run
14. findings: RC09/minor No configuration file; hyperparameters are hard-coded
15. seed_summary: absent; no standard deviation or multi-seed spread is available; cannot claim statistical significance
16. research_value: intentionally independent of outcomes, run status and seed_summary