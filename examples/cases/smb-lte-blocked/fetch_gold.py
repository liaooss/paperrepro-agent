"""Try to obtain the SMB gold annotations that Table 3 of arXiv:2609.04802 needs.

The paper's Spatial Memory Benchmark (Table 3: LTE 45.3% STR / 48.7% LOR) is
scored against 600 held-out SMB queries with temporal spans and bounding boxes.
The official release (commit b790beee) states in benchmark/README.md:

    "SMB annotations and evaluation code are not released here ... there is no
     announced dataset-release date."

This driver does the honest thing a reproduction must do: verify that statement
against the release and then attempt to fetch the annotation files from the
pinned commit. If they are truly absent, urllib raises a real HTTP 404, which
paperrepro records as DATA_UNAVAILABLE -> BLOCKED. No error text is fabricated.
"""

from __future__ import annotations

import sys
import urllib.request
from pathlib import Path

COMMIT = "b790beee7d58711399a84609405063ee24cb125c"
BASE = f"https://raw.githubusercontent.com/Sealical/st-mem/{COMMIT}/benchmark"
# The two paths a scorer would need; both are named by the release's own
# benchmark description but are not part of the pinned tree.
CANDIDATES = ("annotations.json", "data/smb_gold.json")


def main() -> int:
    readme = Path("benchmark/README.md")
    if not readme.is_file():
        print(f"missing benchmark description: {readme}", file=sys.stderr)
        return 2
    text = readme.read_text(encoding="utf-8")
    if "not released" not in text.lower():
        print("release unexpectedly claims the annotations are available", file=sys.stderr)
        return 2

    for name in CANDIDATES:
        url = f"{BASE}/{name}"
        print(f"fetching {url}", flush=True)
        # Deliberately uncaught: the real HTTPError (HTTP Error 404: Not Found)
        # is the evidence. paperrepro classifies it as DATA_UNAVAILABLE.
        with urllib.request.urlopen(url, timeout=60) as resp:
            payload = resp.read()
        print(f"received {len(payload)} bytes for {name}")
    return 0


if __name__ == "__main__":
    main()
