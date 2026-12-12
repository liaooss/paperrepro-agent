"""Download and verify the four Fashion-MNIST IDX files needed to re-run.

The dataset is not committed here (26 MB is too large for an evidence repo).
This script fetches the exact gzip files used by the recorded run from the
release repository and verifies their SHA-256 before training. Idempotent;
resumes partial downloads via HTTP Range.

    python prepare.py --dest /path/to/fashion-mnist-checkout
"""

from __future__ import annotations

import argparse
import gzip
import hashlib
import sys
import urllib.request
from pathlib import Path

COMMIT = "b2617bb"
BASE = f"https://raw.githubusercontent.com/zalandoresearch/fashion-mnist/{COMMIT}/data/fashion"
FILES = {
    "train-images-idx3-ubyte.gz": (
        "3aede38d61863908ad78613f6a32ed271626dd12800ba2636569512369268a84", 26_421_880
    ),
    "train-labels-idx1-ubyte.gz": (
        "a04f17134ac03560a47e3764e11b92fc97de4d1bfaf8ba1a3aa29af54cc90845", 29_515
    ),
    "t10k-images-idx3-ubyte.gz": (
        "346e55b948d973a97e58d2351dde16a484bd415d4595297633bb08f03db6a073", 4_422_102
    ),
    "t10k-labels-idx1-ubyte.gz": (
        "67da17c76eaffca5446c3361aaab5c3cd6d1c2608764d35dfb1850b086bf8dd5", 5_148
    ),
}


def sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as fh:
        for chunk in iter(lambda: fh.read(1 << 20), b""):
            digest.update(chunk)
    return digest.hexdigest()


def fetch(url: str, dest: Path, expected_sha: str, expected_size: int) -> None:
    if dest.is_file() and dest.stat().st_size == expected_size and sha256(dest) == expected_sha:
        print(f"ok       {dest.name} (already present)")
        return
    dest.parent.mkdir(parents=True, exist_ok=True)
    partial = dest.with_suffix(".gz.part")
    offset = partial.stat().st_size if partial.is_file() else 0
    headers = {"User-Agent": "paperrepro-case-prepare"}
    if offset:
        headers["Range"] = f"bytes={offset}-"
    print(f"fetching {dest.name} ({expected_size:,} bytes, resume at {offset:,})", flush=True)
    req = urllib.request.Request(url, headers=headers)
    with urllib.request.urlopen(req, timeout=600) as resp, partial.open("ab") as out:
        while True:
            chunk = resp.read(1 << 16)
            if not chunk:
                break
            out.write(chunk)
    if sha256(partial) != expected_sha or partial.stat().st_size != expected_size:
        raise SystemExit(
            f"checksum/size mismatch for {dest.name}: "
            f"got {partial.stat().st_size} bytes sha256={sha256(partial)}"
        )
    partial.replace(dest)
    # Confirm the payload is a valid gzip stream, not just the right byte count.
    with gzip.open(dest, "rb") as gz:
        gz.read(1)
    print(f"ok       {dest.name} (verified)")


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--dest", required=True, help="root of the fashion-mnist checkout")
    args = parser.parse_args()
    target = Path(args.dest).expanduser().resolve() / "data" / "fashion"
    for name, (digest, size) in FILES.items():
        fetch(f"{BASE}/{name}", target / name, digest, size)
    return 0


if __name__ == "__main__":
    sys.exit(main())
