"""Paper ingest: LaTeX, Markdown, HTML and (optionally) PDF.

The goal is not to render a paper but to recover two things the audit needs:
named sections (so claims can cite "Section 4.2") and tables with their header
row intact (so numbers keep their column meaning).
"""

from __future__ import annotations

import html
import re
from html.parser import HTMLParser
from pathlib import Path

from ..models import PaperDoc, PaperTable
from ..textutil import dataset_canonical, metric_canonical, norm

__all__ = ["load_paper"]


class IngestError(RuntimeError):
    """Raised when a paper cannot be read at all."""


# --------------------------------------------------------------------------- #
# LaTeX
# --------------------------------------------------------------------------- #

_TEX_SECTION = re.compile(r"\\(section|subsection|subsubsection)\*?\s*\{")
_TEX_COMMENT = re.compile(r"(?<!\\)%.*")
_TEX_FORMAT_CMDS = (
    "textbf",
    "textit",
    "emph",
    "texttt",
    "textsc",
    "textrm",
    "text",
    "mathrm",
    "mathbf",
    "mathit",
    "underline",
    "MakeUppercase",
)


def _read_group(src: str, i: int) -> tuple[str, int]:
    """Read a ``{...}`` group starting at ``i`` and return (content, index after)."""
    if i >= len(src) or src[i] != "{":
        return "", i
    depth = 0
    start = i + 1
    j = i
    while j < len(src):
        ch = src[j]
        if ch == "\\":
            j += 2
            continue
        if ch == "{":
            depth += 1
        elif ch == "}":
            depth -= 1
            if depth == 0:
                return src[start:j], j + 1
        j += 1
    return src[start:], len(src)


def _strip_tex_commands(text: str) -> str:
    """Reduce LaTeX markup to readable prose, best effort."""
    out = _TEX_COMMENT.sub("", text)
    # Preserve escaped percent and ± markers before dropping generic commands.
    out = out.replace(r"\%", "%").replace(r"\pm", "±")
    # Keep the argument of formatting commands, drop the command itself.
    for cmd in _TEX_FORMAT_CMDS:
        pattern = re.compile(r"\\" + cmd + r"\s*\{")
        guard = 0
        while guard < 200:
            m = pattern.search(out)
            if not m:
                break
            inner, after = _read_group(out, m.end() - 1)
            out = out[: m.start()] + inner + out[after:]
            guard += 1
    # Commands that carry no prose.
    out = re.sub(r"\\(cite|citep|citet|ref|eqref|label|footnote|thanks)\*?(\[[^\]]*\])?\{[^{}]*\}", "", out)
    out = re.sub(r"\\(begin|end)\{[^{}]*\}", " ", out)
    out = re.sub(r"\\[a-zA-Z]+\*?(\[[^\]]*\])?", " ", out)
    out = out.replace("\\\\", " ").replace("~", " ")
    out = out.replace("{", "").replace("}", "")
    out = out.replace("$", "")
    out = re.sub(r"[ \t]+", " ", out)
    out = re.sub(r"\n{3,}", "\n\n", out)
    return out.strip()


def _clean_cell(cell: str) -> str:
    text = cell.strip()
    text = re.sub(r"\\(hline|toprule|midrule|bottomrule|cmidrule)(\([^)]*\))?(\{[^{}]*\})?", "", text)
    # \multicolumn{n}{spec}{content} -> content
    for _ in range(4):
        m = re.search(r"\\multicolumn\s*\{[^{}]*\}\s*\{[^{}]*\}\s*\{", text)
        if not m:
            break
        inner, after = _read_group(text, m.end() - 1)
        text = text[: m.start()] + inner + text[after:]
    text = _strip_tex_commands(text)
    text = text.replace("\u2212", "-").strip()
    return re.sub(r"\s+", " ", text)


def _split_tex_rows(body: str) -> list[list[str]]:
    rows: list[list[str]] = []
    for raw in re.split(r"\\\\(?:\[[^\]]*\])?", body):
        raw = raw.strip()
        if not raw:
            continue
        # Drop stray rule commands that survived on their own line.
        raw = re.sub(r"\\(hline|toprule|midrule|bottomrule|addlinespace)(\[[^\]]*\])?", "", raw).strip()
        if not raw:
            continue
        cells = [_clean_cell(c) for c in raw.split("&")]
        if any(cells):
            rows.append(cells)
    return rows


