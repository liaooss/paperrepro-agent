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