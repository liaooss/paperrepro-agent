"""Reproduce the WDBC real-data accuracy in arXiv:2305.00987.

Niel, "A novel algorithm can generate data to train machine learning models in
conditions of extreme scarcity of real world data" (arXiv:2305.00987) reports
in Section 3.3.2 / Table 1B that a feed-forward multi-layer perceptron trained
on real-world Breast Cancer Wisconsin (Diagnostic) data (80% train/test, 20%
validation) reaches a mean accuracy of 0.9472 in the abundance condition. The
paper's network is a fully-connected MLP in TensorFlow 2; the exact seed is
not fixed.

This driver trains a scikit-learn MLPClassifier (one 10-unit hidden layer) on
the same public WDBC data with the paper's 80/20 split. It is an equivalent
statistical model, not the identical implementation. The validation accuracy
is printed as `accuracy:`.
"""

from __future__ import annotations

import argparse
import csv
import sys
from pathlib import Path


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--data", default="wdbc.csv", help="WDBC CSV (30 features + target)")
    parser.add_argument("--seed", type=int, default=42)
    args = parser.parse_args()

    path = Path(args.data)
    if not path.is_file():
        print(f"missing data: {path}", file=sys.stderr)
        return 2

    import numpy as np
    from sklearn.model_selection import train_test_split
    from sklearn.preprocessing import StandardScaler
    from sklearn.neural_network import MLPClassifier
    from sklearn.metrics import accuracy_score

    with path.open(encoding="utf-8", newline="") as fh:
        rows = list(csv.reader(fh))
    header = rows[0]
    if "target" not in header:
        print("missing target column", file=sys.stderr)
        return 2
    data = np.array([[float(x) for x in r] for r in rows[1:]])
    X, y = data[:, :-1], data[:, -1].astype(int)
    if X.shape != (569, 30):
        print(f"unexpected shape: {X.shape}", file=sys.stderr)
        return 2

    train_x, test_x, train_y, test_y = train_test_split(
        X, y, test_size=0.2, random_state=args.seed, stratify=y
    )
    scaler = StandardScaler().fit(train_x)
    train_x = scaler.transform(train_x)
    test_x = scaler.transform(test_x)

    model = MLPClassifier(hidden_layer_sizes=(10,), max_iter=2000, random_state=args.seed)
    model.fit(train_x, train_y)
    acc = float(accuracy_score(test_y, model.predict(test_x)))
    print(f"dataset: {path.name} rows={len(y)} features={X.shape[1]} train={len(train_y)} val={len(test_y)} seed={args.seed}")
    print(f"accuracy: {acc:.4f}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
