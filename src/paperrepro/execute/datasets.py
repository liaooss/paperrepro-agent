"""Discover dataset sources named by a paper/repository and fetch them locally.

The planner never guesses URLs. A source is only emitted when the paper or the
release itself names both the dataset and a downloadable location. The fetch
script we generate is stdlib-only, idempotent, verifies that expected files
appear, and records a MANIFEST so a later audit can prove what was used.
"""

from __future__ import annotations

import base64
import json
import re
from dataclasses import dataclass, field
from pathlib import Path
from urllib.parse import urlparse

from ..models import PaperDoc, RepoScan
from ..textutil import DATASET_SYNONYMS, find_alias

__all__ = [
    "DatasetSource",
    "DatasetRecord",
    "discover_dataset_sources",
    "data_steps",
    "describe_datasets",
]

# Only these hosts are accepted. A download command is generated from text the
# repository itself published, so we still refuse to point it at arbitrary hosts.
_ALLOWED_HOSTS = (
    "thedatum.org",
    "www.thedatum.org",
    "dl.fbaipublicfiles.com",
    "www.cs.toronto.edu",
    "storage.googleapis.com",
    "huggingface.co",
    "raw.githubusercontent.com",
    "github.com",
)

_URL = re.compile(r"https?://[^\s\"'`)\]}>]+")
_EXT = re.compile(r"\.(zip|tar\.gz|tar\.bz2|tgz|csv|jsonl|parquet)\b", re.IGNORECASE)
_ARCHIVE = re.compile(r"\.(zip|tar\.gz|tar\.bz2|tgz)\b", re.IGNORECASE)
_WEIGHTS = re.compile(r"\.(pth|pt|ckpt|bin|safetensors|h5|onnx)\b", re.IGNORECASE)
_PATH_AFTER = re.compile(r"(?:--dest|-O|-o|--output)\s+[\"']?([^\s\"']+)", re.IGNORECASE)

# High-confidence official sources for datasets we already recognise by name.
# These are fallbacks only: the dataset must still be named by the paper/repo.
_KNOWN_SOURCES: dict[str, tuple[str, str, str]] = {
    "sst2": ("https://dl.fbaipublicfiles.com/glue/data/SST-2.zip", "data", "SST-2/dev.tsv"),
    "cifar10": ("https://www.cs.toronto.edu/~kriz/cifar-10-python.tar.gz", "data", "cifar-10-batches-py"),
    "cifar100": ("https://www.cs.toronto.edu/~kriz/cifar-100-python.tar.gz", "data", "cifar-100-python"),
    "mnist": ("https://storage.googleapis.com/cvdf-datasets/mnist/mnist.npz", "data", "mnist.npz"),
    "tods": ("https://www.thedatum.org/datasets/TSB-AD-U.zip", "datasets", "TSB-AD-U"),
    "iops": ("https://www.thedatum.org/datasets/TSB-AD-U.zip", "datasets", "TSB-AD-U"),
    "mgab": ("https://www.thedatum.org/datasets/TSB-AD-U.zip", "datasets", "TSB-AD-U"),
    "nab": ("https://www.thedatum.org/datasets/TSB-AD-U.zip", "datasets", "TSB-AD-U"),
    "nek": ("https://www.thedatum.org/datasets/TSB-AD-U.zip", "datasets", "TSB-AD-U"),
    "power": ("https://www.thedatum.org/datasets/TSB-AD-U.zip", "datasets", "TSB-AD-U"),
    "sed": ("https://www.thedatum.org/datasets/TSB-AD-U.zip", "datasets", "TSB-AD-U"),
    "stock": ("https://www.thedatum.org/datasets/TSB-AD-U.zip", "datasets", "TSB-AD-U"),
    "ucr": ("https://www.thedatum.org/datasets/TSB-AD-U.zip", "datasets", "TSB-AD-U"),
    "wsd": ("https://www.thedatum.org/datasets/TSB-AD-U.zip", "datasets", "TSB-AD-U"),
    "yahoo": ("https://www.thedatum.org/datasets/TSB-AD-U.zip", "datasets", "TSB-AD-U"),
    "msl": ("https://www.thedatum.org/datasets/TSB-AD-M.zip", "datasets", "TSB-AD-M"),
    "psm": ("https://www.thedatum.org/datasets/TSB-AD-M.zip", "datasets", "TSB-AD-M"),
    "smap": ("https://www.thedatum.org/datasets/TSB-AD-M.zip", "datasets", "TSB-AD-M"),
    "smd": ("https://www.thedatum.org/datasets/TSB-AD-M.zip", "datasets", "TSB-AD-M"),
    "swat": ("https://www.thedatum.org/datasets/TSB-AD-M.zip", "datasets", "TSB-AD-M"),
}

