"""Reproduce the Winequality-red 10-fold CV MAE baseline of arXiv:1810.08914.

Cano, Luengo and Garcia (Label Noise Filtering Techniques to Improve Monotonic
Classification, arXiv:1810.08914, Table 7) report a 10-fold cross-validated MAE
of 0.46216 for the MID monotonic decision-tree classifier on the UCI red wine
quality data (1,599 rows, 11 physicochemical features, quality scores 3-8).

The paper's MID implementation enforces monotonicity constraints. This driver
uses a standard scikit-learn regression tree with the same 10-fold CV protocol
and a fixed shuffle seed. It prints the measured MAE as a machine-readable line.
"""

from __future__ import annotations

import argparse
import sys
from pathlib import Path


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--data", default="winequality-red.csv", help="UCI red wine CSV (semicolon-delimited)")
    parser.add_argument("--seed", type=int, default=42)
    args = parser.parse_args()

    path = Path(args.data)
    if not path.is_file():
        print(f"missing data: {path}", file=sys.stderr)
        return 2

    import numpy as np
    import pandas as pd
    from sklearn.metrics import mean_absolute_error
    from sklearn.model_selection import KFold
    from sklearn.tree import DecisionTreeRegressor

    frame = pd.read_csv(path, sep=";")
    if "quality" not in frame.columns:
        print("missing target column: quality", file=sys.stderr)
        return 2
    X = frame.drop(columns=["quality"]).to_numpy()
    y = frame["quality"].to_numpy()
    folds = KFold(n_splits=10, shuffle=True, random_state=args.seed)
    predictions = np.empty(len(y), dtype=float)
    for train_idx, test_idx in folds.split(X):
        model = DecisionTreeRegressor(min_samples_leaf=2, random_state=args.seed)
        model.fit(X[train_idx], y[train_idx])
        predictions[test_idx] = model.predict(X[test_idx])
    mae = float(mean_absolute_error(y, predictions))
    print(f"dataset: {path.name} rows={len(frame)} folds=10 seed={args.seed}")
    print(f"mae: {mae:.5f}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
