"""Fetch the key release files for the pinned st-mem commit.

Only the files that establish the benchmark claim and its availability status
are needed; the gold annotations and evaluation code are deliberately absent
(that is the point of this case). Standard library only.

    python prepare.py --dest /path/to/checkout
"""

from __future__ import annotations

import argparse
import hashlib
import sys
import urllib.request
from pathlib import Path

COMMIT = "b790beee7d58711399a84609405063ee24cb125c"
BASE = f"https://raw.githubusercontent.com/Sealical/st-mem/{COMMIT}"
FILES = {
    "README.md": "d7e54eb5c979f770fc8f051e05721750e332316f36d67c947d2fe4464f2b9742",
    "CITATION.cff": "07b434c72f826d6d76a8f3234519e092eb6df41e6a1cc1e4c6ada435da026c38",
    "benchmark/README.md": "1b41ab017457615519e5764ce0938009e417097bc9009cfc3a2483e9483bb7f5",
}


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
    for rel, digest in FILES.items():
        dest = root / rel
        if dest.is_file() and sha256(dest) == digest:
            print(f"ok       {rel} (already present)")
            continue
        dest.parent.mkdir(parents=True, exist_ok=True)
        req = urllib.request.Request(f"{BASE}/{rel}", headers={"User-Agent": "paperrepro-case-prepare"})
        with urllib.request.urlopen(req, timeout=90) as resp:
            payload = resp.read()
        dest.write_bytes(payload)
        if sha256(dest) != digest:
            raise SystemExit(f"checksum mismatch for {rel}: {sha256(dest)}")
        print(f"ok       {rel} (verified)")
    return 0


if __name__ == "__main__":
    sys.exit(main())
