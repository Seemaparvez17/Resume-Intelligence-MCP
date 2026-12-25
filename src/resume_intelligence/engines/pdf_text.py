"""Layout-aware text extraction from selectable-text PDFs.

Reading a PDF line by line loses information a resume parser needs: a role and its
right-aligned date become unrelated lines, wrapped sentences are cut in half, sidebars
interleave with the main column, and bullets drawn as shapes vanish. This module uses
the position of each text fragment to restore that structure as plain text.
"""

import logging
import re
import statistics
from collections import Counter
from dataclasses import dataclass

import pymupdf

from resume_intelligence.engines.dates import DATE_POINT, DATE_RANGE
from resume_intelligence.engines.resume_sections import normalize_heading

logger = logging.getLogger(__name__)

# PyMuPDF prints diagnostics to stdout by default, which would corrupt the MCP
# stdio transport when a damaged PDF is opened.
pymupdf.set_messages(pylogging=True, pylogging_name="pymupdf")
pymupdf.TOOLS.mupdf_display_errors(False)
pymupdf.TOOLS.mupdf_display_warnings(False)

MAX_PDF_PAGES = 50
BULLET_CHARS = "•▪◦‣●○■□–*·∙⁃➢➤✓\uf0b7\uf0a7"
_BULLET_ONLY = re.compile(rf"^[{re.escape(BULLET_CHARS)}-]$")
_BULLET_START = re.compile(rf"^[{re.escape(BULLET_CHARS)}-]\s+")
_PAGE_NUMBER = re.compile(r"^(?:page\s+)?\d+\s*(?:of|/)\s*\d+$|^page\s+\d+$", re.IGNORECASE)


@dataclass
class _Fragment:
    x0: float
    y0: float
    x1: float
    y1: float
    text: str
    size: float
    bold: bool
    ends_bold: bool = False  # A bold label may lead into regular text.

    @property
    def style(self) -> tuple[float, bool, bool]:
        return (round(self.size, 1), self.bold, self.text.isupper())


@dataclass
class _Row(_Fragment):
    multi: bool = False  # Built from fragments separated by a wide gap.
    gap: tuple[float, float] | None = None  # Where the last wide gap starts and ends.
    left_ends_bold: bool = False  # Whether the text before that gap ends in bold.


def _page_fragments(page: pymupdf.Page) -> list[_Fragment]:
    """Return text fragments, splitting a line wherever there is a wide gap."""
    flags = pymupdf.TEXTFLAGS_DICT & ~pymupdf.TEXT_PRESERVE_IMAGES
    flags &= ~pymupdf.TEXT_PRESERVE_LIGATURES
    fragments: list[_Fragment] = []
    for block in page.get_text("dict", flags=flags)["blocks"]:
        for line in block.get("lines", []):
            current: _Fragment | None = None
            for span in line["spans"]:
                text = span["text"].replace("\xa0", " ").replace("\u200b", "")
                if not text.strip():
                    if current is not None and not current.text.endswith(" "):
                        current.text += " "
                    continue
                x0, y0, x1, y1 = span["bbox"]
                bold = bool(span["flags"] & 16) or "bold" in span["font"].lower()
                if current is not None and x0 - current.x1 < span["size"] * 1.5:
                    current.text += text
                    current.x1, current.y1 = x1, max(current.y1, y1)
                    current.ends_bold = bold
                else:
                    current = _Fragment(x0, y0, x1, y1, text, span["size"], bold, bold)
                    fragments.append(current)
    for fragment in fragments:
        fragment.text = re.sub(r"\s+", " ", fragment.text).strip()
    return [fragment for fragment in fragments if fragment.text]


def _find_gutter(fragments: list[_Fragment], width: float) -> float | None:
    """Find the x position separating two text columns, if the page has them.

    Right-aligned dates also leave an empty vertical band, so the right-hand side only
    counts as a column when its lines share a left edge and hold substantial text.
    """
    best: tuple[int, float] | None = None
    for percent in range(20, 81):
        x = width * percent / 100
        left = [f for f in fragments if f.x1 <= x]
        right = [f for f in fragments if f.x0 >= x]
        crossing = [f for f in fragments if f.x0 < x < f.x1]
        if len(left) < 6 or len(right) < 6:
            continue
        columns_top = min(max(f.y0 for f in left), max(f.y0 for f in right))
        first_column_line = max(min(f.y0 for f in left), min(f.y0 for f in right))
        if any(first_column_line - 2 <= f.y0 <= columns_top for f in crossing):
            continue
        edge_count = Counter(round(f.x0 / 3) for f in right).most_common(1)[0][1]
        right_chars = sum(len(f.text) for f in right)
        left_chars = sum(len(f.text) for f in left)
        if edge_count < 0.4 * len(right) or min(left_chars, right_chars) < 60:
            continue
        # Dates and places are short; a real column averages longer lines.
        if right_chars / len(right) < 16 and edge_count < 0.8 * len(right):
            continue
        if best is None or len(crossing) < best[0]:
            best = (len(crossing), x)
    return best[1] if best else None


