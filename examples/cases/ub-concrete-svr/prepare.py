"""Fetch and verify the UCI Concrete Compressive Strength CSV used by this case.

The 41 KB CSV is not committed (the repository stores evidence, not third-party
datasets). UCI serves it at the static public endpoint for dataset 165. This
script downloads it and verifies the extracted bytes by SHA-256. Standard
library only.

    python prepare.py --dest /path/to/checkout
"""

from __future__ import annotations

import argparse
import hashlib
import sys
import urllib.request
from pathlib import Path

URL = "https://archive.ics.uci.edu/static/public/165/data.csv"
SHA256 = "8d4b15b6fc68cd932d745cbd663d5ceae66dd54422e99c1e4865f2936ab7e2af"
DATA = "concrete.csv"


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
    target = root / DATA
    if target.is_file() and sha256(target) == SHA256:
        print(f"ok       {target} (already present)")
        return 0
    print(f"fetching {URL}", flush=True)
    req = urllib.request.Request(URL, headers={"User-Agent": "paperrepro-case-prepare"})
    with urllib.request.urlopen(req, timeout=600) as resp:
        payload = resp.read()
    target.write_bytes(payload)
    if sha256(target) != SHA256:
        raise SystemExit(f"checksum mismatch: {sha256(target)}")
    print(f"ok       {target} ({len(payload):,} bytes, verified)")
    return 0


if __name__ == "__main__":
    sys.exit(main())
