"""Claim extraction: which numbers would a reproduction have to match?"""

from __future__ import annotations

import re

from ..models import Claim, Evidence, PaperDoc, PaperTable
from ..textutil import (
    METRIC_SYNONYMS,
    dataset_canonical,
    is_number,
    metric_canonical,
    norm,
    norm_key,
    split_sentences,
)

__all__ = ["extract_claims"]

MAX_CLAIMS = 100

_OURS = re.compile(r"\b(ours?|this work|proposed|our method|our model)\b", re.IGNORECASE)
_SPEEDUP_HEADER = re.compile(r"↑|\\uparrow|speed[\s_-]*up", re.IGNORECASE)
_DATASET_HEADERS = ("dataset", "data", "corpus", "benchmark", "task")
_SPLIT_HINTS = ("val", "valid", "test", "dev", "test-dev", "test-std")

# Sections whose prose never states a result, so they are not searched for numbers.
_SKIP_SECTIONS = (
    "method",
    "approach",
    "architecture",
    "implementation",
    "related work",
    "related",
    "introduction",
    "background",
    "preliminar",
    "limitation",
    "conclusion",
    "discussion",
    "references",
    "appendix",
    "acknowledg",
    "supplementary material",
)


def _claim_text(doc: PaperDoc) -> list[tuple[str, str]]:
    """(heading, body) pairs worth searching for numeric claims."""
    pairs: list[tuple[str, str]] = []
    for heading, body in doc.sections.items():
        low = heading.lower()
        if any(key in low for key in _SKIP_SECTIONS):
            continue
        if body.strip():
            pairs.append((heading, body))
    if not pairs and doc.text.strip():
        pairs.append(("Body", doc.text))
    return pairs


def _all_aliases() -> list[str]:
    aliases: set[str] = set()
    for values in METRIC_SYNONYMS.values():
        aliases.update(values)
    # Longest first so "top-1 accuracy" wins over "acc". Alphabetical tie-break
    # keeps results deterministic across processes with hash randomisation.
    return sorted(aliases, key=lambda alias: (-len(alias), alias))


_ALIASES = _all_aliases()
_ALIAS_ALT = "|".join(re.escape(a) for a in _ALIASES)
_FORWARD = re.compile(
    r"(?<![A-Za-z0-9_])(?P<metric>" + _ALIAS_ALT + r")(?![A-Za-z0-9_])\s*(?:score|value)?\s*(?:of|is|was|are|were|=|:|reaches|reached|achieves|achieved|attains|attained)\s*(?P<value>-?\d+(?:\.\d+)?)",
    re.IGNORECASE,
)
_BACKWARD = re.compile(
    r"(?P<value>-?\d+(?:\.\d+)?)\s*(?:%|percent|points?)?\s*(?<![A-Za-z0-9_])(?P<metric>" + _ALIAS_ALT + r")\b",
    re.IGNORECASE,
)


def _row_role(label: str) -> str:
    return "paper" if _OURS.search(label) else "reference"


def _dataset_from(header: str, caption: str, row_value: str) -> str:
    for candidate in (row_value, header, caption):
        found = dataset_canonical(candidate)
        if found:
            return found
    return ""


def _is_speedup_header(name: str) -> bool:
    """True for columns like ``2-hop Acc. ↑`` that report speed, not accuracy."""
    return bool(_SPEEDUP_HEADER.search(name or ""))


def _dataset_in_title(dataset: str, title: str) -> bool:
    """True when the title names this dataset, not merely a prefix of it.

    A bare substring check marks the MNIST baseline row as the paper's own
    result when the title says "MNIST-1D". Compare token sequences instead:
    "MNIST-1D" matches ["mnist", "1d"], while "MNIST" does not.
    """
    def tokens_of(text: str) -> list[str]:
        # Canonical names drop punctuation: mnist1d / cifar10 must still line
        # up with the spelled MNIST-1D / CIFAR-10 in a title.
        spaced = re.sub(r"(?<=[a-z])(?=\d)", " ", (text or "").lower())
        return re.findall(r"[a-z0-9]+", spaced)

    wanted = tokens_of(dataset)
    tokens = tokens_of(title)
    if not wanted:
        return False
    size = len(wanted)
    for idx in range(len(tokens) - size + 1):
        if tokens[idx:idx + size] != wanted:
            continue
        # A short suffix such as MNIST-1D / ImageNet-C is part of the name,
        # not the next word. Do not treat the shorter dataset as a match.
        after = tokens[idx + size] if idx + size < len(tokens) else ""
        if after and len(after) <= 2:
            continue
        return True
    return False


