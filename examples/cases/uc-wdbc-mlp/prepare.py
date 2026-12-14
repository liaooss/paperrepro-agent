"""Write the WDBC CSV used by this case and verify its SHA-256.

sklearn's bundled copy of the UCI Breast Cancer Wisconsin (Diagnostic) dataset
(569 rows, 30 features, 2 classes) is written to --dest as wdbc.csv with a
fixed feature order and checksum. Standard library + scikit-learn only; no
network needed.

    python prepare.py --dest /path/to/checkout
"""

from __future__ import annotations

import argparse
import csv
import hashlib
import sys
from pathlib import Path

SHA256 = "baae5d21b0e068316179549ce4345db0b186c6668b17d07aee029971a3be25ce"


def sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as fh:
        for chunk in iter(lambda: fh.read(1 << 20), b""):
            digest.update(chunk)
    return digest.hexdigest()


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--dest", required=True, help="destination checkout directory")
    args = parser.parse_args()
    root = Path(args.dest).expanduser().resolve()
    target = root / "wdbc.csv"
    if target.is_file() and sha256(target) == SHA256:
        print(f"ok       {target} (already present)")
        return 0

    from sklearn.datasets import load_breast_cancer

    data = load_breast_cancer()
    target.parent.mkdir(parents=True, exist_ok=True)
    with target.open("w", encoding="utf-8", newline="") as fh:
        writer = csv.writer(fh)
        writer.writerow(list(data.feature_names) + ["target"])
        for row, label in zip(data.data, data.target.tolist()):
            writer.writerow([format(float(v), ".10g") for v in row] + [int(label)])
    actual = sha256(target)
    if actual != SHA256:
        raise SystemExit(f"checksum mismatch: got {actual}, expected {SHA256}")
    print(f"ok       {target} ({target.stat().st_size:,} bytes, sha256={actual})")
    return 0


if __name__ == "__main__":
    sys.exit(main())