def _table_id(index: int) -> str:
    return f"Table {index}"


def _parse_tex_tables(src: str, section_at: list[tuple[int, str]]) -> list[PaperTable]:
    tables: list[PaperTable] = []
    for env in ("table", "table*", "longtable", "tablex"):
        pattern = re.compile(r"\\begin\{" + re.escape(env) + r"\}")
        for m in pattern.finditer(src):
            end_marker = "\\end{" + env + "}"
            end = src.find(end_marker, m.end())
            if end == -1:
                continue
            block = src[m.start() : end]
            caption = ""
            cap_m = re.search(r"\\caption\*?\s*\{", block)
            if cap_m:
                caption = _strip_tex_commands(_read_group(block, cap_m.end() - 1)[0])
            body = ""
            for tab_env in ("tabular*", "tabular", "tabularx", "longtable"):
                tm = re.search(r"\\begin\{" + re.escape(tab_env) + r"\}", block)
                if tm:
                    tend = block.find("\\end{" + tab_env + "}", tm.end())
                    start = tm.end()
                    # Skip the column specification: [pos]{lcc}
                    spec = re.match(r"\s*(\[[^\]]*\])?\s*(\{[^{}]*\})?", block[start:])
                    if spec:
                        start += spec.end()
                    body = block[start : tend if tend != -1 else len(block)]
                    break
            if not body:
                continue
            rows = _split_tex_rows(body)
            if not rows:
                continue
            header = rows[0]
            data = rows[1:]
            if not data:
                continue
            section = ""
            for pos, name in section_at:
                if pos < m.start():
                    section = name
                else:
                    break
            tables.append(
                PaperTable(
                    id=_table_id(len(tables) + 1),
                    caption=caption,
                    header=header,
                    rows=data,
                    section=section,
                )
            )
    return tables


def _parse_tex(src: str, path: str) -> PaperDoc:
    src = src.replace("\r\n", "\n")
    title = ""
    m = re.search(r"\\title\s*\{", src)
    if m:
        title = _strip_tex_commands(_read_group(src, m.end() - 1)[0])

    headings: list[tuple[int, str, str]] = []  # (offset, name, heading text)
    for m in _TEX_SECTION.finditer(src):
        name, _ = _read_group(src, m.end() - 1)
        headings.append((m.start(), m.group(1), _strip_tex_commands(name)))

    sections: dict[str, str] = {}
    for idx, (start, _level, name) in enumerate(headings):
        body_start = src.find("}", start)
        body_end = headings[idx + 1][0] if idx + 1 < len(headings) else len(src)
        body = _strip_tex_commands(src[body_start:body_end])
        if name:
            sections[name] = body

    abs_m = re.search(r"\\begin\{abstract\}(.*?)\\end\{abstract\}", src, re.DOTALL)
    if abs_m:
        sections.setdefault("Abstract", _strip_tex_commands(abs_m.group(1)))

    section_at = [(start, name) for start, _level, name in headings]
    tables = _parse_tex_tables(src, section_at)

    body_text = _strip_tex_commands(re.sub(r"\\begin\{table\*?\}.*?\\end\{table\*?\}", " ", src, flags=re.DOTALL))
    return PaperDoc(
        path=path,
        format="tex",
        title=title,
        sections=sections,
        tables=tables,
        text=body_text,
    )


# --------------------------------------------------------------------------- #
# Markdown
# --------------------------------------------------------------------------- #

_MD_HEADING = re.compile(r"^(#{1,6})\s+(.*)$")
_MD_TABLE_SEP = re.compile(r"^\s*\|?\s*:?-{2,}:?\s*(\|\s*:?-{2,}:?\s*)+\|?\s*$")


def _parse_md_row(line: str) -> list[str]:
    line = line.strip()
    if line.startswith("|"):
        line = line[1:]
    if line.endswith("|"):
        line = line[:-1]
    return [c.strip().strip("`*_") for c in line.split("|")]


