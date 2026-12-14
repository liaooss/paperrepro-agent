"""Reproduce a DNN-style baseline on Pima Indians Diabetes from arXiv:1707.08386.

Ashiquzzaman et al. (Reduction of Overfitting in Diabetes Prediction Using
Deep Learning Neural Network, arXiv:1707.08386) compare prior methods in Table 3.
Row 'Kayaer et al. Test Set' reports 80.21% accuracy for a DNN on the 768-row
Pima Indians Diabetes dataset. This driver uses the same public dataset and a
small sklearn MLP with a fixed 90/10 stratified split, and prints accuracy.
"""

from __future__ import annotations

import argparse
import sys
from pathlib import Path


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--data", default="pima.csv", help="Pima CSV with Outcome target")
    parser.add_argument("--seed", type=int, default=42)
    args = parser.parse_args()

    path = Path(args.data)
    if not path.is_file():
        print(f"missing data: {path}", file=sys.stderr)
        return 2

    import pandas as pd
    from sklearn.metrics import accuracy_score
    from sklearn.model_selection import train_test_split
    from sklearn.neural_network import MLPClassifier
    from sklearn.preprocessing import StandardScaler

    frame = pd.read_csv(path)
    if "Outcome" not in frame.columns:
        print("missing target column: Outcome", file=sys.stderr)
        return 2
    X = frame.drop(columns=["Outcome"]).to_numpy()
    y = frame["Outcome"].to_numpy()
    train_x, test_x, train_y, test_y = train_test_split(
        X, y, test_size=0.1, random_state=args.seed, stratify=y
    )
    scaler = StandardScaler().fit(train_x)
    train_x = scaler.transform(train_x)
    test_x = scaler.transform(test_x)
    model = MLPClassifier(
        hidden_layer_sizes=(64, 32), max_iter=5000, random_state=args.seed
    )
    model.fit(train_x, train_y)
    predictions = model.predict(test_x)
    accuracy = float(accuracy_score(test_y, predictions))
    print(
        f"dataset: {path.name} rows={len(frame)} features={X.shape[1]} "
        f"train={len(train_y)} test={len(test_y)} seed={args.seed}"
    )
    print(f"accuracy: {accuracy:.4f}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
