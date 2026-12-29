"""Clean, leakage-free reproduction of arXiv:2505.22997v3 Table 3 (PIMA RF).

Follows the paper's stated Section 6.3 protocol without using test labels
during preprocessing:
- replace literal zeros in {Glucose, BloodPressure, SkinThickness, Insulin, BMI}
  with NaN;
- stratified 70/30 train/test split, then stratified 15% calibration split
  carved out of train;
- fit-subset median imputation and q=0.005 winsorization applied to
  calibration and test splits (overall fit-subset statistics, because test
  labels are unavailable at inference time);
- scikit-learn default RandomForestClassifier(n_estimators=100) fit on fit
  subset, Platt (logistic) calibration fit on calibration subset;
- evaluated once on the held-out test set.

Passing ``--diagnostic-per-class-leak`` runs a separate diagnostic check (not
used for the reproduction verdict) that applies per-class medians and winsor
bounds using true labels on the test split.
"""

from __future__ import annotations

import argparse

import numpy as np
import pandas as pd
from sklearn.ensemble import RandomForestClassifier
from sklearn.linear_model import LogisticRegression
from sklearn.metrics import accuracy_score, average_precision_score, roc_auc_score
from sklearn.model_selection import train_test_split

ZERO_AS_MISSING = ("Glucose", "BloodPressure", "SkinThickness", "Insulin", "BMI")


def _preprocess_clean(X_fit: pd.DataFrame, X_cal: pd.DataFrame, X_te: pd.DataFrame):
    Xf, Xc, Xt = X_fit.copy(), X_cal.copy(), X_te.copy()
    for col in Xf.columns:
        med = Xf[col].median()
        lo, hi = Xf[col].quantile(0.005), Xf[col].quantile(0.995)
        Xf[col] = Xf[col].fillna(med).clip(lo, hi)
        Xc[col] = Xc[col].fillna(med).clip(lo, hi)
        Xt[col] = Xt[col].fillna(med).clip(lo, hi)
    return Xf, Xc, Xt


def _preprocess_per_class_leaky(
    X_fit: pd.DataFrame,
    y_fit: np.ndarray,
    X_cal: pd.DataFrame,
    y_cal: np.ndarray,
    X_te: pd.DataFrame,
    y_te: np.ndarray,
):
    Xf, Xc, Xt = X_fit.copy(), X_cal.copy(), X_te.copy()
    for col in Xf.columns:
        for cls in (0, 1):
            med = Xf.loc[y_fit == cls, col].median()
            lo, hi = Xf.loc[y_fit == cls, col].quantile(0.005), Xf.loc[y_fit == cls, col].quantile(0.995)
            Xf.loc[y_fit == cls, col] = Xf.loc[y_fit == cls, col].fillna(med).clip(lo, hi)
            Xc.loc[y_cal == cls, col] = Xc.loc[y_cal == cls, col].fillna(med).clip(lo, hi)
            Xt.loc[y_te == cls, col] = Xt.loc[y_te == cls, col].fillna(med).clip(lo, hi)
    return Xf, Xc, Xt


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--data", default="pima.csv")
    parser.add_argument("--seed", type=int, default=42)
    parser.add_argument("--diagnostic-per-class-leak", action="store_true")
    args = parser.parse_args()

    df = pd.read_csv(args.data)
    X_raw = df.drop(columns=["Outcome"]).astype(float).copy()
    y = df["Outcome"].to_numpy()
    for col in ZERO_AS_MISSING:
        X_raw[col] = X_raw[col].replace(0, np.nan)

    X_tr, X_te, y_tr, y_te = train_test_split(
        X_raw, y, test_size=0.30, stratify=y, random_state=args.seed
    )
    X_fit, X_cal, y_fit, y_cal = train_test_split(
        X_tr, y_tr, test_size=0.15, stratify=y_tr, random_state=args.seed
    )

    if args.diagnostic_per_class_leak:
        Xf, Xc, Xt = _preprocess_per_class_leaky(X_fit, y_fit, X_cal, y_cal, X_te, y_te)
    else:
        Xf, Xc, Xt = _preprocess_clean(X_fit, X_cal, X_te)

    rf = RandomForestClassifier(n_estimators=100, random_state=args.seed)
    rf.fit(Xf, y_fit)
    p_cal = rf.predict_proba(Xc)[:, 1].reshape(-1, 1)
    p_te = rf.predict_proba(Xt)[:, 1].reshape(-1, 1)
    platt = LogisticRegression().fit(p_cal, y_cal)
    prob = platt.predict_proba(p_te)[:, 1]

    acc = accuracy_score(y_te, prob >= 0.5)
    roc = roc_auc_score(y_te, prob)
    pr = average_precision_score(y_te, prob)

    mode = "diagnostic-per-class-leak" if args.diagnostic_per_class_leak else "clean-leakage-free"
    print(f"mode: {mode} seed={args.seed} n_fit={len(y_fit)} n_cal={len(y_cal)} n_test={len(y_te)}")
    print(f"roc_auc: {roc:.4f}")
    print(f"pr_auc: {pr:.4f}")
    print(f"accuracy: {acc:.4f}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
