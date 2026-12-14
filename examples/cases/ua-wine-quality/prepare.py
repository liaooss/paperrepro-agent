"""Fetch and verify the UCI Wine Quality (red) data used by this case.

The 84,199-byte winequality-red.csv is not committed (the repository stores
evidence, not third-party datasets). This script downloads the official UCI zip
and verifies the extracted CSV by SHA-256. Standard library only.

    python prepare.py --dest /path/to/checkout
"""

from __future__ import annotations

import argparse
import hashlib
import io
import urllib.request
import zipfile
from pathlib import Path

URL = "https://archive.ics.uci.edu/static/public/186/wine+quality.zip"
NAME = "winequality-red.csv"
SHA256 = "4a402cf041b025d4566d954c3b9ba8635a3a8a01e039005d97d6a710278cf05e"


def sha256(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--dest", required=True, help="destination checkout directory")
    args = parser.parse_args()
    root = Path(args.dest).expanduser().resolve()
    target = root / NAME
    if target.is_file() and sha256(target.read_bytes()) == SHA256:
        print(f"ok       {target} (already present)")
        return 0
    print(f"fetching {URL}", flush=True)
    req = urllib.request.Request(URL, headers={"User-Agent": "paperrepro-case-prepare"})
    with urllib.request.urlopen(req, timeout=600) as resp:
        payload = resp.read()
    with zipfile.ZipFile(io.BytesIO(payload)) as zf:
        data = zf.read(NAME)
    if sha256(data) != SHA256:
        raise SystemExit(f"checksum mismatch: {sha256(data)}")
    target.write_bytes(data)
    print(f"ok       {target} ({len(data):,} bytes, verified)")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
