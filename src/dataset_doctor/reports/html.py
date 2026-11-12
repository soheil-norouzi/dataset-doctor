"""
HTML rendering of a dataset audit report.

The result is a **single self-contained file**: no stylesheet to lose, no script
to run, nothing to fetch from the internet. That is deliberate - a report meant
to be shared and archived has to still work years later, from a USB stick, in
an offline environment, or inside a paper supplement. The per-file detail uses
``<details>``, which collapses and expands without JavaScript, and the print
stylesheet is embedded so a browser can turn the page into a clean PDF.

Like every renderer here it only formats. The numbers, the ordering and the
sentences come from the report model, so this page cannot claim anything the
JSON document of the same run would contradict.
"""

from html import escape
from typing import Any

import humanize

from dataset_doctor.models.quality import Severity
from dataset_doctor.reports.model import DatasetReport, FileReport

#: How many items of a list are printed in one table cell. The full list stays
#: in the JSON report; a 50-class distribution would otherwise stretch the page.
MAX_LISTED_VALUES = 8

#: Styling. Kept as one readable block rather than generated: the whole point of
#: the HTML report is that a person can open the file and see how it was made.
STYLESHEET = """
:root {
  --ink: #1c2128; --muted: #5b6572; --line: #d8dee6; --panel: #f6f8fa;
  --critical: #b3261e; --warning: #8a6100; --info: #0b5f7a; --accent: #24405c;
}
* { box-sizing: border-box; }
body {
  margin: 0 auto; padding: 32px 28px 64px; max-width: 60rem;
  font: 15px/1.55 -apple-system, "Segoe UI", Roboto, Helvetica, Arial, sans-serif;
  color: var(--ink); background: #fff;
}
header.masthead { border-bottom: 2px solid var(--accent); padding-bottom: 18px; margin-bottom: 8px; }
header.masthead h1 { margin: 0 0 4px; font-size: 1.6rem; letter-spacing: -0.01em; }
header.masthead .dataset { margin: 0; font-size: 1.05rem; color: var(--accent); }
dl.meta { display: grid; grid-template-columns: max-content 1fr; gap: 2px 14px; margin: 14px 0 0; font-size: 0.86rem; }
dl.meta dt { color: var(--muted); }
dl.meta dd { margin: 0; }
section { margin-top: 34px; }
section > h2 {
  font-size: 1.15rem; margin: 0 0 12px; padding-bottom: 6px;
  border-bottom: 1px solid var(--line);
}
h3 { font-size: 0.98rem; margin: 22px 0 8px; }
table { border-collapse: collapse; width: 100%; margin: 0 0 14px; font-size: 0.88rem; }
caption { text-align: left; font-weight: 600; padding: 0 0 6px; color: var(--muted); font-size: 0.82rem; }
th, td { border: 1px solid var(--line); padding: 5px 9px; text-align: left; vertical-align: top; }
/* A column table can carry twenty keys; let it scroll rather than squeeze. */
.scroll { overflow-x: auto; }
.scroll table { min-width: 100%; }
th { background: var(--panel); font-weight: 600; }
td.num, th.num { text-align: right; font-variant-numeric: tabular-nums; }
tr.total td { font-weight: 600; background: var(--panel); }
.badge {
  display: inline-block; padding: 1px 8px; border-radius: 10px; font-size: 0.76rem;
  font-weight: 600; text-transform: uppercase; letter-spacing: 0.03em; white-space: nowrap;
}
.sev-critical { background: #fde8e6; color: var(--critical); }
.sev-warning  { background: #fdf3d7; color: var(--warning); }
.sev-info     { background: #e6f2f7; color: var(--info); }
.banner { border-left: 4px solid var(--accent); background: var(--panel); padding: 12px 16px; margin: 0 0 16px; }
.banner.critical { border-left-color: var(--critical); }
.banner.warning  { border-left-color: var(--warning); }
.banner.clean    { border-left-color: #2e7d4f; }
.muted { color: var(--muted); }
.note { color: var(--muted); font-size: 0.86rem; }
.evidence { color: var(--muted); font-size: 0.78rem; font-family: ui-monospace, SFMono-Regular, Menlo, monospace; }
details.file { border: 1px solid var(--line); border-radius: 6px; margin-bottom: 10px; background: #fff; }
details.file > summary { cursor: pointer; padding: 9px 12px; font-weight: 600; }
details.file > summary .muted { font-weight: 400; }
details.file > .body { padding: 0 12px 12px; }
ol.recommendations { margin: 0; padding-left: 0; list-style: none; counter-reset: step; }
ol.recommendations > li { counter-increment: step; border: 1px solid var(--line); border-radius: 6px; padding: 10px 14px; margin-bottom: 8px; }
ol.recommendations > li::before {
  content: counter(step); display: inline-block; min-width: 1.4em; margin-right: 8px;
  color: var(--muted); font-weight: 600;
}
ol.recommendations p { margin: 4px 0 0; }
footer { margin-top: 42px; padding-top: 12px; border-top: 1px solid var(--line); color: var(--muted); font-size: 0.8rem; }
@media print {
  body { max-width: none; padding: 0; font-size: 10.5pt; }
  details.file { break-inside: avoid; }
  details.file > .body { display: block; }
  section { break-inside: avoid-page; }
  a { color: inherit; text-decoration: none; }
}
@media (prefers-color-scheme: dark) {
  :root { --ink: #e6edf3; --muted: #9aa5b1; --line: #30363d; --panel: #161b22; --accent: #7fb2d9; }
  body { background: #0d1117; }
  th { background: var(--panel); }
  .sev-critical { background: #3d1d1c; color: #ff9b93; }
  .sev-warning { background: #3a2f14; color: #e3c46b; }
  .sev-info { background: #14313d; color: #7fc7e6; }
}
"""


