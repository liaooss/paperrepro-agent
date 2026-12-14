"""Reproduce Table 2 of arXiv:2510.14449 on the UCI Wine dataset.

Arafat, Tasmin and Poudel (Feature Selection and Regularization in Multi-Class
Classification, arXiv:2510.14449) report mean test accuracy 98.15% for their
unregularised scikit-learn One-vs-Rest logistic-regression baseline. Their
protocol is explicit: sklearn load_wine, stratified 80/20 split with seed 15,
train-fitted StandardScaler, three binary LogisticRegression models, arithmetic
mean of the three test accuracies. Their sklearn 1.4 ``penalty=None`` maps to
``alpha=0`` in scikit-learn 1.10.
"""

from __future__ import annotations

import argparse
import sys


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--seed", type=int, default=15)
    args = parser.parse_args()

    import numpy as np
    from sklearn.datasets import load_wine
    from sklearn.linear_model import LogisticRegression
    from sklearn.metrics import accuracy_score
    from sklearn.model_selection import train_test_split
    from sklearn.preprocessing import StandardScaler

    data = load_wine()
    train_x, test_x, train_y, test_y = train_test_split(
        data.data, data.target, test_size=0.2, random_state=args.seed, stratify=data.target
    )
    scaler = StandardScaler().fit(train_x)
    train_x = scaler.transform(train_x)
    test_x = scaler.transform(test_x)
    per_class = []
    for cls in range(3):
        model = LogisticRegression(
            alpha=0, solver="lbfgs", max_iter=10000, random_state=args.seed
        )
        model.fit(train_x, (train_y == cls).astype(int))
        truth = (test_y == cls).astype(int)
        per_class.append(accuracy_score(truth, model.predict(test_x)))
    accuracy = float(np.mean(per_class))
    print(
        f"dataset: load_wine rows={len(data.data)} features={data.data.shape[1]} "
        f"train={len(train_y)} test={len(test_y)} seed={args.seed}"
    )
    print("per_class_accuracy: " + ", ".join(f"{value:.4f}" for value in per_class))
    print(f"accuracy: {accuracy:.4f}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
