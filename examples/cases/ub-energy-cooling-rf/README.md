# Case: UCI Energy Efficiency cooling load — random forest (scientific ML, L3 retrain)

A real random-forest regression on the public UCI Energy Efficiency (ENB2012)
data, compared with the RF reference row of a 2026 arXiv benchmark paper.

| | |
|---|---|
| Paper | *Correctness and Predictive Uncertainty in Bayesian TSK Fuzzy Regression: A Reproducible Evaluation on Tabular and Building-Meter Data*, Zhiren Xiao, arXiv:2611.01447 (2026) |
| Claim | Table 2 "Main comparison", Random Forest row / Energy-Cooling column: R² **0.969**, RMSE **1.663** (means over 30 outer 80/20 splits, seeds starting at 42) |
| Data | UCI Energy Efficiency, `energy.csv`, 768 rows × 8 input features, official static endpoint for dataset 242; SHA-256 `db44dbe453acd464b5cf65be2fb01a28aa9c5b2630300e65fbe28cde35f5d96f` |
| Model | 300 trees, max depth 10, standardised features (the paper's recorded random-forest configuration) |
| Level | L3 — real training, 30 outer 80/20 splits with seeds 42–71 |
| Status | **REPRODUCED** — R² 0.9687 vs paper 0.969, RMSE 1.6663 vs paper 1.663, MATCH |

## Result — real numbers from a real run

```
paper     R^2 0.969, RMSE 1.663  (arXiv:2611.01447 Table 2, RF / Energy-Cooling)
measured  R^2 0.9687, RMSE 1.6663 (30 splits, seeds 42-71)
delta     -0.03 points (tolerance_abs 0.5 points)
status    MATCH / REPRODUCED
run       ok
```

Verbatim from the run's own log (`result/attempt-1/artifacts/99-eval.log`):

```
dataset: energy.csv target=Y2 rows=768 features=8 splits=30 seed_start=42
rmse: 1.6663
r2: 0.9687
```

Only the eight UCI geometric inputs are used; `Y1` (heating load) is a second
target column and is never fed to the model.

## How to reproduce

```bash
python examples/cases/ub-energy-cooling-rf/prepare.py --dest .scratch/energy-cooling-rf
PYTHONPATH=src python -m paperrepro run \
  https://arxiv.org/abs/2611.01447 \
  --repo .scratch/energy-cooling-rf \
  --recipe examples/cases/ub-energy-cooling-rf/recipe.json \
  --out examples/cases/ub-energy-cooling-rf/result \
  --domain scientific_ml
```

The harness is injected from the case directory via `harness_dir`. The
recorded run used the pre-provisioned Python 3.14 / scikit-learn 1.10 venv;
`install` and `data` are intentionally empty. Runtime is about 15 seconds.

## Risks and limits

- The paper does not publish its code; this case reimplements the documented
  baseline configuration with scikit-learn.
- The split seeds are interpreted as 42–71 from "split seeds starting at 42";
  both reported metrics land on the published values under that reading.
- UCI lists the dataset under CC BY 4.0; no dataset file is committed here.