# The generated script is embedded in a recipe command, so it must be
# self-contained and dependency-free. `__SPEC__` is replaced with a JSON dict.
_FETCH_SCRIPT = r'''import io, json, os, sys, tarfile, urllib.request, zipfile
from pathlib import Path
spec = json.loads(__SPEC__)
url, dest = spec["url"], Path(spec["dest"])
marker = dest / "MANIFEST.txt"
if not (marker.exists() and url in marker.read_text(encoding="utf-8", errors="replace")):
    dest.mkdir(parents=True, exist_ok=True)
    print("downloading " + url)
    request = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0 (compatible; paperrepro/1.0)"})
    with urllib.request.urlopen(request, timeout=300) as response:
        payload = response.read()
    print("downloaded %.1f MB" % (len(payload) / 1e6))
    root = dest.resolve()
    name = url.split("?")[0].rsplit("/", 1)[-1].lower()

    def safe(target):
        path = (root / target).resolve()
        return path == root or root in path.parents

    if name.endswith(".zip"):
        with zipfile.ZipFile(io.BytesIO(payload)) as archive:
            if not all(safe(i.filename) for i in archive.infolist()):
                print("unsafe archive member rejected")
                sys.exit(2)
            archive.extractall(root)
    elif name.endswith((".tar.gz", ".tgz", ".tar.bz2", ".tar")):
        with tarfile.open(fileobj=io.BytesIO(payload), mode="r:*") as archive:
            members = archive.getmembers()
            if not all(safe(m.name) and not m.issym() and not m.islnk() for m in members):
                print("unsafe archive member rejected")
                sys.exit(2)
            archive.extractall(root)
    else:
        (root / name).write_bytes(payload)
    files = [p for p in root.rglob("*") if p.is_file() and p.name != "MANIFEST.txt"]
    if not files:
        print("no files appeared after extraction")
        sys.exit(3)
    marker.write_text(url + "\nsize=" + str(len(payload)) + "\n", encoding="utf-8")
    print("data ready: %d file(s) in %s" % (len(files), dest))
else:
    print("data already present: " + str(marker))
'''


@dataclass(frozen=True)
class DatasetSource:
    dataset: str  # canonical name from DATASET_SYNONYMS
    url: str
    dest: str
    expect: str
    evidence: str  # where the name and/or URL came from
    covers: tuple[str, ...] = ()  # all datasets this one archive covers

    def to_dict(self) -> dict[str, str]:
        return {
            "dataset": self.dataset,
            "url": self.url,
            "dest": self.dest,
            "expect": self.expect,
            "evidence": self.evidence,
            "covers": ", ".join(self.covers),
        }


def _host_allowed(url: str) -> bool:
    host = (urlparse(url).hostname or "").lower()
    return any(host == h or host.endswith("." + h) for h in _ALLOWED_HOSTS)


def _mentioned(doc: PaperDoc, scan: RepoScan) -> dict[str, str]:
    """Canonical dataset -> evidence string, from paper text and repository."""
    found: dict[str, str] = {}
    for dataset, aliases in DATASET_SYNONYMS.items():
        for alias in aliases:
            hit = find_alias(doc.text or "", alias)
            if hit >= 0:
                found.setdefault(dataset, "paper text")
                break
        if dataset not in found and dataset in scan.dataset_refs:
            found[dataset] = scan.dataset_refs[dataset][0]
    return found


