# Case: UCI Concrete compressive strength — SVR (scientific ML, L3 retrain)

A real support-vector regression on the public UCI Concrete Compressive Strength
data, compared with the SVR reference row of a 2026 arXiv benchmark paper.

| | |
|---|---|
| Paper | *Correctness and Predictive Uncertainty in Bayesian TSK Fuzzy Regression: A Reproducible Evaluation on Tabular and Building-Meter Data*, Zhiren Xiao, arXiv:2611.01447 (2026) |
| Claim | Table 2 "Main comparison", SVR row / Concrete column: R² **0.643**, RMSE **9.967** (means over 30 outer 80/20 splits, seeds starting at 42) |
| Data | UCI Concrete Compressive Strength, `concrete.csv`, 1,030 rows × 8 features, official static endpoint for dataset 165; SHA-256 `8d4b15b6fc68cd932d745cbd663d5ceae66dd54422e99c1e4865f2936ab7e2af` |
| Model | RBF SVR, C = 1, gamma = scale, standardised features (the paper's recorded SVR configuration) |
| Level | L3 — real training, 30 outer 80/20 splits with seeds 42–71 |
| Status | **REPRODUCED** — R² 0.6429 vs paper 0.643, RMSE 9.9666 vs paper 9.967, MATCH |

## Result — real numbers from a real run

```
paper     R^2 0.643, RMSE 9.967  (arXiv:2611.01447 Table 2, SVR / Concrete)
measured  R^2 0.6429, RMSE 9.9666 (30 splits, seeds 42-71)
delta     -0.01 points (tolerance_abs 0.5 points)
status    MATCH / REPRODUCED
run       ok
```

Verbatim from the run's own log (`result/attempt-1/artifacts/99-eval.log`):

```
dataset: concrete.csv rows=1030 features=8 splits=30 seed_start=42
rmse: 9.9666
r2: 0.6429
```

The secondary RMSE agrees with the published value to four decimals.

## How to reproduce

```bash
python examples/cases/ub-concrete-svr/prepare.py --dest .scratch/concrete-svr
PYTHONPATH=src python -m paperrepro run \
  https://arxiv.org/abs/2611.01447 \
  --repo .scratch/concrete-svr \
  --recipe examples/cases/ub-concrete-svr/recipe.json \
  --out examples/cases/ub-concrete-svr/result \
  --domain scientific_ml
```

The harness is injected from the case directory via `harness_dir`. The
recorded run used the pre-provisioned Python 3.14 / scikit-learn 1.10 venv;
`install` and `data` are intentionally empty. Runtime is about 3 seconds.

## Risks and limits

- The paper does not publish its code; this case reimplements the documented
  baseline configuration with scikit-learn.
- SVR is much weaker than the random forest on this dataset; the low R² is the
  paper's own reported value, not a failed run.
- The split seeds are interpreted as 42–71 from "split seeds starting at 42".
- UCI lists the dataset under CC BY 4.0; no dataset file is committed here.
