"""Write the UCI Iris CSV used by this case and verify its SHA-256.

sklearn's bundled copy of the UCI Iris dataset (150 rows, 4 features, 3
classes) is written to --dest as iris.csv with a fixed feature order and
checksum. Standard library + scikit-learn only; no network needed.

    python prepare.py --dest /path/to/checkout
"""

from __future__ import annotations

import argparse
import csv
import hashlib
import sys
from pathlib import Path

SHA256 = "912c40456974d28a19c2cf86ef88d381b9109bef73e6fa63e5a8e2f45707f8dc"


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
    target = root / "iris.csv"
    if target.is_file() and sha256(target) == SHA256:
        print(f"ok       {target} (already present)")
        return 0

    from sklearn.datasets import load_iris

    data = load_iris()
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
