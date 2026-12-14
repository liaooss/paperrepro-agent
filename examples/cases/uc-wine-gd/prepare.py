"""Write the UCI Wine CSV used by this case and verify its SHA-256.

The data is sklearn's bundled copy of the UCI Wine dataset (178 rows, 13
features, 3 cultivars). This script writes it to --dest as wine.csv with a
fixed feature order and verifies the checksum so a fresh clone reproduces the
same numbers. Standard library + scikit-learn only; no network needed.

    python prepare.py --dest /path/to/checkout
"""

from __future__ import annotations

import argparse
import csv
import hashlib
import sys
from pathlib import Path

SHA256 = "ca062e55096d069ab9bd3a728ffd3103e4db8f0997abff612012d214872d906c"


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
    target = root / "wine.csv"
    if target.is_file() and sha256(target) == SHA256:
        print(f"ok       {target} (already present)")
        return 0

    from sklearn.datasets import load_wine

    data = load_wine()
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
