# Case: UCI Concrete compressive strength — random forest (scientific ML, L3 retrain)

A real random-forest regression on the public UCI Concrete Compressive Strength
data, compared with the random-forest reference row of a 2026 arXiv benchmark paper.

| | |
|---|---|
| Paper | *Correctness and Predictive Uncertainty in Bayesian TSK Fuzzy Regression: A Reproducible Evaluation on Tabular and Building-Meter Data*, Zhiren Xiao, arXiv:2611.01447 (2026) |
| Claim | Table 2 "Main comparison", Random Forest row / Concrete column: R² **0.903**, RMSE **5.180** (means over 30 outer 80/20 splits, seeds starting at 42) |
| Data | UCI Concrete Compressive Strength, `concrete.csv`, 1,030 rows × 8 features, official static endpoint for dataset 165; SHA-256 `8d4b15b6fc68cd932d745cbd663d5ceae66dd54422e99c1e4865f2936ab7e2af` |
| Model | 300 trees, max depth 10, standardised features (the paper's recorded random-forest configuration) |
| Level | L3 — real training, 30 outer 80/20 splits with seeds 42–71 |
| Status | **REPRODUCED** — R² 0.9031 vs paper 0.903, RMSE 5.1783 vs paper 5.180, MATCH |

## Result — real numbers from a real run

```
paper     R^2 0.903,  RMSE 5.180  (arXiv:2611.01447 Table 2, RF / Concrete)
measured  R^2 0.9031, RMSE 5.1783 (30 splits, seeds 42-71)
delta     +0.01 points (tolerance_abs 0.5 points)
status    MATCH / REPRODUCED
run       ok
```

Verbatim from the run's own log (`result/attempt-1/artifacts/99-eval.log`):

```
dataset: concrete.csv rows=1030 features=8 splits=30 seed_start=42
rmse: 5.1783
r2: 0.9031
```

Both the declared R² and the secondary RMSE land on the published values; the
RMSE difference is 0.0017 MPa.

## How to reproduce

```bash
python examples/cases/ub-concrete-rf/prepare.py --dest .scratch/concrete-rf
PYTHONPATH=src python -m paperrepro run \
  https://arxiv.org/abs/2611.01447 \
  --repo .scratch/concrete-rf \
  --recipe examples/cases/ub-concrete-rf/recipe.json \
  --out examples/cases/ub-concrete-rf/result \
  --domain scientific_ml
```

The harness is injected from the case directory via `harness_dir`. The
recorded run used the pre-provisioned Python 3.14 / scikit-learn 1.10 venv;
`install` and `data` are intentionally empty. Runtime is about 15 seconds.

## Risks and limits

- The paper does not publish its code (the supplement says tables come from a
  local rebuild directory). This case reimplements the documented baseline
  configuration with scikit-learn rather than running author code.
- The paper reports means but no per-split standard deviation for this row;
  no significance claim is made.
- The split seeds are interpreted as 42–71 from "split seeds starting at 42";
  this interpretation is supported by the near-exact match of both reported
  metrics, but is not spelled out as a seed list in the paper.
- UCI lists the dataset under CC BY 4.0; no dataset file is committed here.
