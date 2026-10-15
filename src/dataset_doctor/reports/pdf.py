"""
PDF export, by rendering the HTML report and printing that.

The pipeline is deliberately the obvious one: **report model -> HTML -> PDF**.
Styling lives in the HTML renderer, where it can be read and changed by a web
author, and the PDF is what that page looks like on paper. Rendering the model
straight into PDF operators instead would mean writing the same tables twice and
then letting the two drift apart.

No external converter is required. There is no WeasyPrint, no headless browser
and no C library to install, so this module contains a small layout engine: it
reads the HTML subset the report uses, measures text with the metrics of the
standard PDF fonts, paginates it and writes PDF 1.4 directly. That keeps the
export deterministic and dependency free - a report generated on a laptop, in an
airplane, or in CI is byte for byte the same report.

What that buys, and what it costs: the output is typographically plain - text,
tables and rules, in the base-14 Helvetica and Helvetica-Bold - and the HTML
colours become severity colours rather than design. It is meant to be printed
and filed, not admired. If a future release wants richer layout, the place to
add it is here: a real HTML-to-PDF engine can replace :func:`html_to_pdf`
without touching the model, the HTML, or the CLI.
"""

from dataclasses import dataclass, field
from html.parser import HTMLParser

from dataset_doctor.reports.html import render_html_report
from dataset_doctor.reports.model import DatasetReport

# -- page geometry (A4, portrait, in PostScript points) ----------------------
PAGE_WIDTH = 595
PAGE_HEIGHT = 842
MARGIN_LEFT = 56
MARGIN_RIGHT = 56
MARGIN_TOP = 56
MARGIN_BOTTOM = 64  #: leaves room for the page footer

CONTENT_WIDTH = PAGE_WIDTH - MARGIN_LEFT - MARGIN_RIGHT
CONTENT_TOP = PAGE_HEIGHT - MARGIN_TOP
CONTENT_BOTTOM = MARGIN_BOTTOM

# -- type scale ---------------------------------------------------------------
BODY_SIZE = 9.0
BODY_LEADING = 12.0
TABLE_SIZE = 8.0
TABLE_LEADING = 10.0

#: Ink colours, as PDF ``rg`` operands.
INK = "0.11 0.13 0.16"
MUTED = "0.36 0.40 0.45"
RULE = "0.85 0.87 0.90"
HEADER_FILL = "0.96 0.97 0.98"
SEVERITY_INK = {
    "critical": "0.70 0.15 0.12",
    "warning": "0.54 0.38 0.00",
    "info": "0.04 0.37 0.48",
}


# -- font metrics -------------------------------------------------------------
# Advance widths per 1000 units for the printable ASCII range, from the Adobe
# AFM files of the standard (base-14) fonts. They are what lets this module wrap
# text without a font library; any other code point falls back to the width of
# "?" so an exotic character can never desynchronise the layout.
_HELVETICA = (
    278,
    278,
    355,
    556,
    556,
    889,
    667,
    191,
    333,
    333,
    389,
    584,
    278,
    333,
    278,
    278,
    556,
    556,
    556,
    556,
    556,
    556,
    556,
    556,
    556,
    556,
    278,
    278,
    584,
    584,
    584,
    556,
    1015,
    667,
    667,
    722,
    722,
    667,
    611,
    778,
    722,
    278,
    500,
    667,
    556,
    833,
    722,
    778,
    667,
    778,
    722,
    667,
    611,
    722,
    667,
    944,
    667,
    667,
    611,
    278,
    278,
    278,
    469,
    556,
    333,
    556,
    556,
    500,
    556,
    556,
    278,
    556,
    556,
    222,
    222,
    500,
    222,
    833,
    556,
    556,
    556,
    556,
    333,
    500,
    278,
    556,
    500,
    722,
    500,
    500,
    500,
    334,
    260,
    334,
    584,
)

