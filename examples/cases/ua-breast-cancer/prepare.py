"""Confirm the built-in data and interpreter used by this case.

Breast Cancer Wisconsin (Diagnostic) is bundled with scikit-learn
(``sklearn.datasets.load_breast_cancer``: 569 rows, 30 features). No download
and no checksum are needed. This script checks that the pre-provisioned
interpreter can load it and prints the verified shape.

    /path/to/.paperrepro-venv/Scripts/python.exe prepare.py
"""

from __future__ import annotations

import sys


def main() -> int:
    from sklearn.datasets import load_breast_cancer

    data = load_breast_cancer()
    print(
        f"ok       sklearn built-in load_breast_cancer rows={len(data.data)} "
        f"features={data.data.shape[1]} python={sys.version.split()[0]}"
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
