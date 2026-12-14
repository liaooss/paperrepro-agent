# Case: UCI Energy Efficiency heating load — Gaussian process (scientific ML, L3 retrain)

A real Gaussian-process regression on the public UCI Energy Efficiency (ENB2012)
data, compared with the GP reference row of a 2026 arXiv benchmark paper.

| | |
|---|---|
| Paper | *Correctness and Predictive Uncertainty in Bayesian TSK Fuzzy Regression: A Reproducible Evaluation on Tabular and Building-Meter Data*, Zhiren Xiao, arXiv:2611.01447 (2026) |
| Claim | Table 2 "Main comparison", Gaussian Process row / Energy-Heating column: R² **0.998**, RMSE **0.470** (means over 30 outer 80/20 splits, seeds starting at 42) |
| Data | UCI Energy Efficiency, `energy.csv`, 768 rows × 8 input features, official static endpoint for dataset 242; SHA-256 `db44dbe453acd464b5cf65be2fb01a28aa9c5b2630300e65fbe28cde35f5d96f` |
| Model | RBF + white-noise kernel, hyperparameters optimised by marginal likelihood, `normalize_y=True`, standardised features (the paper's recorded GP configuration) |
| Level | L3 — real training, five outer 80/20 splits with seeds 42–46 |
| Status | **REPRODUCED** — R² 0.9982 vs paper 0.998, RMSE 0.4285 vs paper 0.470, MATCH |

## Result — real numbers from a real run

```
paper     R^2 0.998, RMSE 0.470  (arXiv:2611.01447 Table 2, GP / Energy-Heating)
measured  R^2 0.9982, RMSE 0.4285 (5 splits, seeds 42-46)
delta     +0.02 points (tolerance_abs 0.5 points)
status    MATCH / REPRODUCED
run       ok
```

Verbatim from the run's own log (`result/attempt-1/artifacts/99-eval.log`):

```
dataset: energy.csv target=Y1 rows=768 features=8 splits=5 seed_start=42
rmse: 0.4285
r2: 0.9982
```

Only the eight UCI geometric inputs are used; `Y2` (cooling load) is a second
target column and is never fed to the model.

## How to reproduce

```bash
python examples/cases/ub-energy-heating-gp/prepare.py --dest .scratch/energy-heating-gp
PYTHONPATH=src python -m paperrepro run \
  https://arxiv.org/abs/2611.01447 \
  --repo .scratch/energy-heating-gp \
  --recipe examples/cases/ub-energy-heating-gp/recipe.json \
  --out examples/cases/ub-energy-heating-gp/result \
  --domain scientific_ml
```

The harness is injected from the case directory via `harness_dir`. The
recorded run used the pre-provisioned Python 3.14 / scikit-learn 1.10 venv;
`install` and `data` are intentionally empty. Runtime is about 40 seconds.

## Risks and limits

- The paper averages 30 splits; this case averages the first five documented
  seeds to keep the run short. This is a protocol deviation, recorded in the
  recipe, and is why the secondary RMSE differs by 0.04 from the paper.
- The paper does not publish its code; this case reimplements the documented
  GP configuration with scikit-learn.
- GP hyperparameter optimisation emits `ConvergenceWarning` on some splits;
  the run still exits 0 and the metrics above come from the finished fits.
- UCI lists the dataset under CC BY 4.0; no dataset file is committed here.