def render_html_report(report: DatasetReport) -> str:
    """Render one report model as a complete, self-contained HTML document."""
    return "\n".join(
        [
            "<!doctype html>",
            '<html lang="en">',
            "<head>",
            '<meta charset="utf-8">',
            '<meta name="viewport" content="width=device-width, initial-scale=1">',
            f"<title>{_e(report.name)} - Dataset Doctor audit report</title>",
            f'<meta name="generator" content="dataset-doctor {_e(report.tool_version)}">',
            f"<style>{STYLESHEET}</style>",
            "</head>",
            "<body>",
            _masthead(report),
            _summary(report),
            _composition(report),
            _findings(report),
            _files(report),
            _recommendations(report),
            _footer(report),
            "</body>",
            "</html>",
            "",
        ]
    )


def _masthead(report: DatasetReport) -> str:
    """Title, dataset name, and the facts that make the report a record."""
    meta = [
        ("Path", str(report.path)),
        ("Generated", report.generated_at.strftime("%Y-%m-%d %H:%M:%S %Z").strip()),
        ("Tool", f"dataset-doctor {report.tool_version}"),
        ("Report version", str(report.report_version)),
        ("Thresholds", report.thresholds_source or "defaults"),
    ]
    rows = "".join(f"<dt>{_e(label)}</dt><dd>{_e(value)}</dd>" for label, value in meta)
    return (
        '<header class="masthead">'
        "<h1>Dataset Doctor audit report</h1>"
        f'<p class="dataset">{_e(report.name)}</p>'
        f'<dl class="meta">{rows}</dl>'
        "</header>"
    )


def _summary(report: DatasetReport) -> str:
    """The executive summary: what this is, and whether anything needs attention."""
    summary = report.summary
    coverage = report.statistics.analyzed_share_pct

    rows = [("Files", f"{summary.files:,}")]
    if summary.excluded:
        rows.append(("Excluded by pattern", f"{summary.excluded:,}"))
        rows.append(("Files on disk", f"{summary.files_on_disk:,}"))
    rows.extend(
        [
            ("Total size", humanize.naturalsize(summary.size_bytes, binary=True)),
            ("Analyzed", f"{summary.analyzed:,} ({coverage}% of the dataset)"),
            ("Failed to analyze", f"{summary.failed:,}"),
            ("Unsupported type", f"{summary.unsupported:,}"),
            ("File types", f"{report.statistics.format_count:,}"),
        ]
    )
    body = "".join(
        f'<tr><th>{_e(label)}</th><td class="num">{_e(value)}</td></tr>' for label, value in rows
    )

    return (
        '<section id="summary">'
        "<h2>1. Executive summary</h2>"
        f"{_status_banner(report)}"
        "<table><caption>Run overview</caption><tbody>"
        f"{body}"
        "</tbody></table>"
        f"{_exclusion_note(report)}"
        "</section>"
    )


