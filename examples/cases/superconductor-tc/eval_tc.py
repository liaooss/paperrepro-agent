"""Reproduce the superconductor critical-temperature baseline from arXiv:1803.10260.

Hamidieh (Computational Materials Science 154:346-354, 2018) reports an
out-of-sample XGBoost model with RMSE about 9.5 K and R^2 about 0.92 on the
UCI Superconductivity data (21,263 rows, 81 precomputed features). The paper's
code is R/xgboost; this driver uses an equivalent gradient-boosting regressor
from scikit-learn on the same public features and the same 80/20 split, and
prints both metrics as machine-readable lines.
"""

from __future__ import annotations

import argparse
import sys
from pathlib import Path


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--data", default="train.csv", help="UCI train.csv")
    parser.add_argument("--seed", type=int, default=42)
    args = parser.parse_args()

    path = Path(args.data)
    if not path.is_file():
        print(f"missing data: {path}", file=sys.stderr)
        return 2

    import pandas as pd
    from sklearn.ensemble import HistGradientBoostingRegressor
    from sklearn.metrics import mean_squared_error, r2_score
    from sklearn.model_selection import train_test_split

    frame = pd.read_csv(path)
    if "critical_temp" not in frame.columns:
        print("missing target column: critical_temp", file=sys.stderr)
        return 2
    X = frame.drop(columns=["critical_temp"])
    y = frame["critical_temp"]
    train_x, test_x, train_y, test_y = train_test_split(
        X, y, test_size=0.2, random_state=args.seed
    )
    model = HistGradientBoostingRegressor(max_iter=200, random_state=args.seed)
    model.fit(train_x, train_y)
    predicted = model.predict(test_x)
    rmse = float(mean_squared_error(test_y, predicted) ** 0.5)
    r2 = float(r2_score(test_y, predicted))
    print(f"dataset: {path.name} rows={len(frame)} features={X.shape[1]} seed={args.seed}")
    print(f"rmse: {rmse:.4f}")
    print(f"r2: {r2:.4f}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
