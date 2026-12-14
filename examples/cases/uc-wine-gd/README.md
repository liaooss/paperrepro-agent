# Case: UCI Wine, from-scratch gradient descent (L3 retrain)

A real re-implementation of the paper's hand-written one-vs-rest logistic
regression that reproduces its headline mean test accuracy **exactly** on the
public UCI Wine data.

| | |
|---|---|
| Paper | *Feature Selection and Regularization in Multi-Class Classification: An Empirical Study of One-vs-Rest Logistic Regression with Gradient Descent Optimization and L1 Sparsity Constraints*, Arafat, Tasmin & Poudel, [arXiv:2510.14449](https://arxiv.org/abs/2510.14449) |
| Claim | From-scratch batch gradient descent (lr 0.0001, 10,000 iters) reaches **92.59%** mean test accuracy (97.22% / 94.44% / 86.11% per class), Results section / model-comparison table in Section 5 |
| Data | UCI Wine, 178 rows × 13 features, 3 cultivars; sklearn-bundled copy written to `wine.csv`, SHA-256 `ca062e55096d069ab9bd3a728ffd3103e4db8f0997abff612012d214872d906c` |
| Level | L3 — full retrain of the paper's from-scratch optimiser on its exact split |
| Status | **REPRODUCED** — mean 0.9259 vs paper 0.9259, delta 0.00 points, MATCH |

## Result — real numbers from a real run

```
paper     0.9259  (arXiv:2510.14449 Results: 92.59% mean; 97.22 / 94.44 / 86.11 per class)
measured  0.9259  (0.9722 / 0.9444 / 0.8611 per class)
delta     0.00 points (tolerance_abs 0.6)
status    MATCH
run       ok
```

Verbatim from the run's own log (`result/attempt-1/artifacts/99-eval.log`):

```
dataset: wine.csv rows=178 features=13 seed=15
class0: 0.9722
class1: 0.9444
class2: 0.8611
accuracy: 0.9259
```

The three per-class values match the paper's printed 97.22 / 94.44 / 86.11%
exactly, and their mean is the declared 0.9259 claim.

## How to reproduce

```bash
python examples/cases/uc-wine-gd/prepare.py --dest .scratch/bulk-c/uc-wine-gd
PYTHONPATH=src python -m paperrepro run \
  https://arxiv.org/abs/2510.14449 \
  --repo .scratch/bulk-c/uc-wine-gd \
  --recipe examples/cases/uc-wine-gd/recipe.json \
  --out examples/cases/uc-wine-gd/result \
  --domain scientific_ml
```

The harness `eval_wine_gd.py` is injected from the case directory via
`harness_dir`. Training is ~2 seconds of CPU.

## Risks and limits

- The paper reports the numbers in its Results prose and a comparison table,
  not in a conventional numbered table with row/column coordinates; the
  recipe target records that exact provenance.
- The paper used scikit-learn 1.3.0 for data/metrics; this run uses 1.10. The
  optimiser is re-implemented from scratch in numpy in both, so the version
  difference does not move the result (delta 0.00).
- The declared metric is the **mean of three per-class binary accuracies**,
  which is what the paper calls "92.59% mean", not a single multinomial
  accuracy. The recipe metric regex isolates the `accuracy:` line.
- A single fixed split is compared; the paper does not publish a seed sweep
  for this from-scratch model.
- The UCI Wine data is public; no dataset binary is committed, only the
  checksummed CSV written by `prepare.py`.
