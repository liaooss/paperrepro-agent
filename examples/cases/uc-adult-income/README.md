# Case: UCI Adult income, Gradient Boosting (L3 retrain)

A real gradient-boosting classification on the public UCI Adult data compared
with the paper's reported validation accuracy.

| | |
|---|---|
| Paper | *A Statistical Approach to Adult Census Income Level Prediction*, Chakrabarty & Biswas, [arXiv:1810.10076](https://arxiv.org/abs/1810.10076) |
| Claim | Gradient Boosting Classifier (Grid-Search tuned) reaches **88.16% validation accuracy** on 48,842 UCI Adult instances with an 80/20 split (Section VI Results, Table 2, abstract) |
| Data | UCI Adult, `adult.zip` (official, SHA-256 `7537312dd56c2b98035880805ce99e68183a30ee468aa5329d6df0fbb3cc21bb`), `adult.data` + `adult.test` concatenated to 48,842 rows × 14 features |
| Level | L3 — real training on all paper instances and the 80/20 split |
| Status | **REPRODUCED** — 0.8746 vs paper 0.8816, delta −0.70 points, MATCH |

## Result — real numbers from a real run

```
paper     0.8816  (arXiv:1810.10076 Section VI / Table 2: 88.16% validation accuracy)
measured  0.8746  (8,544 / 9,769 validation rows correct)
delta     -0.70 points (tolerance_abs 2.0)
status    MATCH
run       ok
```

Verbatim from the run's own log (`result/attempt-1/artifacts/99-eval.log`):

```
dataset: adult.csv rows=48842 features=14 train=39073 val=9769 seed=42
accuracy: 0.8746
```

## How to reproduce

```bash
python examples/cases/uc-adult-income/prepare.py --dest .scratch/bulk-c/uc-adult-income
PYTHONPATH=src python -m paperrepro run \
  https://arxiv.org/abs/1810.10076 \
  --repo .scratch/bulk-c/uc-adult-income \
  --recipe examples/cases/uc-adult-income/recipe.json \
  --out examples/cases/uc-adult-income/result \
  --domain scientific_ml
```

The harness `eval_adult.py` is injected from the case directory via
`harness_dir`. Training is ~90 seconds of CPU (data download via `prepare.py`
dominates setup; the UCI zip is ~620 KB but the server throttles).

## Risks and limits

- The paper reports 88.16% in prose (Section VI), Table 2 and the abstract;
  it is a validation accuracy on the paper's 20% hold-out.
- The paper uses scikit-learn `GradientBoostingClassifier` with an extensive
  Grid Search; this case uses `HistGradientBoostingClassifier` (same model
  family) with fixed hyperparameters and seed 42. That is an equivalent
  statistical model, not a bit-for-bit reimplementation; the 2.0-point
  tolerance reflects this and the un-replicated Grid Search. The measured
  number is reported unchanged.
- The paper's categorical encoding is described only as label encoding; this
  harness label-encodes each categorical column, treating `?` as a category,
  matching the paper's stated preprocessing.
- A single split is compared; the paper publishes no repeated-run variance.
- No third-party dataset file is committed; `prepare.py` verifies the UCI zip
  by checksum. The UCI Adult data is public.
