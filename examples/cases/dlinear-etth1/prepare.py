"""Download and verify ETTh1.csv needed to re-run this case.

The dataset is not committed here (the repository stores evidence, not
third-party data). This script fetches the exact file used by the recorded run
from the ETDataset repository and verifies its SHA-256. It is idempotent and
resumes partial downloads via HTTP Range.

    python prepare.py --dest /path/to/LTSF-Linear-checkout
"""

from __future__ import annotations

import argparse
import hashlib
import sys
import urllib.request
from pathlib import Path

URL = "https://raw.githubusercontent.com/zhouhaoyi/ETDataset/main/ETT-small/ETTh1.csv"
SHA256 = "f18de3ad269cef59bb07b5438d79bb3042d3be49bdeecf01c1cd6d29695ee066"
SIZE = 2_589_657


def sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as fh:
        for chunk in iter(lambda: fh.read(1 << 20), b""):
            digest.update(chunk)
    return digest.hexdigest()


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--dest", required=True, help="root of the LTSF-Linear checkout")
    args = parser.parse_args()
    target = Path(args.dest).expanduser().resolve() / "dataset" / "ETTh1.csv"
    if target.is_file() and target.stat().st_size == SIZE and sha256(target) == SHA256:
        print(f"ok       {target} (already present)")
        return 0
    target.parent.mkdir(parents=True, exist_ok=True)
    partial = target.with_suffix(".csv.part")
    offset = partial.stat().st_size if partial.is_file() else 0
    headers = {"User-Agent": "paperrepro-case-prepare"}
    if offset:
        headers["Range"] = f"bytes={offset}-"
    print(f"fetching ETTh1.csv ({SIZE:,} bytes, resume at {offset:,})", flush=True)
    req = urllib.request.Request(URL, headers=headers)
    with urllib.request.urlopen(req, timeout=300) as resp, partial.open("ab") as out:
        while True:
            chunk = resp.read(1 << 16)
            if not chunk:
                break
            out.write(chunk)
    if sha256(partial) != SHA256 or partial.stat().st_size != SIZE:
        raise SystemExit(
            f"checksum/size mismatch: got {partial.stat().st_size} bytes sha256={sha256(partial)}"
        )
    partial.replace(target)
    print(f"ok       {target} (verified)")
    return 0


if __name__ == "__main__":
    sys.exit(main())