def _clean_result_value(raw: str) -> str:
    """Keep the mean of a cell such as ``85.5 ± 0.5 (64)``."""
    number = r"-?[\d,]+(?:\.\d+)?(?:[eE][+-]?\d+)?"
    value = raw.strip()
    value = re.split(r"[±\u00b1]", value)[0].strip()
    # A cell such as "[81.0]" wraps the value itself rather than annotating it.
    wrapped = re.fullmatch(r"\s*[(\[]\s*(" + number + r")\s*[)\]]\s*", value)
    if wrapped:
        return wrapped.group(1)
    # Repeated trailing annotations are common: "85.5 (64) (95% CI)".
    while re.match(r"^\s*" + number, value):
        stripped = re.sub(r"\s*[(\[]\s*[^)\]]*\s*[)\]]\s*$", "", value).strip()
        if stripped == value:
            break
        value = stripped
    value = value.replace("%", "").rstrip("∗*†‡").strip()
    return value if is_number(value) else ""


def _context_texts(doc: PaperDoc | None, table: PaperTable) -> list[str]:
    """Caption, section and every prose snippet that introduces the table."""
    texts = [table.caption, table.section]
    if doc is not None:
        marker = re.compile(re.escape(table.id) + r"(?=\s*[:\.\u2014]|$)")
        for body in doc.sections.values():
            # A table number is often first mentioned in the Introduction
            # without a metric ("Table 3 illustrates the pipeline"). The
            # metric may only appear in a later Results section, so inspect
            # every mention instead of stopping at the first one.
            for match in marker.finditer(body):
                pos = match.start()
                next_table = re.search(r"Table\s+\d+", body[pos + len(table.id):])
                end = pos + len(table.id) + next_table.start() if next_table else pos + 600
                snippet = body[pos:end]
                if snippet not in texts:
                    texts.append(snippet)
    return texts


def _alias_pattern(alias: str) -> str:
    if alias.endswith("y"):
        stem = re.escape(alias[:-1])
        return r"(?<![a-z0-9])" + stem + r"(?:y|ies)(?![a-z0-9])"
    return r"(?<![a-z0-9])" + re.escape(alias) + r"(?![a-z0-9])"


def _split_from(text: str) -> str:
    for hint in _SPLIT_HINTS:
        if re.search(r"(?<![a-z0-9])" + re.escape(hint) + r"(?![a-z0-9])", text or "", re.I):
            return hint
    return ""


def _metric_from_context(doc: PaperDoc | None, table: PaperTable) -> str:
    """Infer a metric from the table caption or its nearby prose.

    When several metrics are named, the one written first wins; alias length
    only breaks ties at the same position. A caption saying "F1 and accuracy"
    therefore selects F1, not accuracy merely because the alias is longer.
    """
    hits: list[tuple[int, int, str]] = []
    for text in _context_texts(doc, table):
        if not text:
            continue
        for alias in _ALIASES:
            match = re.search(_alias_pattern(alias), text, re.IGNORECASE)
            if match is None:
                continue
            canon = metric_canonical(alias)
            if canon:
                hits.append((match.start(), -len(alias), canon))
    if not hits:
        return ""
    return min(hits, key=lambda hit: (hit[0], hit[1]))[2]


def _metric_context_text(doc: PaperDoc | None, table: PaperTable, metric: str) -> str:
    """A short, human-readable phrase that names the inferred metric."""
    for text in _context_texts(doc, table):
        if not text:
            continue
        if any(
            re.search(_alias_pattern(alias), text, re.IGNORECASE)
            and metric_canonical(alias) == metric
            for alias in _ALIASES
        ):
            return text.strip()[:200]
    return metric


def _dataset_header_indices(header: list[str]) -> list[int]:
    return [idx for idx, name in enumerate(header) if dataset_canonical(name)]


def _claims_from_model_columns(
    table: PaperTable, metric: str, start: int, doc: PaperDoc | None
) -> list[Claim]:
    """Datasets in rows, methods in columns (e.g. MNIST-1D Table 1)."""
    header = table.header
    dataset_col = -1
    for idx, name in enumerate(header):
        if dataset_canonical(name) or norm(name).startswith("dataset"):
            dataset_col = idx
            break
    if dataset_col < 0:
        return []
    model_cols = [
        idx for idx in range(len(header))
        if idx != dataset_col and header[idx].strip() and not _is_speedup_header(header[idx])
    ]
    # A one-method table ("Dataset | Ours") is common; it is still a valid
    # source of claims as long as the column really is the paper's model.
    if not model_cols:
        return []

    title = doc.title if doc is not None else ""
    contexts = _context_texts(doc, table)
    claims: list[Claim] = []
    for row in table.rows:
        if not row or dataset_col >= len(row):
            continue
        label = row[dataset_col].strip()
        dataset = _dataset_from(header[dataset_col], table.caption, label)
        role = _row_role(label)
        if dataset and _dataset_in_title(dataset, title):
            role = "paper"
        if len(model_cols) == 1 and _OURS.search(header[model_cols[0]]):
            role = "paper"
        for idx in model_cols:
            if idx >= len(row):
                continue
            value = _clean_result_value(row[idx])
            if not value:
                continue
            claims.append(
                Claim(
                    id=f"T{start + len(claims) + 1:02d}",
                    metric=metric,
                    raw_metric=header[idx],
                    value=value,
                    row_label=label,
                    dataset=dataset,
                    split=_split_from(header[idx] + " " + " ".join(contexts)),
                    role=role,
                    notes="Metric inferred from table context; methods are columns.",
                    evidence=[
                        Evidence(
                            kind="paper",
                            ref=f"{table.id} / row '{label or '?'}' / column '{header[idx]}'",
                            text=f"{label or '?'}: {header[idx]} = {value}",
                            detail=table.caption,
                        )
                    ],
                )
            )
    return claims


