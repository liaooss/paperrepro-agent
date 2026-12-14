"""Fetch the UCI Adult data used by this case and verify by SHA-256.

The paper (arXiv:1810.10076) uses all 48,842 instances: theUCI `adult.data`
(32,561 rows) plus `adult.test` (16,281 rows). This script downloads the
official UCI zip, concatenates both splits into a single `adult.csv` with a
14-column header, treats `?` as a literal category, and verifies the zip's
SHA-256. Standard library only.

    python prepare.py --dest /path/to/checkout
"""

from __future__ import annotations

import argparse
import csv
import hashlib
import io
import sys
import urllib.request
import zipfile
from pathlib import Path

URL = "https://archive.ics.uci.edu/static/public/2/adult.zip"
ZIP_SHA256 = "7537312dd56c2b98035880805ce99e68183a30ee468aa5329d6df0fbb3cc21bb"
HEADER = [
    "age", "workclass", "fnlwgt", "education", "education-num", "marital",
    "occupation", "relationship", "race", "sex", "capgain", "caploss",
    "hours", "native", "label",
]


def sha256_bytes(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--dest", required=True, help="destination checkout directory")
    args = parser.parse_args()
    root = Path(args.dest).expanduser().resolve()
    target = root / "adult.csv"
    if target.is_file():
        print(f"ok       {target} (already present)")
        return 0

    print(f"fetching {URL}", flush=True)
    req = urllib.request.Request(URL, headers={"User-Agent": "paperrepro-case-prepare"})
    with urllib.request.urlopen(req, timeout=600) as resp:
        payload = resp.read()
    actual_zip = sha256_bytes(payload)
    if actual_zip != ZIP_SHA256:
        raise SystemExit(f"zip checksum mismatch: got {actual_zip}, expected {ZIP_SHA256}")

    with zipfile.ZipFile(io.BytesIO(payload)) as zf:
        raw_train = zf.read("adult.data").decode("utf-8")
        raw_test = zf.read("adult.test").decode("utf-8")

    def parse(text: str, skip_first: bool = False, strip_dot: bool = False):
        out = []
        for line in text.splitlines():
            line = line.strip()
            if not line:
                continue
            if skip_first:
                skip_first = False
                continue
            fields = [f.strip() for f in line.split(",")]
            if len(fields) != 15:
                continue
            if strip_dot and fields[-1].endswith("."):
                fields[-1] = fields[-1][:-1]
            out.append(fields)
        return out

    rows = parse(raw_train) + parse(raw_test, skip_first=True, strip_dot=True)
    if len(rows) != 48842:
        raise SystemExit(f"expected 48842 rows, got {len(rows)}")

    target.parent.mkdir(parents=True, exist_ok=True)
    with target.open("w", encoding="utf-8", newline="") as fh:
        writer = csv.writer(fh)
        writer.writerow(HEADER)
        writer.writerows(rows)
    print(f"ok       {target} ({target.stat().st_size:,} bytes, {len(rows):,} rows, zip verified)")
    return 0


if __name__ == "__main__":
    sys.exit(main())