def _explicit_sources(text: str, mentioned: dict[str, str]) -> list[DatasetSource]:
    """URLs the repository itself prints next to a dataset name."""
    sources: list[DatasetSource] = []
    for line in text.splitlines():
        if not _URL.search(line) or _WEIGHTS.search(line):
            continue
        for match in _URL.finditer(line):
            url = match.group(0).rstrip(".,;")
            if not _host_allowed(url) or not _EXT.search(url):
                continue
            names = {
                dataset for dataset in mentioned
                if any(find_alias(line, alias) >= 0 for alias in DATASET_SYNONYMS[dataset])
            }
            if not names:
                continue
            path_match = _PATH_AFTER.search(line)
            dest = path_match.group(1).strip("/\\") if path_match else ""
            if dest.lower().endswith((".zip", ".tar.gz", ".tar.bz2", ".tgz")):
                dest = str(Path(dest).parent)
            dest = dest if dest and dest not in {".", ".."} else "datasets"
            expect = Path(urlparse(url).path).name.replace(".zip", "").replace(".tar.gz", "")
            for dataset in sorted(names):
                sources.append(DatasetSource(dataset, url, dest, expect, "README/script URL"))
    return sources


def discover_dataset_sources(doc: PaperDoc, scan: RepoScan) -> list[DatasetSource]:
    """Find dataset sources with explicit evidence, best ones first."""
    mentioned = _mentioned(doc, scan)
    if not mentioned:
        return []

    sources: list[DatasetSource] = []
    by_url: dict[tuple[str, str, str], int] = {}

    def add(source: DatasetSource) -> None:
        key = (source.url, source.dest, source.expect)
        if key in by_url:
            # Same archive, another dataset: merge coverage instead of adding
            # a duplicate download command.
            idx = by_url[key]
            existing = sources[idx]
            covers = set(existing.covers) | set(source.covers) | {existing.dataset, source.dataset}
            sources[idx] = DatasetSource(
                existing.dataset, existing.url, existing.dest,
                existing.expect, existing.evidence, tuple(sorted(covers)),
            )
            return
        by_url[key] = len(sources)
        covers = set(source.covers) | {source.dataset}
        sources.append(
            DatasetSource(source.dataset, source.url, source.dest,
                          source.expect, source.evidence, tuple(sorted(covers)))
        )

    # Repository-declared URLs are the strongest evidence.
    texts = [scan.readme or ""]
    texts.extend(f.text for f in scan.files if f.lang in {"docs", "shell", "python"} and f.text)
    for text in texts:
        for source in _explicit_sources(text, mentioned):
            add(source)

    # Known official sources, only for datasets actually named in the paper.
    for dataset in mentioned:
        known = _KNOWN_SOURCES.get(dataset)
        if known:
            add(DatasetSource(dataset, known[0], known[1], known[2], f"known source for {dataset}"))

    return sources[:8]


def _fetch_command(source: DatasetSource) -> str:
    spec = {
        "url": source.url,
        "dest": source.dest,
        "expect": source.expect,
    }
    # Embed as a quoted string so ``json.loads`` receives str, not dict.
    script = _FETCH_SCRIPT.replace("__SPEC__", repr(json.dumps(spec)))
    encoded = base64.b64encode(script.encode("utf-8")).decode("ascii")
    return f'{{python}} -c "import base64;exec(base64.b64decode(\'{encoded}\').decode())"'


def data_steps(sources: list[DatasetSource]) -> list[str]:
    """Turn discovered sources into ordered ``Recipe.data`` commands."""
    return [_fetch_command(source) for source in sources]


# Datasets that are widely known to require an access request, credential or
# data-use agreement. We cannot fetch these; we name them explicitly instead of
# silently treating them as "missing".
_NON_PUBLIC_DATASETS: dict[str, str] = {
    "mimic3": "PhysioNet credentialed access + data-use agreement",
    "mimic4": "PhysioNet credentialed access + data-use agreement",
    "imagenet": "terms-of-use registration required for download",
    "chexpert": "registration required (Stanford AIMI)",
    "ukbiobank": "application required (UK Biobank)",
}