_HELVETICA_BOLD = (
    278,
    333,
    474,
    556,
    556,
    889,
    722,
    238,
    333,
    333,
    389,
    584,
    278,
    333,
    278,
    278,
    556,
    556,
    556,
    556,
    556,
    556,
    556,
    556,
    556,
    556,
    333,
    333,
    584,
    584,
    584,
    611,
    975,
    722,
    722,
    722,
    722,
    667,
    611,
    778,
    722,
    278,
    556,
    722,
    611,
    833,
    722,
    778,
    667,
    778,
    722,
    667,
    611,
    722,
    667,
    944,
    667,
    667,
    611,
    333,
    278,
    333,
    584,
    556,
    333,
    556,
    611,
    556,
    611,
    556,
    333,
    611,
    611,
    278,
    278,
    556,
    278,
    889,
    611,
    611,
    611,
    611,
    389,
    556,
    333,
    611,
    556,
    778,
    556,
    556,
    500,
    389,
    280,
    389,
    584,
)

REGULAR_WIDTHS = dict(zip(range(32, 127), _HELVETICA))
BOLD_WIDTHS = dict(zip(range(32, 127), _HELVETICA_BOLD))
FALLBACK_WIDTH = 556


def text_width(text: str, size: float, bold: bool = False) -> float:
    """Width of ``text`` in points, at ``size``, in one of the two fonts."""
    widths = BOLD_WIDTHS if bold else REGULAR_WIDTHS
    total = sum(widths.get(ord(character), FALLBACK_WIDTH) for character in text)
    return total * size / 1000.0


def wrap(text: str, width: float, size: float, bold: bool = False) -> list[str]:
    """
    Greedy word wrap into lines that fit ``width`` points.

    A single word longer than the column (a path, a long identifier) is broken
    rather than allowed to run off the page.
    """
    lines: list[str] = []
    for paragraph in text.splitlines() or [""]:
        words = paragraph.split()
        if not words:
            lines.append("")
            continue

        current = ""
        for word in words:
            candidate = f"{current} {word}" if current else word
            if text_width(candidate, size, bold) <= width:
                current = candidate
                continue

            if current:
                lines.append(current)
                current = ""

            while text_width(word, size, bold) > width:
                head = ""
                for index, character in enumerate(word):
                    if text_width(head + character, size, bold) > width:
                        break
                    head += character
                if not head:  # a single glyph wider than the column
                    head, word = word[0], word[1:]
                lines.append(head)
                word = word[len(head) :]
            current = word

        lines.append(current)

    return lines


# -- the HTML subset ----------------------------------------------------------
#: Tags that open a text block, and the block kind each one becomes. ``summary``
#: is a heading because <details> is collapsed on screen but printed open, and
#: ``dt``/``dd`` are a label and its value.
_BLOCK_TAGS = {
    "h1": "h1",
    "h2": "h2",
    "h3": "h3",
    "h4": "h4",
    "p": "p",
    "li": "li",
    "summary": "h3",
    "dt": "h4",
    "dd": "p",
}

#: Never rendered: styling, metadata, and anything a browser would execute.
_IGNORED = {"head", "title", "style", "script"}

#: One cell of a table: its text, and the ink colour it should be drawn in.
Cell = tuple[str, str]


@dataclass(frozen=True)
class Block:
    """A laid-out element of the report: a heading, a paragraph, or a table."""

    kind: str
    text: str = ""
    caption: str = ""
    headers: tuple[Cell, ...] = ()
    rows: tuple[tuple[Cell, ...], ...] = ()


@dataclass
class _Table:
    """Table being read: its caption, and its rows as they arrive."""

    caption: str = ""
    rows: list[tuple[bool, tuple[Cell, ...]]] = field(default_factory=list)


