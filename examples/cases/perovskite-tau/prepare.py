"""Fetch the fixed release commit whose TableS1.csv is used by this case.

The data is shipped inside the authors' repository (36 KB file). This script
checks out the exact commit and verifies the data file's SHA-256 so a fresh
clone reproduces the same numbers. Standard library only.

    python prepare.py --dest /path/to/checkout
"""

from __future__ import annotations

import argparse
import hashlib
import subprocess
import sys
from pathlib import Path

REPO = "https://github.com/CJBartel/perovskite-stability.git"
COMMIT = "965b8de5b379dde09a6cb1f223ae0f0b9d3ce54e"
DATA = "TableS1.csv"
SHA256 = "bea471ddb1ed63dcb94cc9cbc58c73f3bc1a12918e96cf24818b3aea2cbe3656"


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
    dest = Path(args.dest).expanduser().resolve()
    if not (dest / ".git").exists():
        print(f"cloning {REPO} -> {dest}", flush=True)
        subprocess.run(["git", "clone", "--depth", "1", REPO, str(dest)], check=True)
    subprocess.run(["git", "-C", str(dest), "checkout", "-q", COMMIT], check=True)
    data = dest / DATA
    if not data.is_file():
        raise SystemExit(f"missing {data}")
    actual = sha256(data)
    if SHA256 and actual != SHA256:
        raise SystemExit(f"checksum mismatch for {DATA}: got {actual}, expected {SHA256}")
    print(f"ok       {DATA} ({data.stat().st_size:,} bytes, sha256={actual})")
    return 0


if __name__ == "__main__":
    sys.exit(main())
