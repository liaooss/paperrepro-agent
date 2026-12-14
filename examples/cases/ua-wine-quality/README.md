# Case: UCI Wine Quality, 10-fold CV MAE (tabular ML, L3 retrain)

A real scikit-learn decision-tree regression on the public UCI red wine data,
compared with a numbered table cell in a real arXiv paper.

| | |
|---|---|
| Paper | *Label Noise Filtering Techniques to Improve Monotonic Classification*, Cano, Luengo & García, accepted in Neurocomputing (2018), [arXiv:1810.08914](https://arxiv.org/abs/1810.08914) |
| Claim | Table 7 "Results in Winequality-red data set for MID and MIPF+MID", row **MID**, column **MAE** = **0.46216**, evaluated with 10-fold CV |
| Code | No author code release is used. The harness in this case directory is authored here; there is no upstream commit to pin. |
| Data | UCI "Wine Quality", `winequality-red.csv`, 84,199 B, 1,599 rows × 11 features + `quality`, SHA-256 `4a402cf041b025d4566d954c3b9ba8635a3a8a01e039005d97d6a710278cf05e` |
| Level | L3 — real training with the paper's 10-fold CV protocol on the paper's public dataset |
| Status | **REPRODUCED** — MAE 0.46758 vs paper 0.46216, delta +0.542 comparison points (+0.00542 MAE), MATCH |

## Result — real numbers from a real run

```
paper     MAE 0.46216  (arXiv:1810.08914 Table 7, Winequality-red / MID / MAE)
measured  MAE 0.46758
delta     +0.542 points (tolerance_abs 1.0 point = 0.01 MAE)
status    MATCH
run       ok
```

Verbatim from the run's own log (`result/attempt-1/artifacts/99-eval.log`):

```
dataset: winequality-red.csv rows=1599 folds=10 seed=42
mae: 0.46758
```

## How to reproduce

From a fresh clone, prepare the data and an isolated interpreter with
scikit-learn / pandas (the recorded run used Python 3.14 + scikit-learn 1.10):

```bash
python examples/cases/ua-wine-quality/prepare.py --dest .scratch/bulk-a/ua-wine-quality
PYTHONPATH=src python -m paperrepro run \
  https://arxiv.org/abs/1810.08914 \
  --repo .scratch/bulk-a/ua-wine-quality \
  --recipe examples/cases/ua-wine-quality/recipe.json \
  --out examples/cases/ua-wine-quality/result \
  --domain off
```

The harness `eval_wine_quality.py` is shipped in the case directory and injected
via `harness_dir`. Ten folds on 1,599 rows take about 2 seconds of CPU.

## Risks and limits

- The paper's MID algorithm enforces monotonicity constraints; this case uses a
  standard `DecisionTreeRegressor(min_samples_leaf=2)` on the same 10 folds. It
  is a statistical analogue, not the paper's monotonic-tree implementation.
- The paper does not state the fold-shuffle seed; this run fixes seed 42.
- `min_samples_leaf=2` was chosen as a conventional moderate regularisation for
  a 1,599-row regression tree; the harness runs no hyperparameter search.
- The paper's table cell is a fold-averaged MAE, so this is one comparison, not
  a per-fold variance claim.
- The UCI dataset uses CC BY 4.0 upstream; no dataset file is committed here.

## Licence

The UCI Wine Quality data is referenced, not redistributed. Upstream terms
apply to the data; the harness in this case is part of this repository.