class _BlockReader(HTMLParser):
    """
    Read the HTML the report renders into :class:`Block` objects.

    This is not an HTML engine and does not try to be: it understands the tags
    the report actually emits, ignores everything else, and never executes
    anything. Nesting a block inside another one keeps the innermost text, which
    is enough because the report does not nest blocks inside paragraphs.
    """

    def __init__(self) -> None:
        super().__init__(convert_charrefs=True)
        self.blocks: list[Block] = []
        self._kind: str | None = None
        self._text: list[str] = []
        self._table: _Table | None = None
        self._row: list[Cell] | None = None
        self._row_is_header = False
        self._cell: list[str] | None = None
        self._color = INK
        self._skip_depth = 0

    # -- tags ---------------------------------------------------------------

    def handle_starttag(self, tag, attrs):
        if tag in _IGNORED:
            self._skip_depth += 1
            return
        if self._skip_depth:
            return

        if tag == "table":
            self._table = _Table()
        elif tag == "caption" and self._table is not None:
            self._cell = []  # the caption is collected like a cell, then trimmed
        elif tag == "tr":
            self._row = []
            self._row_is_header = False
        elif tag in {"th", "td"}:
            self._cell = []
            if tag == "th":
                self._row_is_header = True
            self._color = _severity_color(attrs) if tag == "td" else self._color
        elif tag == "br":
            self._buffer().append("\n")
        elif tag in _BLOCK_TAGS and self._kind is None:
            self._kind = _BLOCK_TAGS[tag]
            self._text = []

    def handle_endtag(self, tag):
        if tag in _IGNORED:
            self._skip_depth = max(0, self._skip_depth - 1)
            return
        if self._skip_depth:
            return

        if tag == "caption":
            self._close_caption()
        elif tag in {"th", "td"}:
            self._close_cell()
        elif tag == "tr":
            self._close_row()
        elif tag == "table":
            self._close_table()
        elif tag in _BLOCK_TAGS and self._kind is not None:
            self._close_block()

    def handle_data(self, data):
        if self._skip_depth:
            return
        if self._cell is None and self._kind is None:
            return  # whitespace between blocks carries no meaning
        self._buffer().append(data)

    # -- state --------------------------------------------------------------

    def _buffer(self) -> list[str]:
        """The list new text belongs to: a cell's, or the open block's."""
        return self._cell if self._cell is not None else self._text

    def _close_caption(self):
        """The table caption is collected in a cell buffer, then moved here."""
        if self._table is not None and self._cell is not None:
            self._table.caption = _clean("".join(self._cell))
        self._cell = None

    def _close_cell(self):
        """One cell finished: keep its text and the colour it was marked with."""
        if self._cell is None:
            return
        if self._table is not None and self._row is not None:
            self._row.append((_clean("".join(self._cell)), self._color))
        self._cell = None
        self._color = INK

    def _close_block(self) -> None:
        text = _clean("".join(self._text))
        if text:
            self.blocks.append(Block(kind=self._kind, text=text))
        self._kind = None
        self._text = []

    def _close_row(self) -> None:
        if self._table is None or self._row is None:
            return
        self._table.rows.append((self._row_is_header, tuple(self._row)))
        self._row = None
        self._row_is_header = False

    def _close_table(self) -> None:
        table, self._table = self._table, None
        if table is None:
            return

        headers: tuple[Cell, ...] = ()
        rows = table.rows
        if rows and rows[0][0]:  # a <thead> row, or a leading row of <th>s
            headers, rows = rows[0][1], rows[1:]

        self.blocks.append(
            Block(
                kind="table",
                caption=table.caption,
                headers=headers,
                rows=tuple(cells for _is_header, cells in rows),
            )
        )


def _severity_color(attrs) -> str:
    """The ink for a severity badge, taken from its class."""
    classes = dict(attrs).get("class", "")
    for severity, ink in SEVERITY_INK.items():
        if f"sev-{severity}" in classes:
            return ink
    return INK


def _clean(text: str) -> str:
    """Collapse the whitespace of HTML source into readable text."""
    return " ".join(text.split())


# -- layout -------------------------------------------------------------------
#: Typography per block kind: size, leading, space above, space below.
_STYLES = {
    "h1": (16.0, 20.0, 0.0, 6.0),
    "h2": (12.0, 15.0, 14.0, 5.0),
    "h3": (10.0, 13.0, 10.0, 3.0),
    "h4": (9.0, 12.0, 7.0, 1.0),
    "p": (BODY_SIZE, BODY_LEADING, 0.0, 5.0),
    "li": (BODY_SIZE, BODY_LEADING, 0.0, 2.0),
}
_HEADING_KINDS = {"h1", "h2", "h3", "h4"}

CELL_PADDING = 3.0
LIST_INDENT = 14.0