def _parse_markdown(src: str, path: str) -> PaperDoc:
    lines = src.replace("\r\n", "\n").split("\n")
    title = ""
    sections: dict[str, str] = {}
    tables: list[PaperTable] = []
    heading = ""
    buf: list[str] = []
    i = 0
    while i < len(lines):
        line = lines[i]
        hm = _MD_HEADING.match(line)
        if hm:
            if heading:
                sections[heading] = "\n".join(buf).strip()
            elif "".join(buf).strip():
                sections.setdefault("Preamble", "\n".join(buf).strip())
            heading = hm.group(2).strip()
            if not title and len(hm.group(1)) == 1:
                title = heading
            buf = []
            i += 1
            continue
        # Pipe table: header row followed by a separator row.
        if (
            "|" in line
            and i + 1 < len(lines)
            and _MD_TABLE_SEP.match(lines[i + 1])
        ):
            header = _parse_md_row(line)
            rows: list[list[str]] = []
            j = i + 2
            while j < len(lines) and "|" in lines[j] and lines[j].strip():
                cells = _parse_md_row(lines[j])
                if any(cells):
                    rows.append(cells)
                j += 1
            if rows:
                tables.append(
                    PaperTable(
                        id=_table_id(len(tables) + 1),
                        caption="",
                        header=header,
                        rows=rows,
                        section=heading,
                    )
                )
            i = j
            continue
        buf.append(line)
        i += 1
    if heading:
        sections[heading] = "\n".join(buf).strip()
    elif "".join(buf).strip():
        sections.setdefault("Preamble", "\n".join(buf).strip())

    body = "\n".join(f"{h}\n{t}" for h, t in sections.items())
    return PaperDoc(
        path=path, format="markdown", title=title, sections=sections, tables=tables, text=body
    )


# --------------------------------------------------------------------------- #
# HTML (ar5iv / arxiv abstract pages)
# --------------------------------------------------------------------------- #


class _PaperHTMLParser(HTMLParser):
    def __init__(self) -> None:
        super().__init__(convert_charrefs=True)
        self.sections: dict[str, str] = {}
        self.tables: list[PaperTable] = []
        self.title = ""
        self._heading = ""
        self._buf: list[str] = []
        self._in_heading = False
        self._heading_tag = ""
        self._in_title = False
        self._table: PaperTable | None = None
        self._row: list[str] | None = None
        self._cell: list[str] | None = None
        self._caption: list[str] | None = None

    # -- helpers ---------------------------------------------------------- #
    def _flush(self) -> None:
        text = re.sub(r"\s+", " ", " ".join(self._buf)).strip()
        self._buf = []
        if not text:
            return
        if self._heading:
            existing = self.sections.get(self._heading, "")
            self.sections[self._heading] = (existing + " " + text).strip() if existing else text
        else:
            self.sections.setdefault("Preamble", "")
            existing = self.sections["Preamble"]
            self.sections["Preamble"] = (existing + " " + text).strip() if existing else text

    def handle_starttag(self, tag: str, attrs) -> None:
        if tag in {"h1", "h2", "h3", "h4", "h5", "h6"}:
            self._flush()
            self._in_heading = True
            self._heading_tag = tag
            self._buf = []
            return
        if tag == "title":
            self._in_title = True
            return
        if tag == "table":
            self._flush()
            self._table = PaperTable(id=_table_id(len(self.tables) + 1), section=self._heading)
            return
        if tag == "caption" and self._table is not None:
            self._caption = []
            return
        if tag == "tr" and self._table is not None:
            self._row = []
            return
        if tag in {"td", "th"} and self._table is not None:
            self._cell = []
            return

    def handle_endtag(self, tag: str) -> None:
        if tag in {"h1", "h2", "h3", "h4", "h5", "h6"} and self._in_heading:
            text = re.sub(r"\s+", " ", " ".join(self._buf)).strip()
            self._buf = []
            if tag == "h1" and not self.title:
                self.title = text
            self._heading = text
            # Register the heading even when it has no prose, so a table under
            # it keeps its section reference.
            if text:
                self.sections.setdefault(text, "")
            self._in_heading = False
            return
        if tag == "title":
            self._in_title = False
            return
        if tag in {"p", "li", "div", "section", "article"}:
            self._flush()
            return
        if tag in {"td", "th"} and self._cell is not None and self._row is not None:
            self._row.append(re.sub(r"\s+", " ", " ".join(self._cell)).strip())
            self._cell = None
            return
        if tag == "caption" and self._caption is not None and self._table is not None:
            self._table.caption = re.sub(r"\s+", " ", " ".join(self._caption)).strip()
            self._caption = None
            return
        if tag == "tr" and self._row is not None and self._table is not None:
            if any(self._row):
                self._table.rows.append(self._row)
            self._row = None
            return
        if tag == "table" and self._table is not None:
            if self._table.rows:
                if len(self._table.rows) == 1:
                    self._table.header = self._table.rows[0]
                    self._table.rows = []
                else:
                    self._table.header = self._table.rows[0]
                    self._table.rows = self._table.rows[1:]
                if self._table.rows:
                    self.tables.append(self._table)
            self._table = None
            return

    def handle_data(self, data: str) -> None:
        if self._in_title:
            self.title += data
            return
        if self._cell is not None:
            self._cell.append(data)
            return
        if self._caption is not None:
            self._caption.append(data)
            return
        if self._table is not None:
            return
        self._buf.append(data)


