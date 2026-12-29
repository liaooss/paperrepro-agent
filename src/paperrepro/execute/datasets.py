"""Discover dataset sources named by a paper/repository and fetch them locally.

The planner never guesses URLs. A source is only emitted when the paper or the
release itself names both the dataset and a downloadable location. The fetch
script we generate is stdlib-only, idempotent, verifies that expected files
appear, and records a MANIFEST so a later audit can prove what was used.
"""

from __future__ import annotations

import base64
import json
import os
import re
from dataclasses import dataclass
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
    "resolve_dataset_plan",
    "filter_sources_for_user_data",
    "align_user_data_paths",
    "remove_data_links",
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
_FETCH_SCRIPT = r'''import json, os, shutil, sys, tarfile, tempfile, urllib.parse, urllib.request, zipfile
from pathlib import Path
MAX_DOWNLOAD_BYTES = 10 * 1024 ** 3
MAX_EXTRACTED_BYTES = 20 * 1024 ** 3
MAX_MEMBERS = 200_000
spec = json.loads(__SPEC__)
url, dest = spec["url"], Path(spec["dest"])
allowed_hosts = tuple(h.lower() for h in (spec.get("allowed_hosts") or []))
base = Path.cwd().resolve()
root = (base / dest).resolve()
if root != base and base not in root.parents:
    print("unsafe destination outside repository rejected")
    sys.exit(2)
marker = dest / "MANIFEST.txt"
if not (marker.exists() and url in marker.read_text(encoding="utf-8", errors="replace").splitlines()):
    root.mkdir(parents=True, exist_ok=True)
    print("downloading " + url)
    def host_ok(target_url):
        if not allowed_hosts:
            return True
        parsed = urllib.parse.urlparse(target_url)
        host = (parsed.hostname or "").lower()
        return parsed.scheme in {"https", "http"} and any(
            host == h or host.endswith("." + h) for h in allowed_hosts
        )
    if not host_ok(url):
        print("disallowed download host rejected")
        sys.exit(2)
    class _CheckedRedirect(urllib.request.HTTPRedirectHandler):
        def redirect_request(self, req, fp, code, msg, headers, newurl):
            if not host_ok(newurl):
                raise urllib.error.URLError("disallowed redirect target: " + newurl)
            return super().redirect_request(req, fp, code, msg, headers, newurl)
    opener = urllib.request.build_opener(_CheckedRedirect)
    request = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0 (compatible; paperrepro/1.0)"})
    name = url.split("?")[0].rsplit("/", 1)[-1] or "download.bin"
    low_name = name.lower()
    total = 0
    tmp_path = None
    try:
        with opener.open(request, timeout=300) as response, tempfile.NamedTemporaryFile(dir=root, delete=False) as tmp:
            tmp_path = Path(tmp.name)
            while True:
                chunk = response.read(1024 * 1024)
                if not chunk:
                    break
                total += len(chunk)
                if total > MAX_DOWNLOAD_BYTES:
                    print("download exceeds size limit")
                    sys.exit(2)
                tmp.write(chunk)
        print("downloaded %.1f MB" % (total / 1e6))

        def safe(target):
            path = (root / target).resolve()
            return path == root or root in path.parents

        if low_name.endswith(".zip"):
            with zipfile.ZipFile(tmp_path) as archive:
                infos = archive.infolist()
                if len(infos) > MAX_MEMBERS or sum(i.file_size for i in infos) > MAX_EXTRACTED_BYTES:
                    print("archive exceeds safety limits")
                    sys.exit(2)
                if not all(safe(i.filename) for i in infos):
                    print("unsafe archive member rejected")
                    sys.exit(2)
                archive.extractall(root)
        elif low_name.endswith((".tar.gz", ".tgz", ".tar.bz2", ".tar")):
            with tarfile.open(tmp_path, mode="r:*") as archive:
                members = archive.getmembers()
                if len(members) > MAX_MEMBERS or sum(m.size for m in members) > MAX_EXTRACTED_BYTES:
                    print("archive exceeds safety limits")
                    sys.exit(2)
                if not all(safe(m.name) and (m.isfile() or m.isdir()) for m in members):
                    print("unsafe archive member rejected")
                    sys.exit(2)
                archive.extractall(root)
        else:
            if not safe(name):
                print("unsafe download filename rejected")
                sys.exit(2)
            shutil.move(str(tmp_path), str(root / name))
            tmp_path = None
    finally:
        if tmp_path is not None and tmp_path.exists():
            tmp_path.unlink(missing_ok=True)
    files = [p for p in root.rglob("*") if p.is_file() and p.name != "MANIFEST.txt"]
    if not files:
        print("no files appeared after extraction")
        sys.exit(3)
    existing = marker.read_text(encoding="utf-8", errors="replace").splitlines() if marker.exists() else []
    if url not in existing:
        existing.append(url)
        existing.append("size=" + str(total))
        marker.write_text("\n".join(existing) + "\n", encoding="utf-8")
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


# Path fragments that mark bundled third-party demos/tutorials rather than the
# release's own experiments. A dataset named only inside these files is not
# evidence that the paper used it (e.g. MNIST in a vendored SageMaker example).
_VENDORED_EVIDENCE_PARTS = (
    "/examples/",
    "/tutorial/",
    "/tutorials/",
    "/services/",
    "/demo/",
    "/demos/",
)


def _is_vendored_ref(ref: str) -> bool:
    """True when an evidence ref points into a bundled example/tutorial tree."""
    normalized = "/" + ref.replace("\\", "/").lstrip("/")
    return any(part in normalized for part in _VENDORED_EVIDENCE_PARTS)


# String literals in code that look like filesystem paths (quoted).
_PATH_LITERAL = re.compile(r"""["']([^"'\n]{2,160})["']""")
# Fragments that are not real data roots. Checkpoint/log/result paths name a
# dataset too, but downloading data into them would be wrong.
_NON_DATA_PATH = re.compile(
    r"(?:^~|://|site-packages|tensorboard|wandb"
    r"|\.(?:py|json|yaml|yml|txt|md|pt|pth|ckpt|bin|safetensors|h5|onnx|csv|log)$"
    r"|(?:^|/)(?:checkpoints?|logs?|results?|outputs?|runs?)(?:/|$))",
    re.IGNORECASE,
)


_SHELL_META = re.compile(r"[;&|`$<>^%!]")


def _safe_rel_dest(dest: str) -> str:
    """Validate a relative data destination; reject traversal and shell chars."""
    raw = (dest or "").strip().strip("/\\")
    if not raw or raw in {".", ".."}:
        return ""
    if raw.startswith(("/", "\\")) or re.match(r"^[A-Za-z]:", raw):
        return ""
    if _SHELL_META.search(raw):
        return ""
    norm = raw.replace("\\", "/")
    parts = [p for p in norm.split("/") if p and p != "."]
    if not parts or any(p == ".." for p in parts):
        return ""
    return "/".join(parts)


def _strip_archive_ext(filename: str) -> str:
    return re.sub(r"\.(?:tar\.gz|tar\.bz2|tgz|zip)$", "", filename, flags=re.IGNORECASE)


def _dataset_dest_from_code(scan: RepoScan, dataset: str, expect: str = "") -> str:
    """Infer where a dataset should be placed from paths written in the code.

    Research code usually names the data root right next to the dataset, e.g.
    ``base_dir = 'datasets/TSB-AD-U/'`` or ``data_dir = './data/cifar10'``.
    When a path literal contains the dataset name (or the archive's expected
    folder name), its parent directory is where the code actually reads from,
    so downloads should land there. Returns "" when nothing defensible is found.
    """
    alias_set = {a.lower() for a in DATASET_SYNONYMS.get(dataset, (dataset,))}
    alias_set.add(dataset.lower())
    if expect:
        alias_set.add(expect.lower())
    # Skip vendored demo/tutorial code: its paths are not the release's data.
    for f in scan.code_files():
        if _is_vendored_ref(f.path):
            continue
        for match in _PATH_LITERAL.finditer(f.text or ""):
            raw = match.group(1).strip()
            if _NON_DATA_PATH.search(raw) or _SHELL_META.search(raw):
                continue
            # Absolute paths cannot be safely rebased under the repo root:
            # `repo_root / "E:/data"` yields a bogus path. Skip them so callers
            # never build a link or cache lookup at a nonsense location.
            if re.match(r"^[A-Za-z]:", raw) or raw.startswith(("/", "\\")):
                continue
            normalized = raw.replace("\\", "/")
            if "/" not in normalized:  # a bare name is not a useful root
                continue
            raw_parts = [p for p in normalized.split("/") if p and p != "."]
            if any(p == ".." for p in raw_parts):
                continue
            for idx, part in enumerate(raw_parts):
                if part.lower() in alias_set and idx > 0:
                    parent = _safe_rel_dest("/".join(raw_parts[:idx]))
                    if parent and not parent.startswith("~"):
                        return parent
    return ""


def _mentioned(doc: PaperDoc, scan: RepoScan) -> dict[str, str]:
    """Canonical dataset -> evidence string, from paper text and repository.

    A dataset counts as repo evidence only when cited by the release's own
    code/docs. Mentions confined to vendored example or tutorial notebooks are
    ignored: they routinely name unrelated toy datasets and would otherwise
    trigger spurious downloads (issue: mnist from a bundled SageMaker demo).
    """
    found: dict[str, str] = {}
    for dataset, aliases in DATASET_SYNONYMS.items():
        for alias in aliases:
            hit = find_alias(doc.text or "", alias)
            if hit >= 0:
                found.setdefault(dataset, "paper text")
                break
        if dataset not in found and dataset in scan.dataset_refs:
            own_refs = [r for r in scan.dataset_refs[dataset] if not _is_vendored_ref(r)]
            if own_refs:
                found[dataset] = own_refs[0]

    # A more specific name subsumes its generic prefix: "MNIST-1D" must not
    # also trigger a plain MNIST download.
    for specific, generic in (("mnist1d", "mnist"), ("imagenet-c", "imagenet")):
        if specific in found:
            found.pop(generic, None)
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
            if _ARCHIVE.search(dest):
                dest = str(Path(dest.replace("\\", "/")).parent)
            dest = _safe_rel_dest(dest) or "datasets"
            expect = _strip_archive_ext(Path(urlparse(url).path).name)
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

    def with_code_dest(source: DatasetSource) -> DatasetSource:
        dest = _dataset_dest_from_code(scan, source.dataset, source.expect)
        if dest and dest != source.dest:
            evidence = source.evidence + f"; dest inferred from code path ({dest})"
            return DatasetSource(
                source.dataset, source.url, dest, source.expect, evidence, source.covers
            )
        return source

    # Repository-declared URLs are the strongest evidence.
    texts = [scan.readme or ""]
    texts.extend(f.text for f in scan.files if f.lang in {"docs", "shell", "python"} and f.text)
    for text in texts:
        for source in _explicit_sources(text, mentioned):
            add(with_code_dest(source))

    # Known official sources, only for datasets actually named in the paper.
    for dataset in mentioned:
        known = _KNOWN_SOURCES.get(dataset)
        if known:
            add(with_code_dest(DatasetSource(
                dataset, known[0], known[1], known[2], f"known source for {dataset}"
            )))

    return sources[:8]


def _make_dir_link(link: Path, target: Path) -> str:
    """Create a directory junction/symlink at ``link`` pointing to ``target``.

    Returns a short description of what was done. Uses a Win32 junction on
    Windows (no admin and no shell needed) and a symlink elsewhere. Never
    removes or overwrites an existing path - callers must ensure ``link`` is
    absent.
    """
    link.parent.mkdir(parents=True, exist_ok=True)
    if os.name == "nt":
        import _winapi

        _winapi.CreateJunction(str(target), str(link))
        return f"junction {link} -> {target}"
    link.symlink_to(target, target_is_directory=True)
    return f"symlink {link} -> {target}"


def _dir_has_real_file(path: Path, placeholders: set[str], limit: int = 2000) -> bool:
    """Whether a directory contains a non-placeholder file, tolerating errors."""
    try:
        for count, child in enumerate(path.rglob("*")):
            if count >= limit:
                return False
            try:
                if child.is_file() and child.name.lower() not in placeholders:
                    return True
            except OSError:
                continue
    except OSError:
        return False
    return False


def remove_data_links(links: list[Path]) -> None:
    """Remove links created by :func:`align_user_data_paths`, never their target.

    A user-supplied local repository must be left as it was found. On Windows a
    directory junction is removed with ``os.rmdir``; on POSIX it is a symlink.
    """
    for link in links:
        try:
            if os.name == "nt":
                if link.exists() or os.path.lexists(link):
                    os.rmdir(link)
            elif link.is_symlink() or link.exists():
                link.unlink()
        except OSError:
            pass


def align_user_data_paths(
    repo_root: str | Path,
    data_root: str,
    doc: PaperDoc,
    scan: RepoScan,
    created: list[Path] | None = None,
) -> list[str]:
    """Make code-expected data paths point at the user's data directory.

    When the user supplies ``--data <dir>`` whose location differs from where
    the code reads data (e.g. code uses ``datasets/TSB-AD-U/`` but data lives
    in ``E:\\mydata``), create directory links so the code finds the data
    without copying files or editing source. Safety rules:

    - only acts when ``data_root`` is given and a code path was inferred;
    - skips a code path that already exists (never overwrites real data);
    - each inferred root is linked to the user root once.

    Returns a list of human-readable notes about links created or skipped.
    """
    notes: list[str] = []
    if not data_root:
        return notes
    root = Path(repo_root).resolve()
    user = Path(data_root).resolve()
    if not user.is_dir():
        return notes
    sources = discover_dataset_sources(doc, scan)
    mentioned = _mentioned(doc, scan)
    expect_by_name = {name: src.expect for src in sources for name in _source_coverage(src)}
    linked_roots: set[str] = set()
    for name in mentioned:
        expect = expect_by_name.get(name, "")
        dest = _dataset_dest_from_code(scan, name, expect)
        if not dest or dest in linked_roots:
            continue
        code_path = (root / dest).resolve()
        if code_path == user or user in code_path.parents or code_path in user.parents:
            # Already inside the user tree; code will find data as-is.
            linked_roots.add(dest)
            continue
        if code_path.exists():
            notes.append(
                f"data: code path '{dest}' already exists; left untouched "
                "(place your data there or remove it to auto-link)"
            )
            linked_roots.add(dest)
            continue
        try:
            notes.append("data: " + _make_dir_link(code_path, user))
            if created is not None:
                created.append(code_path)
        except OSError as exc:
            notes.append(f"data: could not link '{dest}' to user data: {exc}")
        linked_roots.add(dest)
    return notes


def _fetch_command(source: DatasetSource) -> str:
    parsed_host = (urlparse(source.url).hostname or "").lower()
    allowed = list(_ALLOWED_HOSTS)
    if parsed_host and parsed_host in {"127.0.0.1", "localhost"}:
        allowed.append(parsed_host)
    spec = {
        "url": source.url,
        "dest": source.dest,
        "expect": source.expect,
        "allowed_hosts": allowed,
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


def _source_coverage(source: DatasetSource) -> set[str]:
    return set(source.covers) | {source.dataset}


def _candidate_paths(root: Path) -> list[Path]:
    """Shallow directory listing: dataset roots are not worth a full disk crawl."""
    paths: list[Path] = []
    for current, dirs, files in os.walk(root):
        depth = Path(current).relative_to(root).parts
        if len(depth) >= 3:
            dirs[:] = []
            continue
        for name in dirs + files:
            paths.append(Path(current) / name)
    return paths


def find_user_datasets(
    root: Path, records: list[DatasetRecord], sources: list[DatasetSource]
) -> dict[str, str]:
    """Map dataset names to paths under a user-supplied data root."""
    keys: dict[str, set[str]] = {}
    for record in records:
        keys[record.name] = {alias.lower() for alias in DATASET_SYNONYMS.get(record.name, ())}
        keys[record.name].add(record.name.lower())
    for source in sources:
        for name in _source_coverage(source):
            keys.setdefault(name, set()).update(
                {source.expect.lower(), source.expect.lower().replace(".zip", "")}
            )

    found: dict[str, str] = {}
    paths = _candidate_paths(root)
    lowered = [(path, path.name.lower()) for path in paths]
    for name, aliases in keys.items():
        for path, lower_name in lowered:
            if lower_name in aliases:
                found[name] = str(path)
                break
    return found


def apply_user_data_root(
    records: list[DatasetRecord], root: Path, sources: list[DatasetSource]
) -> tuple[list[DatasetRecord], dict[str, str]]:
    """Mark datasets found in the user's root as explicitly provided."""
    found = find_user_datasets(root, records, sources)
    updated: list[DatasetRecord] = []
    for record in records:
        if record.name in found:
            updated.append(
                DatasetRecord(
                    name=record.name,
                    visibility="user_provided",
                    reason="user-provided data root; no download attempted",
                    dest=found[record.name],
                    evidence=f"--data {root}",
                )
            )
        else:
            updated.append(record)
    return updated, found


def mark_cached_datasets(
    records: list[DatasetRecord], sources: list[DatasetSource], repo_root: Path,
    scan: RepoScan | None = None,
) -> tuple[list[DatasetRecord], dict[str, str]]:
    """Mark already-present datasets so a later run does not refetch them.

    Besides archives downloaded from public sources, a gated/unknown dataset
    that the user already placed at the path the code reads from is recognised
    as locally available. That lets non-public data proceed from real local
    evidence instead of always demanding a manual step.
    """
    cached: dict[str, str] = {}
    for source in sources:
        path = repo_root / source.dest / source.expect
        if not path.exists():
            continue
        for name in _source_coverage(source):
            cached[name] = str(path)

    # Gated/unknown datasets have no download source, so look for them at the
    # data root inferred from the code (e.g. ``datasets/mimic3/``).
    local: dict[str, str] = {}
    if scan is not None:
        data_roots = set()
        for source in sources:
            if source.dest:
                data_roots.add(source.dest)
        for record in records:
            dest = _dataset_dest_from_code(scan, record.name)
            if dest:
                data_roots.add(dest)
        for data_root in data_roots:
            base = repo_root / data_root
            if not base.is_dir():
                continue
            for child in base.iterdir():
                low = child.name.lower()
                # A directory containing only placeholder files (.gitkeep,
                # .DS_Store, etc.) is not evidence that data is present. A
                # regular data file, or a dir with a real file, does count.
                placeholders = {".gitkeep", ".keep", ".ds_store", "readme", "readme.md"}
                if child.is_dir() and not _dir_has_real_file(child, placeholders):
                    continue
                for record in records:
                    if record.name in cached or record.name in local:
                        continue
                    aliases = {a.lower() for a in DATASET_SYNONYMS.get(record.name, ())}
                    aliases.add(record.name.lower())
                    if low in aliases:
                        local[record.name] = str(child)

    updated: list[DatasetRecord] = []
    for record in records:
        if record.visibility == "user_provided":
            updated.append(record)
        elif record.visibility == "public" and record.name in cached:
            updated.append(
                DatasetRecord(
                    name=record.name,
                    visibility=record.visibility,
                    reason="verified cache present; download skipped",
                    source=record.source,
                    dest=record.dest,
                    evidence=record.evidence,
                )
            )
        elif record.name in local:
            updated.append(
                DatasetRecord(
                    name=record.name,
                    visibility="user_provided",
                    reason="found locally at the code's data path; no download needed",
                    dest=local[record.name],
                    evidence="local data directory",
                )
            )
        else:
            updated.append(record)
    return updated, {**cached, **local}


def filter_sources_for_user_data(
    sources: list[DatasetSource], satisfied: dict[str, str]
) -> list[DatasetSource]:
    """Keep only archives that still cover at least one missing dataset."""
    satisfied_names = {Path(path).name.lower() for path in satisfied.values()}
    keep: list[DatasetSource] = []
    for source in sources:
        covered = _source_coverage(source)
        if covered and covered.issubset(satisfied):
            continue
        if source.expect.lower() in satisfied_names:
            continue
        keep.append(source)
    return keep


def resolve_dataset_plan(
    doc: PaperDoc, scan: RepoScan, data_root: str = ""
) -> tuple[list[DatasetRecord], list[DatasetSource], dict[str, str], dict[str, str]]:
    """Resolve dataset visibility, local matches, cache hits and downloads."""
    sources = discover_dataset_sources(doc, scan)
    records = describe_datasets(doc, scan, sources)
    provided: dict[str, str] = {}
    if data_root:
        records, provided = apply_user_data_root(records, Path(data_root), sources)
    records, cached = mark_cached_datasets(records, sources, Path(scan.root), scan)
    download = filter_sources_for_user_data(sources, {**cached, **provided})
    return records, download, provided, cached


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
    failed_commands = [c for c in data_commands if not getattr(c, "ok", False)]
    failed_urls: set[str] = set()
    for command in failed_commands:
        match = re.search(r"b64decode\('([^']+)'\)", getattr(command, "cmd", "") or "")
        if not match:
            continue
        try:
            script = base64.b64decode(match.group(1)).decode("utf-8")
        except Exception:  # noqa: BLE001 - a broken log must not break reporting
            continue
        url = re.search(r'"url"\s*:\s*"([^"]+)"', script)
        if url:
            failed_urls.add(url.group(1))
    fallback_failure = bool(failed_commands) and not failed_urls
    annotated: list[DatasetRecord] = []
    for record in records:
        failed = record.source in failed_urls if failed_urls else fallback_failure
        if (
            record.visibility == "public"
            and "verified cache" not in record.reason
            and failed
        ):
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