class _Layout:
    """
    Flow blocks onto pages and record the drawing operators for each one.

    The pages come out as lists of PDF operators rather than bytes, because the
    page footer needs to know how many pages there are in total ("page 2 of 7")
    before the first page can be written.
    """

    def __init__(self, blocks: list[Block]) -> None:
        self.pages: list[list[str]] = [[]]
        self.y = CONTENT_TOP
        for block in blocks:
            getattr(self, f"_draw_{block.kind}", self._draw_unknown)(block)

    # -- page handling -------------------------------------------------------

    @property
    def _page(self) -> list[str]:
        return self.pages[-1]

    def _break(self) -> None:
        """Start a new page and put the cursor back at the top."""
        self.pages.append([])
        self.y = CONTENT_TOP

    def _reserve(self, height: float) -> None:
        """Make sure ``height`` points fit, breaking the page if they do not."""
        if self.y - height < CONTENT_BOTTOM:
            self._break()

    # -- primitives ----------------------------------------------------------

    def _text(self, runs: list[tuple[str, bool, str]], size: float, x: float) -> None:
        """Draw one line of runs at the current cursor, then advance it."""
        for text, bold, color in runs:
            font = "F2" if bold else "F1"
            self._page.append(
                f"BT /{font} {size} Tf {color} rg 1 0 0 1 {x:.2f} {self.y:.2f} Tm "
                f"({_pdf_string(text)}) Tj ET"
            )
        self.y -= size * 1.34

    def _rule(self, color: str = RULE, width: float = 0.6, offset: float = 4.0) -> None:
        self._page.append(
            f"{color} RG {width} w {MARGIN_LEFT:.2f} {self.y - offset:.2f} m "
            f"{PAGE_WIDTH - MARGIN_RIGHT:.2f} {self.y - offset:.2f} l S"
        )

    def _fill(self, x: float, y: float, width: float, height: float, color: str) -> None:
        self._page.append(f"{color} rg {x:.2f} {y:.2f} {width:.2f} {height:.2f} re f")

    # -- blocks --------------------------------------------------------------

    def _draw_unknown(self, block: Block) -> None:
        """A block kind this layout does not know: draw its text as a paragraph."""
        if block.text:
            self._paragraph("p", block.text)

    def _paragraph(self, kind: str, text: str) -> None:
        size, leading, above, below = _STYLES[kind]
        self.y -= above
        lines = wrap(text, CONTENT_WIDTH - (LIST_INDENT if kind == "li" else 0), size)
        for line in lines:
            self._reserve(leading)
            prefix = "-  " if kind == "li" else ""
            indent = LIST_INDENT if kind == "li" else 0
            self._text([(prefix + line, False, INK)], size, MARGIN_LEFT + indent)
            self.y -= leading - size * 1.34
        self.y -= below

    def _draw_h1(self, block: Block) -> None:
        self._paragraph("h1", block.text)

    def _draw_h2(self, block: Block) -> None:
        self._paragraph("h2", block.text)
        self._rule()

    def _draw_h3(self, block: Block) -> None:
        self._paragraph("h3", block.text)

    def _draw_h4(self, block: Block) -> None:
        self._paragraph("h4", block.text)

    def _draw_p(self, block: Block) -> None:
        self._paragraph("p", block.text)

    def _draw_li(self, block: Block) -> None:
        self._paragraph("li", block.text)

    def _draw_table(self, block: Block) -> None:
        """Draw a table, repeating the header row when it runs onto a new page."""
        columns = max(
            [len(block.headers), *(len(row) for row in block.rows)],
            default=0,
        )
        if not columns:
            return
        widths = _column_widths(block, columns)

        if block.caption:
            self.y -= 4.0
            self._reserve(TABLE_LEADING + 2)
            self._text([(block.caption, True, INK)], TABLE_SIZE + 0.5, MARGIN_LEFT)
            self.y -= 2.0

        if block.headers:
            self._row(block.headers, widths, header=True)
        for row in block.rows:
            if self.y - 24 < CONTENT_BOTTOM:
                self._break()
                if block.headers:
                    self._row(block.headers, widths, header=True)
            self._row(row, widths, header=False)
        self.y -= 6.0

    def _row(self, cells: tuple[Cell, ...], widths: list[float], *, header: bool) -> None:
        """Draw one table row: wrapped cells, then a rule under it."""
        wrapped = [
            (
                wrap(cell[0], max(width - 2 * CELL_PADDING, 10.0), TABLE_SIZE, bold=header),
                cell[1],
            )
            for cell, width in zip(cells, widths)
        ]
        while len(wrapped) < len(widths):
            wrapped.append(([""], INK))

        height = max(len(lines) for lines, _ in wrapped) * TABLE_LEADING + 2 * CELL_PADDING
        self._reserve(height)
        top = self.y
        bottom = top - height

        if header:
            self._fill(MARGIN_LEFT, bottom, sum(widths), height, HEADER_FILL)

        x = MARGIN_LEFT
        for (lines, color), width in zip(wrapped, widths):
            line_y = top - CELL_PADDING
            for line in lines:
                line_y -= TABLE_SIZE
                self._page.append(
                    f"BT /{'F2' if header else 'F1'} {TABLE_SIZE} Tf {color} rg "
                    f"1 0 0 1 {x + CELL_PADDING:.2f} {line_y:.2f} Tm ({_pdf_string(line)}) Tj ET"
                )
                line_y -= TABLE_LEADING - TABLE_SIZE
            x += width

        self._page.append(
            f"{RULE} RG 0.4 w {MARGIN_LEFT:.2f} {bottom:.2f} m "
            f"{MARGIN_LEFT + sum(widths):.2f} {bottom:.2f} l S"
        )
        self.y = bottom