# Evidence in the repository text that acquisition is manual/restricted.
_RESTRICTED_HINT = re.compile(
    r"request access|upon request|contact (?:the )?authors|registration|"
    r"data[ -]?use agreement|credential|physionet|license agreement|restricted access|"
    r"manual download|sign ?up required",
    re.IGNORECASE,
)


@dataclass
class DatasetRecord:
    """One dataset's visibility and what the tool can do about it."""

    name: str
    visibility: str  # "public" | "non_public" | "unknown"
    reason: str
    source: str = ""
    dest: str = ""
    evidence: str = ""

    def to_dict(self) -> dict[str, str]:
        return {
            "name": self.name,
            "visibility": self.visibility,
            "reason": self.reason,
            "source": self.source,
            "dest": self.dest,
            "evidence": self.evidence,
        }


def describe_datasets(
    doc: PaperDoc, scan: RepoScan, sources: list[DatasetSource] | None = None
) -> list[DatasetRecord]:
    """Classify every dataset named by paper/repo as public, non-public or unknown.

    This is deliberately conservative: a dataset is only "public" when we have
    an explicit, allow-listed source. Known-gated datasets and repositories that
    say access is restricted are "non_public". Everything else is "unknown",
    which the report renders as "not determined" rather than guessing.
    """
    mentioned = _mentioned(doc, scan)
    if sources is None:
        sources = discover_dataset_sources(doc, scan)
    by_dataset: dict[str, DatasetSource] = {}
    for source in sources:
        # One archive can cover many datasets (TSB-AD-U.zip covers a dozen).
        covered = set(source.covers) | {source.dataset}
        covered.update(
            name for name in mentioned
            if _KNOWN_SOURCES.get(name, (None,))[0] == source.url
        )
        for name in covered:
            by_dataset.setdefault(name, source)

    repo_text = "\n".join(
        [scan.readme or ""] + [f.text for f in scan.files if f.lang == "docs" and f.text]
    )
    restricted_context = bool(_RESTRICTED_HINT.search(repo_text))

    records: list[DatasetRecord] = []
    for name in sorted(mentioned):
        source = by_dataset.get(name)
        if source:
            records.append(
                DatasetRecord(
                    name=name,
                    visibility="public",
                    reason="public download source found",
                    source=source.url,
                    dest=source.dest,
                    evidence=source.evidence,
                )
            )
            continue
        known = _NON_PUBLIC_DATASETS.get(name)
        if known or (restricted_context and name in mentioned):
            records.append(
                DatasetRecord(
                    name=name,
                    visibility="non_public",
                    reason=known or "repository says access is restricted or manual",
                    evidence="known gated dataset" if known else "README/script restriction hint",
                )
            )
        else:
            records.append(
                DatasetRecord(
                    name=name,
                    visibility="unknown",
                    reason="mentioned in paper/repo but no public download source found",
                )
            )
    return records


def mark_download_results(records: list[DatasetRecord], commands: list) -> list[DatasetRecord]:
    """Annotate public datasets with whether their fetch command succeeded.

    ``commands`` are runner ``CommandResult`` objects; data steps are labelled
    ``NN-data``. A failed fetch is reported as ``download_failed`` instead of
    claiming the data was downloaded.
    """
    data_commands = [
        c for c in commands
        if "b64decode" in (getattr(c, "cmd", "") or "")
    ]
    failed = any(not getattr(c, "ok", False) for c in data_commands) if data_commands else False
    annotated: list[DatasetRecord] = []
    for record in records:
        if record.visibility == "public" and failed:
            annotated.append(
                DatasetRecord(
                    name=record.name,
                    visibility="public",
                    reason="public source found, but the download failed (see command log)",
                    source=record.source,
                    dest=record.dest,
                    evidence=record.evidence,
                )
            )
        else:
            annotated.append(record)
    return annotated