def _claims_from_model_rows(
    table: PaperTable, metric: str, start: int, doc: PaperDoc | None
) -> list[Claim]:
    """Methods in rows, datasets in columns (e.g. GCNII/APPNP tables)."""
    header = table.header
    dataset_cols = _dataset_header_indices(header)
    if not dataset_cols or 0 in dataset_cols:
        return []
    raw_metric = _metric_context_text(doc, table, metric)
    split = _split_from(" ".join(_context_texts(doc, table)))
    claims: list[Claim] = []
    for row in table.rows:
        if not row or not row[0].strip():
            continue
        label = row[0].strip()
        role = _row_role(label)
        for idx in dataset_cols:
            if idx >= len(row):
                continue
            value = _clean_result_value(row[idx])
            if not value:
                continue
            claims.append(
                Claim(
                    id=f"T{start + len(claims) + 1:02d}",
                    metric=metric,
                    raw_metric=raw_metric,
                    value=value,
                    row_label=label,
                    dataset=dataset_canonical(header[idx]) or "",
                    split=split,
                    role=role,
                    notes="Metric inferred from table context; datasets are columns.",
                    evidence=[
                        Evidence(
                            kind="paper",
                            ref=f"{table.id} / row '{label}' / column '{header[idx]}'",
                            text=f"{label}: {header[idx]} = {value}",
                            detail=table.caption,
                        )
                    ],
                )
            )
    return claims


def _claims_from_table(table: PaperTable, start: int, doc: PaperDoc | None = None) -> list[Claim]:
    header = table.header
    if not header:
        return []
    metric_cols: list[tuple[int, str]] = []
    dataset_col = -1
    for idx, name in enumerate(header):
        if _is_speedup_header(name):
            continue
        low = norm(name)
        if any(low.startswith(h) for h in _DATASET_HEADERS):
            dataset_col = idx
            continue
        canon = metric_canonical(name)
        if canon:
            metric_cols.append((idx, canon))
    if not metric_cols:
        metric = _metric_from_context(doc, table)
        if not metric:
            return []
        return _claims_from_model_rows(table, metric, start, doc) or _claims_from_model_columns(
            table, metric, start, doc
        )

    label_col = 0 if not any(idx == 0 for idx, _ in metric_cols) else -1
    claims: list[Claim] = []
    for row in table.rows:
        if not row:
            continue
        label = row[label_col].strip() if label_col >= 0 and label_col < len(row) else ""
        for idx, canon in metric_cols:
            if idx >= len(row):
                continue
            value = _clean_result_value(row[idx])
            if not value:
                continue
            dataset = ""
            if dataset_col >= 0 and dataset_col < len(row):
                dataset = _dataset_from(header[dataset_col], table.caption, row[dataset_col])
            if not dataset:
                dataset = _dataset_from(header[idx], table.caption, "")
            split = _split_from(header[idx] + " " + table.caption)
            claims.append(
                Claim(
                    id=f"T{start + len(claims) + 1:02d}",
                    metric=canon,
                    raw_metric=header[idx],
                    value=value,
                    row_label=label,
                    dataset=dataset,
                    split=split,
                    role=_row_role(label),
                    evidence=[
                        Evidence(
                            kind="paper",
                            ref=f"{table.id} / row '{label or '?'}' / column '{header[idx]}'",
                            text=f"{label or '?'}: {header[idx]} = {value}",
                            detail=table.caption,
                        )
                    ],
                )
            )
    return claims


