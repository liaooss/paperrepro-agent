"""Fetch and verify the UCI Superconductivity data used by this case.

The 23.8 MB train.csv is not committed (the repository stores evidence, not
third-party datasets). This script downloads the official UCI zip and verifies
the extracted train.csv by SHA-256. Standard library only.

    python prepare.py --dest /path/to/checkout
"""

from __future__ import annotations

import argparse
import hashlib
import io
import sys
import urllib.request
import zipfile
from pathlib import Path

URL = "https://archive.ics.uci.edu/static/public/464/superconductivty+data.zip"
SHA256 = "4dfb6e3a1f6ffd969e5a5e42f093c4800d1e2a6c8b1e309f8fcd9f23d86952f3"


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
    target = root / "train.csv"
    if target.is_file() and sha256(target) == SHA256:
        print(f"ok       {target} (already present)")
        return 0
    print(f"fetching {URL}", flush=True)
    req = urllib.request.Request(URL, headers={"User-Agent": "paperrepro-case-prepare"})
    with urllib.request.urlopen(req, timeout=600) as resp:
        payload = resp.read()
    with zipfile.ZipFile(io.BytesIO(payload)) as zf:
        data = zf.read("train.csv")
    target.write_bytes(data)
    if sha256(target) != SHA256:
        raise SystemExit(f"checksum mismatch: {sha256(target)}")
    print(f"ok       {target} ({len(data):,} bytes, verified)")
    return 0


if __name__ == "__main__":
    sys.exit(main())
