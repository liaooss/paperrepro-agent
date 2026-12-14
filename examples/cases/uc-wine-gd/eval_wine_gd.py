"""Reproduce the from-scratch gradient-descent accuracy in arXiv:2510.14449.

Arafat, Tasmin & Poudel, "Feature Selection and Regularization in Multi-Class
Classification: An Empirical Study of One-vs-Rest Logistic Regression with
Gradient Descent Optimization and L1 Sparsity Constraints" (arXiv:2510.14449)
report in their Results section (and the comparison table immediately before
Section 6) that a hand-written one-vs-rest logistic regression trained by
plain batch gradient descent (learning rate 0.0001, 10,000 iterations) reaches
92.59% *mean* test accuracy on the UCI Wine data: 97.22% (class 0), 94.44%
(class 1), 86.11% (class 2). Their protocol is a stratified 80/20 split with
global seed 15 and standardization fit on the training fold; scikit-learn
1.3.0 supplies the data/metrics but the optimiser is from scratch.

This driver re-implements exactly that protocol. It uses only numpy plus the
UCI Wine CSV shipped by prepare.py (identical to sklearn.datasets.load_wine).
It prints both the three per-class accuracies and their mean; the declared
claim is the mean, printed as `accuracy:` for machine parsing.
"""

from __future__ import annotations

import argparse
import csv
import sys
from pathlib import Path


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--data", default="wine.csv", help="UCI Wine CSV (13 features + target)")
    parser.add_argument("--seed", type=int, default=15)
    parser.add_argument("--lr", type=float, default=0.0001)
    parser.add_argument("--iters", type=int, default=10000)
    args = parser.parse_args()

    path = Path(args.data)
    if not path.is_file():
        print(f"missing data: {path}", file=sys.stderr)
        return 2

    import numpy as np
    from sklearn.model_selection import train_test_split
    from sklearn.preprocessing import StandardScaler

    with path.open(encoding="utf-8", newline="") as fh:
        rows = list(csv.reader(fh))
    header = rows[0]
    if "target" not in header:
        print("missing target column", file=sys.stderr)
        return 2
    data = np.array([[float(x) for x in r] for r in rows[1:]])
    X, y = data[:, :-1], data[:, -1].astype(int)
    if X.shape != (178, 13):
        print(f"unexpected shape: {X.shape}", file=sys.stderr)
        return 2

    train_x, test_x, train_y, test_y = train_test_split(
        X, y, test_size=0.2, random_state=args.seed, stratify=y
    )
    scaler = StandardScaler().fit(train_x)
    train_x = scaler.transform(train_x)
    test_x = scaler.transform(test_x)

    per_class = []
    for cls in sorted(set(y.tolist())):
        ty = (train_y == cls).astype(int)
        ey = (test_y == cls).astype(int)
        w = np.zeros(train_x.shape[1], dtype=float)
        b = 0.0
        for _ in range(args.iters):
            logit = train_x @ w + b
            pred = 1.0 / (1.0 + np.exp(-np.clip(logit, -500, 500)))
            err = pred - ty
            w -= args.lr * (train_x.T @ err) / len(ty)
            b -= args.lr * float(np.mean(err))
        test_pred = (test_x @ w + b >= 0).astype(int)
        per_class.append(float(np.mean(test_pred == ey)))

    mean_acc = float(np.mean(per_class))
    print(f"dataset: {path.name} rows={len(y)} features={X.shape[1]} seed={args.seed}")
    print(f"class0: {per_class[0]:.4f}")
    print(f"class1: {per_class[1]:.4f}")
    print(f"class2: {per_class[2]:.4f}")
    print(f"accuracy: {mean_acc:.4f}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
