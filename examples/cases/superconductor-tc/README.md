# Case: superconductor critical temperature (scientific ML, L3 retrain)

A real gradient-boosting regression on the public UCI Superconductivity data,
compared with the paper's reported out-of-sample accuracy.

| | |
|---|---|
| Paper | *A data-driven statistical model for predicting the critical temperature of a superconductor*, Hamidieh, Computational Materials Science 154:346–354 (2018), [arXiv:1803.10260](https://arxiv.org/abs/1803.10260) |
| Claim | Out-of-sample XGBoost: R² ≈ **0.92**, RMSE ≈ 9.5 K (Section 3.2.2 / Fig. 9 caption) |
| Code | [khamidieh/predict_tc](https://github.com/khamidieh/predict_tc), commit `ab093ab19a4f34ec7c7bd0342afe0f7d26f0f8b6` (R + xgboost; we use only its public dataset) |
| Data | UCI "Superconductivty Data", `train.csv` 23,859,780 B, 21,263 rows × 81 features + `critical_temp`, SHA-256 `4dfb6e3a1f6ffd969e5a5e42f093c4800d1e2a6c8b1e309f8fcd9f23d86952f3` |
| Level | L3 — real training on the paper's public features and 80/20 split |
| Status | **REPRODUCED** — R² 0.9224 vs paper 0.92, delta +0.24 points, MATCH |

## Result — real numbers from a real run

```
paper     R^2 0.92  (arXiv:1803.10260 Section 3.2.2 / Fig. 9 caption)
measured  R^2 0.9224, RMSE 9.4508 K
delta     +0.24 points (tolerance_abs 0.04)
status    MATCH
run       ok
```

Verbatim from the run's own log (`result/attempt-1/artifacts/99-eval.log`):

```
dataset: train.csv rows=21263 features=81 seed=42
rmse: 9.4508
r2: 0.9224
```

Both numbers land essentially on the paper's prose ("about 9.5 K", "0.92").

## How to reproduce

From a fresh clone, prepare the data and an isolated interpreter with
scikit-learn / pandas (the recorded run used Python 3.14 + scikit-learn 1.10):

```bash
python examples/cases/superconductor-tc/prepare.py --dest .scratch/supercon
PYTHONPATH=src python -m paperrepro run \
  https://arxiv.org/abs/1803.10260 \
  --repo .scratch/supercon \
  --recipe examples/cases/superconductor-tc/recipe.json \
  --out examples/cases/superconductor-tc/result \
  --domain scientific_ml
```

The harness `eval_tc.py` is shipped in the case directory and injected via
`harness_dir`. Training is ~1 second of CPU once the data is loaded.

## Risks and limits

- The paper reports R²/RMSE in prose and a figure caption, not in a numbered
  table. The recipe target records that exact provenance.
- The paper's code is R + xgboost; this case uses scikit-learn's
  `HistGradientBoostingRegressor` on the same 81 precomputed features and the
  same 80/20 split (seed 42). It is an equivalent statistical model, not a
  bit-for-bit reimplementation. This is why the tolerance is 0.04 rather than
  0.005.
- A single split is compared; the paper does not publish repeated-run variance
  for this model.
- The UCI dataset uses CC BY 4.0 upstream; no dataset file is committed here.

## Licence

The upstream `predict_tc` repository is GPL-3.0; the UCI data is referenced,
not redistributed.