# -- writing the file ---------------------------------------------------------
MIN_COLUMN = 24.0
FOOTER_SIZE = 7.5


def _column_widths(block: Block, columns: int) -> list[float]:
    """
    Share the content width between the columns.

    Every table fills the text column: narrow ones (a metric and its value) look
    deliberate that way, and wide ones (a column profile with twenty keys) are
    scaled down so the page keeps its margins.

    The share is proportional to the natural width, but never below the width of
    the longest single word in the header. Without that floor a header such as
    "Severity" is broken across two lines, which reads as a rendering bug rather
    than as a narrow table. Body cells may still break mid-word: a long path or
    identifier is split across lines rather than allowed to run off the page.
    """
    natural = []
    floors = []
    for index in range(columns):
        header_word = 0.0
        widest = 0.0
        if index < len(block.headers):
            header_text = block.headers[index][0]
            header_word = _widest_word(header_text, TABLE_SIZE, bold=True)
            widest = text_width(header_text, TABLE_SIZE, bold=True)
        for row in block.rows:
            if index < len(row):
                text = row[index][0]
                widest = max(widest, text_width(text, TABLE_SIZE))
        natural.append(widest + 2 * CELL_PADDING)
        # The floor keeps the header whole: body text may break mid-word
        # (a long path is split across lines) but a header such as
        # "Severity" broken across two lines reads as a rendering bug.
        floors.append(max(header_word + 2 * CELL_PADDING, MIN_COLUMN))

    if sum(floors) >= CONTENT_WIDTH:
        # Even the floors do not fit: split what there is proportionally.
        return [width * (CONTENT_WIDTH / sum(floors)) for width in floors]

    spare = CONTENT_WIDTH - sum(floors)
    growable = [width - floor for width, floor in zip(natural, floors)]
    total_growable = sum(growable) or 1.0
    widths = [floor + spare * (room / total_growable) for floor, room in zip(floors, growable)]

    # Give the rounding remainder to the column that can use it best.
    widest = widths.index(max(widths))
    widths[widest] += CONTENT_WIDTH - sum(widths)
    return widths


def _widest_word(text: str, size: float, bold: bool = False) -> float:
    """Width of the longest unbreakable word in ``text``."""
    return max((text_width(word, size, bold) for word in text.split()), default=0.0)


def _pdf_string(text: str) -> str:
    """Encode a string as a PDF literal string in WinAnsi encoding."""
    encoded = text.encode("cp1252", errors="replace").decode("cp1252")
    return encoded.replace("\\", "\\\\").replace("(", "\\(").replace(")", "\\)")


def _footer_ops(index: int, total: int, label: str) -> list[str]:
    """The line printed at the foot of every page: who made it, and where we are."""
    y = 40.0
    left = f"{label}"
    right = f"page {index} of {total}"
    return [
        f"{RULE} RG 0.4 w {MARGIN_LEFT} {y + 14:.2f} m {PAGE_WIDTH - MARGIN_RIGHT} {y + 14:.2f} l S",
        f"BT /F1 {FOOTER_SIZE} Tf {MUTED} rg 1 0 0 1 {MARGIN_LEFT} {y:.2f} Tm ({_pdf_string(left)}) Tj ET",
        f"BT /F1 {FOOTER_SIZE} Tf {MUTED} rg 1 0 0 1 "
        f"{PAGE_WIDTH - MARGIN_RIGHT - text_width(right, FOOTER_SIZE):.2f} {y:.2f} Tm "
        f"({_pdf_string(right)}) Tj ET",
    ]


