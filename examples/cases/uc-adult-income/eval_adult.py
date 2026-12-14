"""Reproduce the UCI Adult validation accuracy in arXiv:1810.10076.

Chakrabarty & Biswas, "A Statistical Approach to Adult Census Income Level
Prediction" (arXiv:1810.10076) report a Validation Accuracy of 88.16% for a
Gradient Boosting Classifier tuned with Grid Search on the UCI Adult dataset.
Their setup: all 48,842 instances (adult.data 32,561 + adult.test 16,281),
categorical features label-encoded, an 80/20 train/validation split (39,074 /
9,768 in the paper), target `>50K` vs `<=50K`.

This driver trains an equivalent gradient-boosting classifier from
scikit-learn's HistGradientBoostingClassifier on the same 48,842 rows and the
same 80/20 split. The paper implements GradientBoostingClassifier in sklearn
with Grid Search; HistGradientBoosting is the same statistical model family,
used here for a fast, deterministic baseline. The measured validation
accuracy is printed as `accuracy:`.
"""

from __future__ import annotations

import argparse
import csv
import sys
from pathlib import Path


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--data", default="adult.csv", help="combined UCI Adult CSV")
    parser.add_argument("--seed", type=int, default=42)
    args = parser.parse_args()

    path = Path(args.data)
    if not path.is_file():
        print(f"missing data: {path}", file=sys.stderr)
        return 2

    import numpy as np
    from sklearn.model_selection import train_test_split
    from sklearn.preprocessing import LabelEncoder
    from sklearn.ensemble import HistGradientBoostingClassifier
    from sklearn.metrics import accuracy_score

    with path.open(encoding="utf-8", newline="") as fh:
        rows = list(csv.reader(fh))
    header = rows[0]
    if "label" not in header:
        print("missing label column", file=sys.stderr)
        return 2
    label_idx = header.index("label")
    feature_idx = [i for i in range(len(header)) if i != label_idx]
    X = np.array([[r[i].strip() for i in feature_idx] for r in rows[1:]], dtype=object)
    y_text = np.array([r[label_idx].strip() for r in rows[1:]])

    for col in range(X.shape[1]):
        X[:, col] = LabelEncoder().fit_transform(X[:, col].astype(str))
    X = X.astype(float)
    y = (y_text == ">50K").astype(int)

    train_x, test_x, train_y, test_y = train_test_split(
        X, y, test_size=0.2, random_state=args.seed, stratify=y
    )
    model = HistGradientBoostingClassifier(max_iter=200, random_state=args.seed)
    model.fit(train_x, train_y)
    val_acc = float(accuracy_score(test_y, model.predict(test_x)))
    print(f"dataset: {path.name} rows={len(y)} features={X.shape[1]} train={len(train_y)} val={len(test_y)} seed={args.seed}")
    print(f"accuracy: {val_acc:.4f}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