def _parse_html(src: str, path: str) -> PaperDoc:
    parser = _PaperHTMLParser()
    parser.feed(src)
    parser._flush()
    sections = dict(parser.sections)
    body = "\n".join(f"{h}\n{t}" for h, t in sections.items())
    return PaperDoc(
        path=path,
        format="html",
        title=html.unescape(parser.title).strip(),
        sections=sections,
        tables=parser.tables,
        text=body,
    )


# --------------------------------------------------------------------------- #
# PDF
# --------------------------------------------------------------------------- #

# pypdf flattens tables into lines. Two layouts are worth recovering:
#   * conventional: the header names the metrics, each row is a method;
#   * row-group: the header names the datasets and a standalone label line
#     ("Affiliation-F1", "VUS-PR", ...) starts a block of method rows.
# The second is common in wide benchmark tables and is what makes PDF lossy.
_TABLE_CAPTION = re.compile(r"^\s*Table\s+\d+[.:]?\s*(.*)$", re.IGNORECASE)
_RANK_COLUMN = re.compile(r"^\d+(?:st|nd|rd|th)$", re.IGNORECASE)
_DECIMAL = re.compile(r"-?\d+\.\d+")
_NON_DATASET_COLUMNS = frozenset(
    {
        "metric",
        "metrics",
        "model",
        "models",
        "method",
        "methods",
        "dataset",
        "datasets",
        "total",
        "univariate",
        "multivariate",
        "all",
        "average",
        "avg",
        "mean",
        "rank",
    }
)
_GROUP_LABEL = re.compile(r"\bmodels?\b|\btotal\b", re.IGNORECASE)
_NUMERIC_CELL = re.compile(r"-?\d+(?:\.\d+)?")


