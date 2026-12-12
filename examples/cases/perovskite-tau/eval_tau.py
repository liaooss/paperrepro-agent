"""Reproduce the perovskite tolerance-factor classification accuracy.

Bartel et al. (Science Advances 2019, arXiv:1801.07700) report in the caption
of Fig. 2B that the tolerance factor tau < 4.18 classifies 92% of the 576 ABX3
solids in their Table S1 correctly (and Goldschmidt's t in Fig. 2A gets 74%).
The release ships TableS1.csv with the predictions already computed; this
driver simply counts agreement between `exp_label` and `tau_pred` / `t_pred`.
It prints one machine-readable line so the comparison is not a human reading a
number off a screen.
"""

from __future__ import annotations

import argparse
import sys
from pathlib import Path


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--data", default="TableS1.csv", help="path to the release's TableS1.csv")
    args = parser.parse_args()

    path = Path(args.data)
    if not path.is_file():
        print(f"missing data: {path}", file=sys.stderr)
        return 2

    import csv

    with path.open(encoding="utf-8", newline="") as fh:
        rows = list(csv.DictReader(fh))
    required = {"exp_label", "tau_pred", "t_pred"}
    missing = required - set(rows[0] if rows else {})
    if missing:
        print(f"missing columns: {sorted(missing)}", file=sys.stderr)
        return 2

    # Labels are stored as float-like strings (e.g. "-1.0", "1.0").
    labels = [int(float(row["exp_label"])) for row in rows]
    tau_acc = sum(int(float(r["tau_pred"])) == y for r, y in zip(rows, labels)) / max(len(rows), 1)
    tol_acc = sum(int(float(r["t_pred"])) == y for r, y in zip(rows, labels)) / max(len(rows), 1)
    print(f"dataset: {path.name} | examples: {len(rows)}")
    print(f"goldschmidt_t: {tol_acc:.4f}")
    print(f"accuracy: {tau_acc:.4f}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
