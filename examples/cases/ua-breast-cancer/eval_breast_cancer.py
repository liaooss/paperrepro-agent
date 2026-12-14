"""Reproduce the WDBC SVM accuracy reported in arXiv:1807.01334.

Entezari (Breast Cancer Diagnosis via Classification Algorithms, arXiv:1807.01334)
randomly splits the 569 Wisconsin Diagnostic Breast Cancer samples into 455
training and 114 test cases. Table 1 reports 2 test errors for a Gaussian-RBF
SVM; Table 2 reports 98% accuracy for SVM. This driver uses sklearn's built-in
WDBC loader with the same 80/20 split and a fixed seed, standardises features
on the training portion and prints accuracy as a machine-readable line.
"""

from __future__ import annotations

import argparse
import sys


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--seed", type=int, default=42)
    args = parser.parse_args()

    from sklearn.datasets import load_breast_cancer
    from sklearn.metrics import accuracy_score
    from sklearn.model_selection import train_test_split
    from sklearn.preprocessing import StandardScaler
    from sklearn.svm import SVC

    data = load_breast_cancer()
    train_x, test_x, train_y, test_y = train_test_split(
        data.data, data.target, test_size=0.2, random_state=args.seed, stratify=data.target
    )
    scaler = StandardScaler().fit(train_x)
    train_x = scaler.transform(train_x)
    test_x = scaler.transform(test_x)
    model = SVC(kernel="rbf", C=1.0, gamma="scale")
    model.fit(train_x, train_y)
    predictions = model.predict(test_x)
    accuracy = float(accuracy_score(test_y, predictions))
    print(
        f"dataset: load_breast_cancer rows={len(data.data)} features={data.data.shape[1]} "
        f"train={len(train_y)} test={len(test_y)} seed={args.seed}"
    )
    print(f"misses: {int((predictions != test_y).sum())}")
    print(f"accuracy: {accuracy:.4f}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
