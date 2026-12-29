"""Fetch and verify the public Pima Indians Diabetes CSV used by this case.

Standard library only. Mirrors examples/cases/ua-pima-diabetes/prepare.py so
both cases share the exact SHA-256 verified 768-row public dataset.

    python prepare.py --dest /path/to/checkout
"""

from __future__ import annotations

import argparse
import hashlib
import urllib.request
from pathlib import Path

URL = "https://raw.githubusercontent.com/plotly/datasets/master/diabetes.csv"
NAME = "pima.csv"
SHA256 = "698c203a14aa31941d2251175330c9199f3ccdb31597abbba2a3e35416257a72"


def sha256(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--dest", required=True, help="destination checkout directory")
    args = parser.parse_args()
    root = Path(args.dest).expanduser().resolve()
    root.mkdir(parents=True, exist_ok=True)
    target = root / NAME
    if target.is_file() and sha256(target.read_bytes()) == SHA256:
        print(f"ok       {target} (already present)")
        return 0
    print(f"fetching {URL}", flush=True)
    req = urllib.request.Request(URL, headers={"User-Agent": "paperrepro-case-prepare"})
    with urllib.request.urlopen(req, timeout=600) as resp:
        data = resp.read()
    if sha256(data) != SHA256:
        raise SystemExit(f"checksum mismatch: {sha256(data)}")
    target.write_bytes(data)
    print(f"ok       {target} ({len(data):,} bytes, verified)")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