def _rows(fragments: list[_Fragment]) -> list[_Row]:
    """Combine fragments that sit on the same visual line."""
    rows: list[_Row] = []
    margin = max((fragment.x1 for fragment in fragments), default=0.0)
    for fragment in sorted(fragments, key=lambda f: ((f.y0 + f.y1) / 2, f.x0)):
        middle = (fragment.y0 + fragment.y1) / 2
        row = rows[-1] if rows else None
        if row is None or not (row.y0 < middle < row.y1) or (
            abs(middle - (row.y0 + row.y1) / 2) > 0.4 * fragment.size
        ):
            rows.append(_Row(**vars(fragment)))
            continue
        first, second = (row, fragment) if row.x0 <= fragment.x0 else (fragment, row)
        gap = second.x0 - first.x1
        bullet = bool(_BULLET_ONLY.match(first.text))
        # A long title can almost touch the date set against the right margin.
        tab_stop = margin - second.x1 < 2 and gap > fragment.size * 0.25 and _is_date(second.text)
        wide = (gap > fragment.size * 1.5 or tab_stop) and not bullet
        separator = "\t" if wide else ("" if gap < fragment.size * 0.1 else " ")
        lead = second if bullet else first
        rows[-1] = _Row(
            first.x0, min(row.y0, fragment.y0), max(row.x1, fragment.x1),
            max(row.y1, fragment.y1), first.text + separator + second.text,
            lead.size, lead.bold, second.ends_bold, row.multi or wide,
            (first.x1, second.x0) if wide else row.gap,
            first.ends_bold if wide else row.left_ends_bold,
        )
    return rows


def _is_date(text: str) -> bool:
    return bool(DATE_RANGE.fullmatch(text) or DATE_POINT.fullmatch(text))


def _wraps_beside_date(row: _Row, previous: _Row) -> bool:
    """Tell whether a row continues text that ran into a right-aligned date."""
    if previous.gap is None or not _is_date(previous.text.rsplit("\t", 1)[-1]):
        return False
    first_word = row.text.split()[0]
    word_width = (row.x1 - row.x0) * (len(first_word) + 1) / max(len(row.text), 1)
    text_end, date_start = previous.gap
    return (
        abs(row.x0 - previous.x0) < 3
        and abs(row.size - previous.size) < 0.5
        and row.bold == previous.left_ends_bold
        and text_end + word_width + 1.5 * row.size > date_start
    )


def _heading_styles(rows: list[_Row]) -> set[tuple[float, bool, bool]]:
    """Learn which text styles this document uses only for section headings."""
    body_size = statistics.median(row.size for row in rows)
    known: Counter = Counter()
    unknown: Counter = Counter()
    for row in rows[1:]:
        if normalize_heading(row.text):
            known[row.style] += 1
        else:
            unknown[row.style] += 1
    return {
        style
        for style, count in known.items()
        if count >= 2
        and unknown[style] <= count
        # Capital letters alone are not enough: project and company names use them too.
        and (style[0] > body_size + 0.4 or style[1])
    }