def _claims_from_text(doc: PaperDoc, start: int) -> list[Claim]:
    claims: list[Claim] = []
    for heading, body in _claim_text(doc):
        for sentence in split_sentences(body):
            if len(sentence) > 600:
                continue
            numbers = re.findall(r"-?\d+(?:\.\d+)?", sentence)
            if len(numbers) != 1 or len(sentence) < 25:
                continue
            match = _FORWARD.search(sentence) or _BACKWARD.search(sentence)
            if not match:
                continue
            canon = metric_canonical(match.group("metric"))
            if not canon:
                continue
            value = match.group("value")
            if not is_number(value):
                continue
            dataset = dataset_canonical(sentence) or ""
            claims.append(
                Claim(
                    id=f"S{start + len(claims) + 1:02d}",
                    metric=canon,
                    raw_metric=match.group("metric"),
                    value=value,
                    row_label="(in-text)",
                    dataset=dataset,
                    role="paper",
                    notes="Extracted from prose, not from a table; verify the surrounding protocol.",
                    evidence=[
                        Evidence(
                            kind="paper",
                            ref=f"{heading} (prose)",
                            text=sentence.strip()[:280],
                        )
                    ],
                )
            )
    return claims


def _paper_names(doc: PaperDoc) -> list[str]:
    """Method names the paper uses for itself, from its title and captions."""
    names: list[str] = []
    title = (doc.title or "").strip()
    if title:
        head = re.split(r"\s+(?:for|on|with|of)\s+|:", title, maxsplit=1, flags=re.IGNORECASE)[0]
        head = re.sub(r"[^A-Za-z0-9+\-]", " ", head).strip()
        if len(head) >= 3:
            names.append(head)
    for table in doc.tables:
        match = re.search(r"\b(?:of|by|with|propose[sd]?)\s+([A-Z][A-Za-z0-9\-]{2,})", table.caption)
        if match:
            names.append(match.group(1))
    return names


def _mark_paper_rows(doc: PaperDoc, claims: list[Claim]) -> None:
    """Recognise the paper's own model even when rows are not labelled "ours".

    Wide PDF tables usually name the method directly (e.g. "TimeRCD"). Without
    this, a single in-text prose claim suppresses the fallback that marks every
    remaining row as the paper's result, and baselines win the ledger.
    """
    keys = [norm_key(name) for name in _paper_names(doc)]
    keys = [key for key in keys if len(key) >= 3]
    if not keys:
        return
    for claim in claims:
        if claim.row_label in {"", "(in-text)", "(paper)"}:
            continue
        row_key = norm_key(claim.row_label)
        if any(key == row_key or (len(key) >= 4 and key in row_key) for key in keys):
            claim.role = "paper"


def _cap_claims(claims: list[Claim], limit: int) -> list[Claim]:
    """Round-robin across metrics so a wide table does not crowd out the rest."""
    if len(claims) <= limit:
        return claims
    groups: dict[str, list[Claim]] = {}
    for claim in claims:
        groups.setdefault(claim.metric, []).append(claim)
    keys = list(groups)
    selected: list[Claim] = []
    while len(selected) < limit and any(groups.values()):
        for key in keys:
            if groups[key] and len(selected) < limit:
                selected.append(groups[key].pop(0))
    return selected


def _renumber(claims: list[Claim]) -> list[Claim]:
    ordered = sorted(claims, key=lambda c: (c.role != "paper", c.metric, c.value))
    for idx, claim in enumerate(ordered, start=1):
        claim.id = f"C{idx:02d}"
    return ordered


def extract_claims(doc: PaperDoc) -> list[Claim]:
    """Build the claim ledger for a paper, table claims first."""
    claims: list[Claim] = []
    for table in doc.tables:
        claims.extend(_claims_from_table(table, len(claims), doc))
    claims.extend(_claims_from_text(doc, len(claims)))

    # De-duplicate on (metric, value, dataset, role) so an "Ours" row that ties
    # a baseline is never dropped in favour of the baseline row.
    seen: set[tuple[str, str, str, str]] = set()
    unique: list[Claim] = []
    for claim in claims:
        key = (claim.metric, claim.value, claim.dataset, claim.role)
        if key in seen:
            continue
        seen.add(key)
        unique.append(claim)

    _mark_paper_rows(doc, unique)
    if not any(c.role == "paper" for c in unique):
        # A single unlabelled row group can safely be treated as the paper's
        # own result. Several named methods with no recognised author name are
        # ambiguous: promote all of them would mix baselines into the claim
        # ledger, so leave them as reference evidence instead.
        labels = {
            claim.row_label for claim in unique
            if claim.row_label and claim.row_label not in {"(in-text)", "(paper)"}
        }
        if len(labels) <= 1:
            for claim in unique:
                claim.role = "paper"
                claim.row_label = claim.row_label or "(paper)"

    ordered = _renumber(unique)
    return _renumber(_cap_claims(ordered, MAX_CLAIMS))
