"""Download and verify the Cora data needed to re-run this case.

The release ships the two data files, but they are not committed here (the
repository stores evidence, not third-party datasets). This script fetches them
from the fixed commit's raw URLs and verifies their SHA-256 before the recipe
is run. It is idempotent: already-correct files are left untouched.

    python prepare.py --dest /path/to/pygcn-checkout

No third-party packages are required. Re-running with a partial file resumes
via HTTP Range when the server supports it.
"""

from __future__ import annotations

import argparse
import hashlib
import sys
import urllib.request
from pathlib import Path

COMMIT = "1600b5b748b3976413d1e307540ccc62605b4d6d"
BASE = f"https://raw.githubusercontent.com/tkipf/pygcn/{COMMIT}/data/cora"
FILES = {
    "cora.content": ("b8ebed0fd45e53995abafd1b70cf6a9fcc8f86abc5826d69b97fe6ca46e9c8ee", 7_823_427),
    "cora.cites": ("ec1a372391b7f0f60a6aff0084e8abd8f19f0faa7e1f2441a41c492042d5945e", 69_928),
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
    partial = dest.with_suffix(dest.suffix + ".part")
    offset = partial.stat().st_size if partial.is_file() else 0
    headers = {"User-Agent": "paperrepro-case-prepare"}
    if offset:
        headers["Range"] = f"bytes={offset}-"
    print(f"fetching {dest.name} ({expected_size:,} bytes, resume at {offset:,})", flush=True)
    req = urllib.request.Request(url, headers=headers)
    with urllib.request.urlopen(req, timeout=300) as resp, partial.open("ab") as out:
        while True:
            chunk = resp.read(1 << 16)
            if not chunk:
                break
            out.write(chunk)
    actual = sha256(partial)
    if actual != expected_sha or partial.stat().st_size != expected_size:
        raise SystemExit(
            f"checksum/size mismatch for {dest.name}: "
            f"got {partial.stat().st_size} bytes sha256={actual}"
        )
    partial.replace(dest)
    print(f"ok       {dest.name} (verified)")


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--dest", required=True, help="root of the pygcn checkout")
    args = parser.parse_args()
    target = Path(args.dest).expanduser().resolve() / "data" / "cora"
    for name, (digest, size) in FILES.items():
        fetch(f"{BASE}/{name}", target / name, digest, size)
    return 0


if __name__ == "__main__":
    sys.exit(main())