def _pdf_header(line: str) -> bool:
    """Is this flattened line plausibly the header of a result table?"""
    tokens = line.split()
    if len(tokens) < 3:
        return False
    if len(_DECIMAL.findall(line)) > max(1, len(tokens) // 4):
        return False
    if {norm(t) for t in tokens} & {"model", "models", "method", "methods"}:
        return True
    return any(metric_canonical(t) for t in tokens)


def _pdf_metric_label(line: str, next_line: str) -> str | None:
    """A metric written on its own line, introducing a block of method rows."""
    text = line.strip()
    if not text or len(text.split()) > 6 or len(text) > 60:
        return None
    if _DECIMAL.search(text) or _GROUP_LABEL.search(text):
        return None
    # The structural signal matters more than the name: the label is followed
    # by a row with several numbers. This also accepts unfamiliar metrics.
    if len(_DECIMAL.findall(next_line)) >= 3:
        return text
    return None


def _pdf_dataset_columns(tokens: list[str]) -> list[str]:
    columns: list[str] = []
    for token in tokens:
        # A known dataset wins over a loose metric alias: the substring matcher
        # maps "Power" -> wer and "SMAP" -> map, which would silently shift
        # every following cell one column to the left.
        if dataset_canonical(token):
            columns.append(token)
            continue
        if norm(token) in _NON_DATASET_COLUMNS or _RANK_COLUMN.match(token):
            continue
        if metric_canonical(token):
            continue
        columns.append(token)
    return columns


_PROSE_TOKENS = frozenset({"of", "the", "with", "for", "and", "in", "to", "a", "an", "is", "are"})


def _pdf_result_row(line: str, expected: int) -> tuple[str, list[str]] | None:
    """Parse a result row, or return ``None`` when its cells cannot be trusted.

    Strict by design. A cell-count mismatch, a stray unit or an out-of-range
    number means the flattened text did not preserve the row; guessing column
    meanings would silently report wrong numbers under the right column name.
    """
    tokens = line.split()
    label_tokens: list[str] = []
    first = len(tokens)
    for idx, token in enumerate(tokens):
        if _DECIMAL.match(token):
            first = idx
            break
        label_tokens.append(token)
    if first == len(tokens) or not label_tokens or len(label_tokens) > 4:
        return None
    if {word.lower() for word in label_tokens} & _PROSE_TOKENS:
        return None
    label = " ".join(label_tokens).strip()
    if len(label) > 40:
        return None

    values: list[str] = []
    for token in tokens[first:]:
        clean = token.split("±")[0].rstrip("∗*†‡%").rstrip(".,;:")
        if _DECIMAL.fullmatch(clean):
            if not 0.0 <= float(clean) <= 100.0:
                return None  # page numbers, counts or latencies are not scores
            values.append(clean)
        elif _NUMERIC_CELL.fullmatch(clean):
            continue  # integer ranking columns
        else:
            return None  # e.g. "35.5M" or a word interleaved between cells
    if len(values) != expected:
        return None
    return label, values


def _pdf_visual_rows(reader) -> list[list[str]]:
    """Numeric token sequences grouped by text-matrix Y coordinate.

    Independent of the flattened reading order, so a row assembled from two
    different visual lines can be detected and dropped.
    """
    visual: list[list[str]] = []
    for page in reader.pages:
        buckets: dict[float, list[str]] = {}
        try:
            def visit(text, _cm, tm, _font, _size):
                if text.strip():
                    buckets.setdefault(round(float(tm[5]), 1), []).append(text)  # noqa: B023 - called within this iteration
            page.extract_text(visitor_text=visit)
        except Exception:
            continue
        for y in sorted(buckets):
            cleaned_line = re.sub(r"[±\u00b1]\s*-?\d+(?:\.\d+)?", "", " ".join(buckets[y]))
            numbers = _DECIMAL.findall(cleaned_line)
            if numbers:
                visual.append(numbers)
    return visual


def _visual_match(values: list[str], visual_rows: list[list[str]]) -> bool:
    needle = " ".join(values)
    return any(needle in " ".join(row) for row in visual_rows)


def _parse_pdf_tables(
    text: str, visual_rows: list[list[str]] | None = None
) -> tuple[list[PaperTable], list[str]]:
    """Recover :class:`PaperTable` objects from flattened pypdf text.

    Rows that cannot be mapped unambiguously are dropped and reported, rather
    than emitted with numbers shifted into the wrong columns.
    """
    lines = text.splitlines()
    tables: list[PaperTable] = []
    warnings: list[str] = []
    rejected = 0
    i = 0
    while i < len(lines):
        if not _TABLE_CAPTION.match(lines[i]):
            i += 1
            continue
        caption_parts = [lines[i].strip()]
        j = i + 1
        while j < len(lines) and not _pdf_header(lines[j]):
            if _TABLE_CAPTION.match(lines[j]):
                break
            caption_parts.append(lines[j].strip())
            j += 1
        if j >= len(lines) or not _pdf_header(lines[j]):
            i = max(j, i + 1)
            continue

        header_tokens = lines[j].split()
        caption = " ".join(part for part in caption_parts if part)
        row_group = any(norm(token) in {"metric", "metrics"} for token in header_tokens)
        dataset_cols = _pdf_dataset_columns(header_tokens) if row_group else []
        if row_group:
            expected = len(dataset_cols)
        else:
            metric_headers = [token for token in header_tokens if metric_canonical(token)]
            expected = len(metric_headers) if metric_headers else max(0, len(header_tokens) - 1)
        j += 1

        metric = ""
        grouped: dict[str, list[tuple[str, list[str]]]] = {}
        plain_rows: list[list[str]] = []
        while j < len(lines):
            stripped = lines[j].strip()
            k = j + 1
            while k < len(lines) and not lines[k].strip():
                k += 1
            next_line = lines[k] if k < len(lines) else ""

            if _TABLE_CAPTION.match(stripped):
                break
            label = _pdf_metric_label(stripped, next_line)
            if label:
                metric = label
                j += 1
                continue
            if _DECIMAL.search(stripped):
                parsed = _pdf_result_row(stripped, expected)
                if parsed is None:
                    rejected += 1
                    j += 1
                    continue
                row_label, values = parsed
                if visual_rows is not None and not _visual_match(values, visual_rows):
                    rejected += 1
                    j += 1
                    continue
                if row_group:
                    grouped.setdefault(metric, []).append((row_label, values))
                else:
                    plain_rows.append([row_label] + values)
                j += 1
                continue
            if len(stripped.split()) <= 8 and _GROUP_LABEL.search(stripped):
                j += 1  # "Zero-Shot Models" / "Grand Total" keep the metric.
                continue
            break  # Prose or a section heading ends the table.

        if row_group:
            for met, entries in grouped.items():
                if not met or not entries:
                    continue
                canon = metric_canonical(met) or met
                long_rows = [
                    [row_label, dataset, value]
                    for row_label, values in entries
                    for dataset, value in zip(dataset_cols, values)
                ]
                if not long_rows:
                    continue
                tables.append(
                    PaperTable(
                        id=f"Table {len(tables) + 1} ({met})",
                        caption=caption,
                        header=["Model", "Dataset", canon],
                        rows=long_rows,
                    )
                )
        elif plain_rows:
            tables.append(
                PaperTable(
                    id=f"Table {len(tables) + 1}",
                    caption=caption,
                    header=header_tokens,
                    rows=plain_rows,
                )
            )
        i = j
    if rejected:
        warnings.append(
            f"{rejected} candidate PDF row(s) were dropped because their cells "
            "could not be mapped to columns without ambiguity."
        )
    return tables, warnings


def _parse_pdf(path: str) -> PaperDoc:
    try:
        from pypdf import PdfReader  # type: ignore
    except ImportError as exc:  # pragma: no cover - depends on optional extra
        raise IngestError(
            "PDF input needs the 'pdf' extra: pip install 'paperrepro[pdf]'. "
            "LaTeX, Markdown and HTML sources need no extra dependency."
        ) from exc
    try:
        reader = PdfReader(path)
    except Exception as exc:  # pragma: no cover - library specific
        raise IngestError(f"Could not read PDF {path}: {exc}") from exc
    chunks: list[str] = []
    for page in reader.pages:
        chunks.append(page.extract_text() or "")
    text = "\n".join(chunks)
    visual_rows = _pdf_visual_rows(reader)
    tables, parse_warnings = _parse_pdf_tables(text, visual_rows)
    # Headings are unrecoverable from text, so expose the whole body as one section.
    sections = {"Body": text} if text.strip() else {}
    warnings = ["PDF input: tables are reconstructed from extracted text; verify the numbers against the page."]
    warnings.extend(parse_warnings)
    if not tables:
        warnings.append("No tables recognised in the PDF; pass the LaTeX source for table-level claims.")
    return PaperDoc(
        path=path,
        format="pdf",
        title=Path(path).stem,
        sections=sections,
        tables=tables,
        text=text,
        warnings=warnings,
    )


# --------------------------------------------------------------------------- #
# Entry point
# --------------------------------------------------------------------------- #


def load_paper(path: str | Path) -> PaperDoc:
    """Load a paper from disk and normalise it into a :class:`PaperDoc`."""
    p = Path(path)
    if not p.exists():
        raise IngestError(f"Paper not found: {p}")
    suffix = p.suffix.lower()
    raw = p.read_bytes()
    if suffix == ".pdf":
        return _parse_pdf(str(p))

    text = raw.decode("utf-8", errors="replace")
    if suffix in {".tex", ".latex"}:
        doc = _parse_tex(text, str(p))
    elif suffix in {".md", ".markdown", ".mdown"}:
        doc = _parse_markdown(text, str(p))
    elif suffix in {".html", ".htm", ".xhtml"}:
        doc = _parse_html(text, str(p))
    elif suffix in {".txt", ".rst"}:
        sections = {"Body": text}
        doc = PaperDoc(path=str(p), format="text", title=p.stem, sections=sections, text=text)
    else:
        # Last resort: sniff the content.
        if "\\documentclass" in text or "\\section{" in text:
            doc = _parse_tex(text, str(p))
        elif "<html" in text[:2000].lower():
            doc = _parse_html(text, str(p))
        elif re.search(r"^#{1,3}\s+", text, re.MULTILINE):
            doc = _parse_markdown(text, str(p))
        else:
            doc = PaperDoc(
                path=str(p),
                format="text",
                title=p.stem,
                sections={"Body": text},
                text=text,
                warnings=["Unknown paper format; treated as plain text."],
            )
    if not doc.sections and not doc.text:
        raise IngestError(f"No readable text found in {p}")
    return doc