def _render(
    rows: list[_Row], styles: set, glyph_bullets: bool, first: _Row
) -> list[str]:
    """Turn the rows of one column into logical lines of text."""
    left = min(row.x0 for row in rows)
    right = max(row.x1 for row in rows)
    gaps = [b.y0 - a.y1 for a, b in zip(rows, rows[1:], strict=False)]
    normal_gap = statistics.median(gaps) if gaps else 0.0
    edges = Counter(round(row.x0) for row in rows)

    lines: list[str] = []
    previous: _Row | None = None
    bullet_x: float | None = None
    beside_date = False  # The current line ends in a date that wrapped text goes before.
    for row in rows:
        text = row.text
        glyph = bool(_BULLET_START.match(text))
        heading = (
            row.style in styles and row is not first and not row.multi and len(text) <= 60
        )
        inferred = (
            not glyph_bullets and not heading and not row.multi
            and left + 5 < row.x0 < left + 60 and edges[round(row.x0)] >= 3
        )
        spaced = previous is not None and row.y0 - previous.y1 > normal_gap + 0.35 * row.size

        joins = False
        if previous is not None and not (spaced or glyph or heading or row.multi):
            if previous.multi:
                joins = beside_date = (
                    not normalize_heading(text) and _wraps_beside_date(row, previous)
                )
            elif not normalize_heading(text):
                first_word = text.split()[0]
                word_width = (row.x1 - row.x0) * (len(first_word) + 1) / max(len(text), 1)
                full = right - left > 120 and previous.x1 + word_width > right - 1
                sentence_end = previous.text.endswith((".", "!", "?")) and text[0].isupper()
                aligned = abs(row.x0 - previous.x0) < 3 and row.bold == previous.ends_bold
                hanging = bullet_x is not None and row.x0 > bullet_x + 3
                joins = hanging or (aligned and full and not sentence_end)
        if joins:
            line, tab, date = lines[-1].rpartition("\t") if beside_date else (lines[-1], "", "")
            hyphenated = line.endswith("-") and text[0].islower()
            lines[-1] = line + (text if hyphenated else f" {text}") + tab + date
        else:
            beside_date = False
            if glyph:
                bullet_x = row.x0
                text = "• " + _BULLET_START.sub("", text)
            else:
                bullet_x = None
                if inferred:
                    text = f"• {text}"
            if heading:
                text = f"## {text}"
            if spaced or heading:
                lines.append("")
            lines.append(text)
        previous = row
    return lines


def _document_text(document: pymupdf.Document) -> str:
    if document.needs_pass:
        raise ValueError(
            "This PDF is password protected. Remove the password and try again."
        )
    if document.page_count > MAX_PDF_PAGES:
        raise ValueError(
            f"This PDF has {document.page_count} pages; the limit is {MAX_PDF_PAGES}."
        )

    columns: list[list[_Row]] = []
    for page in document:
        fragments = [f for f in _page_fragments(page) if not _PAGE_NUMBER.match(f.text)]
        gutter = _find_gutter(fragments, page.rect.width)
        if gutter is None:
            groups = [fragments]
        else:
            left = [f for f in fragments if f.x1 <= gutter]
            right = [f for f in fragments if f.x0 >= gutter]
            top = min(f.y0 for f in left + right)
            crossing = [f for f in fragments if f.x0 < gutter < f.x1]
            header = [f for f in crossing if f.y0 <= top]
            footer = [f for f in crossing if f.y0 > top]
            # A heading block above the columns may be narrower than the gutter.
            start = max(min(f.y0 for f in left), min(f.y0 for f in right)) - 3
            header += [f for f in left + right if f.y0 < start]
            left = [f for f in left if f.y0 >= start]
            right = [f for f in right if f.y0 >= start]
            groups = [header, left, right, footer]
        columns.extend(_rows(group) for group in groups if group)

    if not columns:
        raise ValueError(
            "No selectable text found. This PDF may be scanned and require OCR."
        )
    rows = [row for column in columns for row in column]
    styles = _heading_styles(rows)
    glyph_bullets = any(_BULLET_START.match(row.text) for row in rows)
    parts = ["\n".join(_render(column, styles, glyph_bullets, rows[0])) for column in columns]
    text = "\n\n".join(parts).strip()
    unreadable = sum(1 for char in text if char == "\ufffd" or (char < " " and char not in "\n\t"))
    if unreadable > 0.05 * len(text):
        raise ValueError(
            "Could not read PDF: its text uses a damaged or unsupported font encoding. "
            "Export the resume to PDF again, or paste its text instead."
        )
    return text


def read_pdf(pdf_bytes: bytes) -> str:
    """Extract structured plain text from PDF bytes."""
    if not pdf_bytes:
        raise ValueError("The uploaded PDF is empty.")
    if b"%PDF-" not in pdf_bytes[:1024]:
        raise ValueError("Could not read PDF: the file does not start with a PDF header.")
    try:
        document = pymupdf.open(stream=pdf_bytes, filetype="pdf")
    except Exception as exc:
        logger.info("PDF could not be opened: %s", type(exc).__name__)
        raise ValueError("Could not read PDF: the file is damaged or incomplete.") from exc
    with document:
        try:
            return _document_text(document)
        except ValueError:
            raise
        except Exception as exc:
            logger.info("PDF text extraction failed: %s", type(exc).__name__)
            raise ValueError(
                "Could not read PDF: the file is damaged or incomplete."
            ) from exc