def _write_pdf(pages: list[list[str]], *, title: str, producer: str, created: str) -> bytes:
    """
    Assemble the objects, the cross reference table and the trailer of a PDF 1.4 file.

    Content streams are left uncompressed on purpose: a dataset audit report is
    small, and a readable stream can be grepped when somebody asks what a PDF
    actually says.
    """
    objects: list[bytes] = [b""] * 5
    objects[2] = (
        b"<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica /Encoding /WinAnsiEncoding >>"
    )
    objects[3] = (
        b"<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica-Bold /Encoding /WinAnsiEncoding >>"
    )
    objects[4] = (
        f"<< /Title ({_pdf_string(title)}) /Producer ({_pdf_string(producer)}) "
        f"/Creator ({_pdf_string(producer)}) /CreationDate ({created}) >>"
    ).encode("cp1252", errors="replace")

    page_numbers: list[int] = []
    for operators in pages:
        stream = "\n".join(operators).encode("cp1252", errors="replace")
        contents = len(objects) + 1
        objects.append(
            b"<< /Length " + str(len(stream)).encode() + b" >>\nstream\n" + stream + b"\nendstream"
        )
        page_numbers.append(len(objects) + 1)
        objects.append(
            f"<< /Type /Page /Parent 2 0 R /MediaBox [0 0 {PAGE_WIDTH} {PAGE_HEIGHT}] "
            f"/Resources << /Font << /F1 3 0 R /F2 4 0 R >> >> "
            f"/Contents {contents} 0 R >>".encode()
        )

    kids = " ".join(f"{number} 0 R" for number in page_numbers)
    objects[1] = f"<< /Type /Pages /Kids [{kids}] /Count {len(page_numbers)} >>".encode()
    objects[0] = b"<< /Type /Catalog /Pages 2 0 R >>"

    out = bytearray(b"%PDF-1.4\n%\xe2\xe3\xcf\xd3\n")
    offsets: list[int] = []
    for number, body in enumerate(objects, start=1):
        offsets.append(len(out))
        out += f"{number} 0 obj\n".encode() + body + b"\nendobj\n"

    xref_offset = len(out)
    size = len(objects) + 1
    out += f"xref\n0 {size}\n".encode()
    out += b"0000000000 65535 f \n"
    for offset in offsets:
        out += f"{offset:010d} 00000 n \n".encode()
    out += (
        f"trailer\n<< /Size {size} /Root 1 0 R /Info 5 0 R >>\nstartxref\n{xref_offset}\n%%EOF\n"
    ).encode()
    return bytes(out)


# -- the two entry points -----------------------------------------------------
def render_pdf_report(report: DatasetReport) -> bytes:
    """
    Render one report model as a PDF, by way of the HTML report.

    The HTML report is the single description of how the report looks; this
    function prints it. Nothing here reads the model directly, so the PDF and
    the page can never show different numbers.
    """
    label = f"dataset-doctor {report.tool_version} - {report.name}"
    return html_to_pdf(
        render_html_report(report),
        title=f"Dataset Doctor audit report - {report.name}",
        producer=f"dataset-doctor {report.tool_version}",
        label=label,
        created=report.generated_at.strftime("D:%Y%m%d%H%M%S"),
    )


def html_to_pdf(
    html: str,
    *,
    title: str = "Dataset Doctor audit report",
    producer: str = "dataset-doctor",
    label: str | None = None,
    created: str | None = None,
) -> bytes:
    """
    Turn the report's HTML into PDF bytes.

    Exposed separately from :func:`render_pdf_report` so an already rendered HTML
    file - one a user saved, edited or received - can be printed without
    rebuilding the report.
    """
    reader = _BlockReader()
    reader.feed(html)

    pages = _Layout(reader.blocks).pages
    total = len(pages)
    stamped = [
        page + _footer_ops(index, total, label or title)
        for index, page in enumerate(pages, start=1)
    ]
    return _write_pdf(
        stamped,
        title=title,
        producer=producer,
        created=created or _now_stamp(),
    )


def _now_stamp() -> str:
    """A PDF creation date for reports that were not built from a model."""
    from datetime import datetime

    return datetime.now().strftime("D:%Y%m%d%H%M%S")
