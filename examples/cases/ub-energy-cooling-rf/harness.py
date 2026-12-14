"""Reproduce the random-forest reference on UCI Energy-Cooling, arXiv:2611.01447.

Xiao (2026), Table 2 "Main comparison", Random Forest row / Energy-Cooling
column reports R^2 = 0.969 and RMSE = 1.663, averaged over 30 outer 80/20
splits with split seeds starting at 42. The paper's random forest uses 300
trees and maximum depth 10; the eight UCI geometric features are standardised.
This driver reproduces that protocol with scikit-learn and prints one
machine-readable metric line.
"""

from __future__ import annotations

import argparse
import sys
from pathlib import Path


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--data", default="energy.csv", help="UCI ENB2012 CSV")
    parser.add_argument("--target", default="Y2", help="Y1 heating load, Y2 cooling load")
    parser.add_argument("--splits", type=int, default=30, help="number of outer splits")
    parser.add_argument("--seed", type=int, default=42, help="first split seed")
    args = parser.parse_args()

    path = Path(args.data)
    if not path.is_file():
        print(f"missing data: {path}", file=sys.stderr)
        return 2

    import numpy as np
    import pandas as pd
    from sklearn.ensemble import RandomForestRegressor
    from sklearn.metrics import mean_squared_error, r2_score
    from sklearn.model_selection import train_test_split
    from sklearn.preprocessing import StandardScaler

    frame = pd.read_csv(path)
    if args.target not in ("Y1", "Y2") or args.target not in frame.columns:
        print(f"invalid target column: {args.target}", file=sys.stderr)
        return 2
    # Only the eight UCI input features; the other load column is a target,
    # not a predictor.
    X = frame[["X1", "X2", "X3", "X4", "X5", "X6", "X7", "X8"]].to_numpy(dtype=float)
    y = frame[args.target].to_numpy(dtype=float)
    if len(frame) != 768 or X.shape[1] != 8:
        print(f"unexpected data shape: {frame.shape}", file=sys.stderr)
        return 2

    scores: list[float] = []
    errors: list[float] = []
    for offset in range(args.splits):
        seed = args.seed + offset
        train_x, test_x, train_y, test_y = train_test_split(
            X, y, test_size=0.2, random_state=seed
        )
        scaler = StandardScaler().fit(train_x)
        train_x = scaler.transform(train_x)
        test_x = scaler.transform(test_x)
        model = RandomForestRegressor(
            n_estimators=300, max_depth=10, random_state=seed, n_jobs=-1
        )
        model.fit(train_x, train_y)
        predicted = model.predict(test_x)
        scores.append(float(r2_score(test_y, predicted)))
        errors.append(float(mean_squared_error(test_y, predicted) ** 0.5))

    print(
        f"dataset: {path.name} target={args.target} rows={len(frame)} "
        f"features={X.shape[1]} splits={args.splits} seed_start={args.seed}"
    )
    print(f"rmse: {float(np.mean(errors)):.4f}")
    print(f"r2: {float(np.mean(scores)):.4f}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
