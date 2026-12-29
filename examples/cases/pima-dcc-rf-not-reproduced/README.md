# Case: `pima-dcc-rf-not-reproduced`

A **real `NOT_REPRODUCED` case** comparing the clean, leakage-free evaluation of
the Pima Indians Diabetes baseline reported in **arXiv:2505.22997v3**
(*Deep Copula Classifier: Theory, Consistency, and Empirical Evaluation*, Aich &
Aich, 27 Oct 2025).

## Paper claim

From `arXiv:2505.22997v3`, Section 6.3, Table 3 (no hyperparameter tuning,
scikit-learn defaults, 70/30 stratified train/test split with a 15% stratified
calibration split from train, Platt calibration):

- **Random Forest (calibrated)**: Accuracy **`0.892`**, ROC-AUC **`0.933`**,
  PR-AUC **`0.880`**
- Other Table 3 baselines: Logistic Regression `0.779`, SVM (RBF) `0.848`,
  Gaussian Naïve Bayes `0.792`.

## Why this case is `NOT_REPRODUCED`

The paper states *"learn per-class medians and per-class winsor bounds at
q = 0.005 on the fit subset only, and apply those statistics to the calibration
and test splits."* Because true class labels are unavailable on the test set at
inference time, a **clean, leakage-free** evaluation applies fit-subset overall
medians and winsor bounds to calibration and test rows.

Across **30 random seeds** (`0..29`) on the SHA-256 verified public 768-row
Pima CSV:

| Condition | RF Accuracy | RF ROC-AUC | RF PR-AUC | LR | SVM (RBF) | GNB |
|---|---:|---:|---:|---:|---:|---:|
| Paper Table 3 | **0.892** | **0.933** | **0.880** | 0.779 | 0.848 | 0.792 |
| Clean (leakage-free, 30 seeds) | **0.7323 ± 0.0258** (max 0.7879) | 0.8265 | 0.7000 | 0.7658 | 0.7584 | 0.7418 |
| Diagnostic: per-class on test* | **0.8727 ± 0.0241** (max 0.9351) | 0.9407 | 0.9040 | 0.7752 | 0.8338 | 0.7729 |

\* *Diagnostic hypothesis only*: applying per-class imputation/winsorization
using true `y_test` leaks label information through missing physiological zeros
(e.g., `Insulin` and `SkinThickness`), lifting every baseline into the range
reported in Table 3. Because the authors' code is not linked in the arXiv HTML,
this is reported as a **diagnostic hypothesis**, not a claim about their
unreleased implementation.

## Reproduce

```bash
python examples/cases/pima-dcc-rf-not-reproduced/prepare.py --dest .scratch/pima-dcc
PYTHONPATH=src python -m paperrepro run \
  https://arxiv.org/abs/2505.22997 \
  --repo .scratch/pima-dcc \
  --recipe examples/cases/pima-dcc-rf-not-reproduced/recipe.json \
  --out examples/cases/pima-dcc-rf-not-reproduced/result \
  --domain scientific_ml \
  --reuse-host-env
```
