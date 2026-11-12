"""
Report generation: one model, several renderers.

The pipeline upstream of this package measures a dataset and judges it; this
package turns those answers into something a person can read, archive and share.

The rule the whole package follows: **the report model is the only meeting
point**. ``ReportBuilder`` assembles a :class:`DatasetReport` from the scan, the
analyses and the quality report, and every renderer - console, JSON, HTML, PDF -
consumes that one object. No renderer reaches back into the pipeline to
recompute a count or re-sort a table, which is the only way to keep four output
formats from telling four different stories about the same run.
"""

from dataset_doctor.reports.builder import ReportBuilder, build_report
from dataset_doctor.reports.html import render_html_report
from dataset_doctor.reports.json import build_document, render_json_report
from dataset_doctor.reports.markdown import render_markdown_report
from dataset_doctor.reports.model import (
    REPORT_VERSION,
    DatasetReport,
    FileReport,
    FormatSummary,
    Recommendation,
    ReportStatistics,
    ReportSummary,
)
from dataset_doctor.reports.pdf import html_to_pdf, render_pdf_report
from dataset_doctor.reports.recommendations import (
    RULES,
    Rule,
    recommendations_for,
    rule_for,
)

__all__ = [
    "REPORT_VERSION",
    "RULES",
    "Rule",
    "DatasetReport",
    "FileReport",
    "FormatSummary",
    "Recommendation",
    "ReportBuilder",
    "ReportStatistics",
    "ReportSummary",
    "build_document",
    "build_report",
    "html_to_pdf",
    "render_html_report",
    "recommendations_for",
    "render_json_report",
    "render_markdown_report",
    "render_pdf_report",
    "rule_for",
]