def _exclusion_note(report: DatasetReport) -> str:
    """
    State the filter that produced this report.

    A page that describes 5 of 86 files without saying so is misleading even if
    every number on it is right, so the patterns and a few removed paths sit
    directly under the totals.
    """
    if not report.exclude_patterns:
        return ""

    parts: list[str] = []

    if report.summary.excluded:
        patterns = ", ".join(f"<code>{_e(pattern)}</code>" for pattern in report.exclude_patterns)
        parts.append(
            f'<p class="note">Applied <code>--exclude</code> pattern(s): {patterns}. '
            "The totals above describe the dataset after exclusion; "
            "Files on disk counts the whole folder.</p>"
        )

        if report.excluded_examples:
            names = ", ".join(
                _e(_relative(item.path, report.path)) for item in report.excluded_examples
            )
            omitted = report.summary.excluded - len(report.excluded_examples)
            more = f" and {omitted:,} more" if omitted > 0 else ""
            parts.append(
                f'<p class="note">Examples of excluded paths: <code>{names}</code>{more}.</p>'
            )

    if report.unmatched_patterns:
        missing = ", ".join(f"<code>{_e(pattern)}</code>" for pattern in report.unmatched_patterns)
        parts.append(f'<p class="note">Pattern(s) matching no files: {missing}.</p>')

    return "".join(parts)


def _relative(path, root) -> str:
    """A path as an exclude pattern would write it."""
    try:
        return path.relative_to(root).as_posix()
    except ValueError:  # defensive: an excluded path is always below the root
        return path.as_posix()


def _status_banner(report: DatasetReport) -> str:
    """One sentence saying what the findings mean, with no verdict attached."""
    counts = report.severity_counts
    highest = report.highest_severity

    if highest is None:
        return (
            '<p class="banner clean">No quality observations were recorded: nothing '
            "measured in this dataset crossed a reporting threshold.</p>"
        )

    tone = "critical" if highest.value == "critical" else "warning"
    return (
        f'<p class="banner {tone}">{counts["critical"]:,} critical, '
        f"{counts['warning']:,} warning and {counts['info']:,} informational "
        f"observation(s). Highest severity: <strong>{_e(highest)}</strong>.</p>"
    )


def _composition(report: DatasetReport) -> str:
    """What the dataset is made of, biggest group first."""
    total = report.summary.files
    rows = []
    for row in report.composition:
        share = f"{row.files / total * 100:.1f}%" if total else "-"
        rows.append(
            f"<tr><td>{_e(row.extension)}</td>"
            f'<td class="num">{row.files:,}</td>'
            f'<td class="num">{_e(humanize.naturalsize(row.size_bytes, binary=True))}</td>'
            f'<td class="num">{share}</td></tr>'
        )

    if not rows:
        return (
            '<section id="composition"><h2>2. Dataset composition</h2>'
            '<p class="note">The dataset holds no files.</p></section>'
        )

    return (
        '<section id="composition">'
        "<h2>2. Dataset composition</h2>"
        "<table><caption>Files per type</caption><thead><tr>"
        '<th>Extension</th><th class="num">Files</th>'
        '<th class="num">Size</th><th class="num">Share</th>'
        f"</tr></thead><tbody>{''.join(rows)}</tbody></table>"
        "</section>"
    )


def _findings(report: DatasetReport) -> str:
    """
    Every observation, with its severity, theme, evidence and location.

    Evidence is printed next to each claim on purpose: the sentence is only
    worth as much as the number behind it, and a reader should never have to
    open the JSON file to check one.
    """
    findings = report.findings
    if not findings:
        return (
            '<section id="quality"><h2>3. Quality findings</h2>'
            '<p class="note">No findings: nothing measured in this dataset crossed a '
            "reporting threshold.</p></section>"
        )

    rows = []
    for finding in findings:
        location = finding.path.name if finding.path is not None else "dataset"
        rows.append(
            f"<tr><td>{_badge(finding.severity)}</td>"
            f"<td>{_e(finding.category)}</td>"
            f"<td>{_e(finding.message)}</td>"
            f"<td>{_e(location)}</td>"
            # _evidence escapes its own values; escaping again here would
            # double-encode them and a PDF would show &#x27; literally.
            f'<td class="evidence">{_evidence(finding.evidence)}</td></tr>'
        )

    return (
        '<section id="quality">'
        "<h2>3. Quality findings</h2>"
        f'<p class="note">{len(findings):,} observation(s), most urgent first. '
        "Observations describe what was measured; they are not a verdict on whether "
        "the dataset is usable.</p>"
        "<table><thead><tr><th>Severity</th><th>Category</th><th>Observation</th>"
        "<th>Where</th><th>Evidence</th></tr></thead>"
        f"<tbody>{''.join(rows)}</tbody></table>"
        "</section>"
    )


