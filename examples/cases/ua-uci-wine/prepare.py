"""Confirm the built-in data and interpreter used by this case.

UCI Wine is bundled with scikit-learn (``sklearn.datasets.load_wine``: 178 rows,
13 features, 3 cultivars). No download and no checksum are needed. This script
checks that the pre-provisioned interpreter can load it and prints class counts.

    /path/to/.paperrepro-venv/Scripts/python.exe prepare.py
"""

from __future__ import annotations

import sys


def main() -> int:
    import numpy as np
    from sklearn.datasets import load_wine

    data = load_wine()
    print(
        f"ok       sklearn built-in load_wine rows={len(data.data)} "
        f"features={data.data.shape[1]} classes={np.bincount(data.target).tolist()} "
        f"python={sys.version.split()[0]}"
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
