"""
PDF export: the report model, printed.

PDF is generated from the HTML report rather than from the model, so these tests
check that promise as well as the output: the file has to be a valid PDF, carry
the same text as the other formats, and survive whatever a dataset contains.

Content streams are uncompressed by design, so a test can read the text straight
out of the bytes - which is also what makes the file debuggable in production.
"""

from datetime import datetime, timezone

from dataset_doctor.analyzers import analyze_file
from dataset_doctor.quality import evaluate
from dataset_doctor.reports.builder import build_report
from dataset_doctor.reports.html import render_html_report
from dataset_doctor.reports.pdf import html_to_pdf, render_pdf_report, text_width, wrap
from dataset_doctor.scanner.filesystem import scan_dataset

FIXED = datetime(2026, 9, 29, 12, 0, tzinfo=timezone.utc)


def report_for(path):
    """A report with a frozen clock, so two runs produce the same PDF."""
    dataset = scan_dataset(path)
    results = [(file, analyze_file(file.path)) for file in dataset.files]
    return build_report(dataset, results, evaluate(dataset, results), generated_at=FIXED)


def pdf_text(pdf: bytes) -> str:
    """Everything the PDF draws, read back out of its content streams."""
    text = pdf.decode("cp1252", errors="replace")
    # PDF literal strings escape ``\``, ``(`` and ``)``: undo that so the
    # text reads the way it was written (``\(s\)`` back to ``(s)``).
    text = text.replace("\\\\", "\x00").replace("\\(", "(").replace("\\)", ")")
    return text.replace("\x00", "\\")


def test_pdf_report_is_a_valid_pdf_file(sample_dataset):
    pdf = render_pdf_report(report_for(sample_dataset))

    assert pdf.startswith(b"%PDF-1.4")
    assert pdf.rstrip().endswith(b"%%EOF")
    assert b"xref" in pdf and b"trailer" in pdf
    assert b"/Type /Catalog" in pdf


def test_pdf_report_is_generated_from_the_html_report(sample_dataset):
    """The pipeline is the promise: HTML in, PDF out - never the model directly."""
    report = report_for(sample_dataset)

    pdf = render_pdf_report(report)
    from_html = html_to_pdf(
        render_html_report(report),
        title=f"Dataset Doctor audit report - {report.name}",
        producer=f"dataset-doctor {report.tool_version}",
        label=f"dataset-doctor {report.tool_version} - {report.name}",
        created=report.generated_at.strftime("D:%Y%m%d%H%M%S"),
    )

    assert pdf == from_html


def test_pdf_report_is_byte_for_byte_reproducible(sample_dataset):
    """The same dataset twice must produce the same file, or it cannot be archived."""
    report = report_for(sample_dataset)

    assert render_pdf_report(report) == render_pdf_report(report)


def test_pdf_report_carries_the_findings_and_their_numbers(sample_dataset):
    report = report_for(sample_dataset)

    text = pdf_text(render_pdf_report(report))

    assert report.name in text
    assert str(report.summary.files) in text
    for finding in report.findings:
        # Text is wrapped in the PDF, so compare on the first 30 characters:
        # short enough to survive a line break anywhere after it.
        assert " ".join(finding.message.split())[:30] in " ".join(text.split())


def test_pdf_report_shows_table_headers_whole(sample_dataset):
    """A header broken mid-word looks like a bug: no column may be too narrow."""
    text = pdf_text(render_pdf_report(report_for(sample_dataset)))

    assert "Severity" in text
    assert "Category" in text
    assert "Evidence" in text


def test_pdf_report_decodes_html_entities_instead_of_printing_them(sample_dataset):
    """Apostrophes and ampersands are escaped in the HTML and must not survive it."""
    text = pdf_text(render_pdf_report(report_for(sample_dataset)))

    assert "&#x27;" not in text
    assert "&amp;" not in text
    assert "'" in text  # the real apostrophe from "column 'age' is ...""


def test_pdf_report_paginates_and_numbers_its_pages(sample_dataset):
    pdf = render_pdf_report(report_for(sample_dataset))
    text = pdf_text(pdf)

    pages = pdf.count(b"/Type /Page ")
    assert pages > 1, "a report with five files should not fit on one page"
    assert f"/Count {pages}".encode() in pdf
    assert f"page 1 of {pages}" in text
    assert f"page {pages} of {pages}" in text


def test_pdf_report_names_the_tool_in_the_footer(sample_dataset):
    report = report_for(sample_dataset)

    text = pdf_text(render_pdf_report(report))

    assert f"dataset-doctor {report.tool_version} - {report.name}" in text


def test_pdf_report_carries_document_metadata(sample_dataset):
    report = report_for(sample_dataset)

    pdf = render_pdf_report(report)

    assert b"/Title (Dataset Doctor audit report - " in pdf
    assert b"/Producer (dataset-doctor " in pdf


def test_html_to_pdf_prints_any_report_html():
    """The entry point is public so a saved HTML file can be printed again."""
    pdf = html_to_pdf(
        "<html><body><h1>Saved report</h1><p>From a file on disk.</p></body></html>",
        title="Saved report",
    )

    text = pdf_text(pdf)
    assert pdf.startswith(b"%PDF-")
    assert "Saved report" in text
    assert "From a file on disk." in text


def test_html_to_pdf_escapes_characters_that_would_break_the_syntax():
    """Parentheses and backslashes are PDF syntax, so they have to be escaped."""
    pdf = html_to_pdf("<html><body><p>a (b) c \\ d</p></body></html>")

    assert b"(a \\(b\\) c \\\\ d)" in pdf
    assert pdf.startswith(b"%PDF-") and pdf.rstrip().endswith(b"%%EOF")


def test_html_to_pdf_survives_characters_it_cannot_encode():
    """Emoji and symbols are replaced, never written as broken bytes."""
    pdf = html_to_pdf("<html><body><p>50% complete - check ✓ done ⚠</p></body></html>")

    assert pdf.startswith(b"%PDF-")
    assert pdf.rstrip().endswith(b"%%EOF")
    assert "50% complete" in pdf_text(pdf)


def test_html_to_pdf_makes_a_page_even_for_an_empty_document():
    pdf = html_to_pdf("<html><body></body></html>")

    assert pdf.count(b"/Type /Page ") == 1
    assert b"/Count 1" in pdf


def test_html_to_pdf_breaks_a_table_across_pages():
    rows = "".join(
        f"<tr><td>row {index}</td><td>{'value ' * 6}{index}</td></tr>" for index in range(120)
    )
    pdf = html_to_pdf(f"<html><body><table>{rows}</table></body></html>")

    assert pdf.count(b"/Type /Page ") > 1
    # The header row is repeated, so the continuation is readable on its own.
    assert pdf_text(pdf).count("value") > 100


def test_wrap_never_lets_a_line_exceed_the_column():
    lines = wrap("averyveryverylongsinglewordthatcannotfit" * 3, 80, 9)

    assert lines
    assert all(text_width(line, 9) <= 80 or len(line) == 1 for line in lines)


def test_wrap_keeps_empty_lines_for_blank_paragraphs():
    assert wrap("first\n\nsecond", 200, 9) == ["first", "", "second"]