def _files(report: DatasetReport) -> str:
    """One collapsible block per file: measurements, notes and findings."""
    blocks = "".join(_file_block(entry) for entry in report.files)
    return (
        '<section id="files">'
        "<h2>4. File details</h2>"
        f'<p class="note">{len(report.files):,} file(s). Expand a row to see what '
        "was measured for that file.</p>"
        f"{blocks}"
        "</section>"
    )


def _file_block(entry: FileReport) -> str:
    """One ``<details>`` block: the heading line stays visible, the rest expands."""
    size = humanize.naturalsize(entry.size_bytes, binary=True)
    summary = (
        f"{_e(entry.name)} "
        f'<span class="muted">- {_e(entry.file_type)} - {_e(size)}'
        + (f" - {len(entry.findings):,} finding(s)" if entry.findings else "")
        + "</span>"
    )

    body = [f'<details class="file"><summary>{summary}</summary><div class="body">']

    if entry.is_unsupported:
        body.append(
            '<p class="note">No analyzer supports this file type, so it was listed '
            "but not inspected.</p>"
        )
    elif entry.analysis_failed:
        body.append(f"<p><strong>Error:</strong> {_e(entry.analysis.error)}</p>")
    else:
        body.append(_measurements(entry.analysis.details))
        for note in entry.analysis.warnings:
            body.append(f'<p class="note">note: {_e(note)}</p>')

    if entry.findings:
        items = "".join(
            f"<li>{_badge(finding.severity)} {_e(finding.message)}</li>"
            for finding in entry.findings
        )
        body.append(f"<h3>Findings</h3><ul>{items}</ul>")

    body.append("</div></details>")
    return "".join(body)


def _measurements(details: dict[str, Any]) -> str:
    """
    Render an analyzer's ``details`` dict as tables.

    The dicts are deliberately free-form - every analyzer fills in its own
    metrics - so this walks them generically: scalars become a metric/value
    table, and a nested mapping of mappings (per column, per array, per
    channel) becomes its own table with one row per entry.
    """
    parts: list[str] = []
    simple: list[tuple[str, str]] = []

    for key, value in details.items():
        if (
            isinstance(value, dict)
            and value
            and all(isinstance(item, dict) for item in value.values())
        ):
            parts.append(_nested_table(key, value))
            continue
        if isinstance(value, dict):
            parts.append(_mapping_table(key, value))
            continue
        simple.append((key, _scalar(value)))

    if simple:
        rows = "".join(f"<tr><th>{_e(key)}</th><td>{value}</td></tr>" for key, value in simple)
        parts.append(f"<table><tbody>{rows}</tbody></table>")

    content = "".join(parts) if parts else '<p class="note">No measurements recorded.</p>'
    return f'<div class="scroll">{content}</div>'


def _nested_table(name: str, entries: dict[str, dict]) -> str:
    """A table for a mapping of mappings: one row per entry, one column per key."""
    columns: list[str] = []
    for entry in entries.values():
        for key in entry:
            if key not in columns:
                columns.append(key)

    head = "".join(f"<th>{_e(column)}</th>" for column in columns)
    rows = []
    for label, entry in entries.items():
        cells = "".join(f"<td>{_scalar(entry.get(column))}</td>" for column in columns)
        rows.append(f"<tr><th>{_e(label)}</th>{cells}</tr>")

    return (
        f"<table><caption>{_e(name)}</caption>"
        f"<thead><tr><th></th>{head}</tr></thead>"
        f"<tbody>{''.join(rows)}</tbody></table>"
    )


