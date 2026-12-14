# Case: UCI Wine, One-vs-Rest logistic regression accuracy (tabular ML, L3 retrain)

A real scikit-learn One-vs-Rest logistic regression on the built-in UCI Wine
data, compared with an explicitly documented table cell in a real arXiv paper.

| | |
|---|---|
| Paper | *Feature Selection and Regularization in Multi-Class Classification: An Empirical Study of One-vs-Rest Logistic Regression with Gradient Descent Optimization and L1 Sparsity Constraints*, Arafat, Tasmin & Poudel, arXiv:2510.14449 (2025), [arXiv:2510.14449](https://arxiv.org/abs/2510.14449) |
| Claim | Table 2 "Comprehensive Performance Comparison: Gradient Descent vs Scikit-learn", section **"Sklearn (No Reg)"**, **Mean** row, **Test Acc (%)** = **98.15** (per-class rows 97.22 / 97.22 / 100) |
| Code | No author code release is used. The harness in this case directory is authored here; there is no upstream commit to pin. |
| Data | scikit-learn built-in `load_wine` (UCI Wine): 178 rows × 13 features, 3 cultivars (59/71/48), 142 train / 36 test with stratified seed 15 |
| Level | L3 — real training on the paper's exact split, scaler and model family |
| Status | **REPRODUCED** — accuracy 0.9815 vs paper 0.9815, delta 0.0 points, MATCH |

## Result — real numbers from a real run

```
paper     accuracy 0.9815 (arXiv:2510.14449 Table 2, Sklearn (No Reg) / Mean / Test Acc)
measured  accuracy 0.9815
delta     0.0 points (tolerance_abs 1.0 point)
status    MATCH
run       ok
```

Verbatim from the run's own log (`result/attempt-1/artifacts/99-eval.log`):

```
dataset: load_wine rows=178 features=13 train=142 test=36 seed=15
per_class_accuracy: 0.9722, 0.9722, 1.0000
accuracy: 0.9815
```

The harness prints the per-class binary test accuracies and their arithmetic
mean, matching the paper's aggregation rule. The recipe regex is line-anchored
so that `per_class_accuracy:` is not mistaken for the headline `accuracy:`.

## How to reproduce

From a fresh clone, confirm the built-in data and an isolated interpreter with
scikit-learn (the recorded run used Python 3.14 + scikit-learn 1.10):

```bash
.scratch/bulk-a/ua-uci-wine/.paperrepro-venv/Scripts/python.exe examples/cases/ua-uci-wine/prepare.py
PYTHONPATH=src python -m paperrepro run \
  https://arxiv.org/abs/2510.14449 \
  --repo .scratch/bulk-a/ua-uci-wine \
  --recipe examples/cases/ua-uci-wine/recipe.json \
  --out examples/cases/ua-uci-wine/result \
  --domain off
```

The harness `eval_uci_wine.py` is shipped in the case directory and injected via
`harness_dir`. Training takes about 1.5 seconds of CPU.

## Risks and limits

- The paper's implementation targeted scikit-learn 1.4, where the unregularised
  model was written `penalty=None`. In the pre-provisioned scikit-learn 1.10 the
  equivalent spelling is `alpha=0`; this translation is the only API adaptation.
- The headline metric is the mean of three per-class binary accuracies, not the
  ordinary 3-class accuracy on the 36 test samples. Both happen to be 0.9815
  here; the harness reports the paper's definition.
- The paper reports training time and loss as well; this case compares only the
  declared accuracy claim.
- One split, one seed, one environment; the 36-sample test set limits
  statistical power, as the paper itself notes.
- UCI Wine is referenced via scikit-learn, not redistributed here.

## Licence

The UCI Wine data is referenced, not redistributed. Upstream terms apply to the
data; the harness in this case is part of this repository.
