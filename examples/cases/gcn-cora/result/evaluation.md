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