def _mapping_table(name: str, values: dict[str, Any]) -> str:
    """A table for a flat mapping."""
    rows = "".join(
        f"<tr><th>{_e(key)}</th><td>{_scalar(value)}</td></tr>" for key, value in values.items()
    )
    return f"<table><caption>{_e(name)}</caption><tbody>{rows}</tbody></table>"


def _recommendations(report: DatasetReport) -> str:
    """
    The rule based next steps.

    Nothing here is inferred, generated or scored: each item is a lookup on a
    finding the quality engine already reported, and the check that produced it
    travels along so a reader can check the suggestion against the section above.
    """
    if not report.recommendations:
        return (
            '<section id="recommendations"><h2>5. Recommendations</h2>'
            '<p class="note">No recommendations were derived: nothing that was '
            "measured needs action.</p></section>"
        )

    items = "".join(
        "<li>"
        f"{_badge(recommendation.severity)} <strong>{_e(recommendation.action)}</strong>"
        f'<p class="note">{_e(recommendation.rationale)}'
        + (
            f" Affects {recommendation.affected:,} observation(s)."
            if recommendation.affected > 1
            else ""
        )
        + (
            f" Examples: {_e(', '.join(path.name for path in recommendation.examples))}."
            if recommendation.examples
            else ""
        )
        + " (check: "
        + _e(recommendation.check)
        + ")</p></li>"
        for recommendation in report.recommendations
    )

    return (
        '<section id="recommendations">'
        "<h2>5. Recommendations</h2>"
        '<p class="note">Derived from the findings above by fixed rules - not by a '
        "model, and not by a judgement about your research question.</p>"
        f'<ol class="recommendations">{items}</ol>'
        "</section>"
    )


def _footer(report: DatasetReport) -> str:
    """Who produced the report, with the honest limits of what it can tell you."""
    summary = report.summary
    counts = report.severity_counts
    return (
        "<footer>"
        f"Generated by dataset-doctor {escape(report.tool_version)} on "
        f"{escape(report.generated_at.strftime('%Y-%m-%d %H:%M %Z').strip())}. "
        f"{summary.failed:,} file(s) failed and {summary.unsupported:,} were not "
        f"supported, so this report covers {summary.analyzed:,} of "
        f"{summary.files:,} file(s). "
        f"{counts['critical']:,} critical / {counts['warning']:,} warning / "
        f"{counts['info']:,} info observation(s). "
        "Observations describe measurements, not whether a dataset is fit for a "
        "particular research question."
        "</footer>"
    )


def _badge(severity: Severity) -> str:
    """A severity as a styled label, so a colour never carries meaning alone."""
    return f'<span class="badge sev-{escape(severity.value)}">{escape(severity)}</span>'


def _evidence(evidence: dict[str, Any]) -> str:
    """The numbers behind a finding, as compact ``key=value`` pairs."""
    if not evidence:
        return ""
    return ", ".join(f"{key}={_scalar(value)}" for key, value in evidence.items())


def _scalar(value: Any) -> str:
    """One cell value, already escaped, with lists flattened for readability."""
    if isinstance(value, bool):
        return "true" if value else "false"
    if isinstance(value, (list, tuple)):
        if not value:
            return "-"
        shown = [_entry(item) for item in value[:MAX_LISTED_VALUES]]
        if len(value) > MAX_LISTED_VALUES:
            shown.append(f"... (+{len(value) - MAX_LISTED_VALUES:,} more)")
        return escape(", ".join(shown))
    if isinstance(value, dict):
        return escape(_entry(value))
    if value is None:
        return "-"
    return escape(str(value))


def _entry(value: Any) -> str:
    """
    A compact printed form for one list item or mapping.

    Value/count pairs are the shape of a class distribution, and read far better
    as ``healthy (9, 90.0%)`` than as the dictionary they are stored as.
    """
    if not isinstance(value, dict):
        return str(value)
    if "value" in value and "count" in value:
        text = f"{value['value']} ({value['count']}"
        if "pct" in value:
            text += f", {value['pct']}%"
        return text + ")"
    return ", ".join(f"{key}: {item}" for key, item in value.items())


def _e(value: Any) -> str:
    """Escape text for HTML. Every value from a dataset goes through here."""
    return escape(str(value), quote=True)
