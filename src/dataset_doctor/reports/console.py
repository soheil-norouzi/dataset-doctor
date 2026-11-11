"""
Rich console rendering of a dataset audit report.

The console is the reference implementation of the reporting layer: it is the
format a developer meets first, so the structure defined here - header, summary,
quality status, findings, per file detail, recommendations - is the structure the
HTML page and the PDF follow.

It only formats. Every number and every sentence comes from the report model, so
this output cannot disagree with the JSON document, the HTML page or the PDF of
the same run.
"""

from datetime import datetime
from pathlib import Path
from typing import Callable

import humanize
from rich import box
from rich.console import Console
from rich.markup import escape
from rich.panel import Panel
from rich.table import Table
from rich.text import Text

from dataset_doctor.models.quality import QualityFinding, Severity
from dataset_doctor.reports.model import DatasetReport, FileReport, Recommendation

#: Colours per severity, so "critical" never looks like "info".
SEVERITY_STYLE: dict[Severity, str] = {
    Severity.CRITICAL: "bold red",
    Severity.WARNING: "yellow",
    Severity.INFO: "cyan",
}

#: Findings named one by one before the rest are counted in a single line.
MAX_LISTED_FINDINGS = 20

#: file_type -> dedicated renderer, filled in at the end of the module so that
#: the functions can be referenced after they are defined.
_REPORT_PRINTERS: dict[str, Callable[[Console, dict], None]] = {}


def print_report(console: Console, report: DatasetReport) -> None:
    """
    Print the audit report in the order a reader works through it.

    What this is and how big it is, then whether anything needs attention at
    all, then the observations that explain it, then the measurements behind
    them, and finally the rule based next steps.
    """
    print_header(console, report)
    print_dataset_summary(console, report)
    print_quality_status(console, report)
    print_important_findings(console, report)

    for entry in report.files:
        print_file_report(console, entry)

    print_recommendations(console, report)
    print_summary_footer(console, report)


def print_header(console: Console, report: DatasetReport) -> None:
    """Name the tool, the dataset, and the moment the report was produced."""
    console.print(
        Panel.fit(
            "[bold cyan]Dataset Doctor[/bold cyan] - scientific dataset audit",
            subtitle=f"[dim]{report.name}[/dim]",
        )
    )
    console.print(
        f"[dim]generated {_timestamp(report.generated_at)}"
        f" - dataset-doctor v{report.tool_version}"
        f" - report version {report.report_version}[/dim]"
    )
    source = report.thresholds_source or "defaults"
    console.print(f"[dim]thresholds: {escape(source)}[/dim]")


def print_dataset_summary(console: Console, report: DatasetReport) -> None:
    """The headline numbers of the run."""
    summary = report.summary

    rows = Table(box=box.ROUNDED, show_header=False)
    rows.add_column("Metric", style="cyan")
    rows.add_column("Value", style="green")
    rows.add_row("Dataset", report.name)
    rows.add_row("Location", str(report.path))
    rows.add_row("Files", f"{summary.files:,}")
    rows.add_row("Total size", humanize.naturalsize(summary.size_bytes, binary=True))
    rows.add_row("Analyzed", f"{summary.analyzed:,} of {summary.files:,} file(s)")
    if summary.unsupported:
        rows.add_row("Unsupported", f"[yellow]{summary.unsupported:,}[/yellow]")
    if summary.failed:
        rows.add_row("Failed", f"[red]{summary.failed:,}[/red]")
    if summary.excluded:
        rows.add_row("Excluded", f"[yellow]{summary.excluded:,}[/yellow] [dim]by --exclude[/dim]")
    console.print(rows)

    if report.exclude_patterns:
        print_exclusions(console, report)

    if report.composition:
        print_composition(console, report)


def print_exclusions(console: Console, report: DatasetReport) -> None:
    """
    Name the patterns that reduced the scan, and a few of the files they removed.

    A count alone would leave the reader unable to tell a deliberate filter from
    an over-broad pattern that swallowed the labels file. The patterns and a few
    example paths make the exclusion checkable at a glance. A pattern that
    matched nothing is called out separately: it usually means the pattern was
    too narrow (``raw/*`` does not reach ``raw/2024/``) or misspelled.
    """
    if report.summary.excluded:
        patterns = ", ".join(escape(pattern) for pattern in report.exclude_patterns)
        console.print(f"  [dim]excluded by --exclude: {patterns}[/dim]")

        examples = ", ".join(
            escape(_relative(item.path, report.path)) for item in report.excluded_examples
        )
        if examples:
            omitted = report.summary.excluded - len(report.excluded_examples)
            if omitted > 0:
                examples += f", and {omitted:,} more"
            console.print(f"  [dim]  e.g. {examples}[/dim]")

    if report.unmatched_patterns:
        missing = ", ".join(escape(pattern) for pattern in report.unmatched_patterns)
        console.print(f"  [yellow]note[/yellow] [dim]matched no files: {missing}[/dim]")


def _relative(path: Path, root: Path) -> str:
    """A path as it is written in an exclude pattern, with forward slashes."""
    try:
        return path.relative_to(root).as_posix()
    except ValueError:  # defensive: an excluded path is always below the root
        return path.as_posix()


def print_composition(console: Console, report: DatasetReport) -> None:
    """The file type breakdown, biggest group first - the model ordered it."""
    composition = Table(title="Composition", box=box.ROUNDED)
    composition.add_column("Extension", style="cyan")
    composition.add_column("Files", justify="right", style="green")
    composition.add_column("Size", justify="right", style="green")
    composition.add_column("Share", justify="right", style="green")

    total = report.summary.files
    for row in report.composition:
        share = f"{row.files / total * 100:.1f}%" if total else "-"
        composition.add_row(
            row.extension,
            f"{row.files:,}",
            humanize.naturalsize(row.size_bytes, binary=True),
            share,
        )
    console.print(composition)


def print_quality_status(console: Console, report: DatasetReport) -> None:
    """
    The one section that always prints.

    "0 critical" is a statement worth making: a reader who sees no findings
    should not have to wonder whether the checks ran at all.
    """
    counts = report.severity_counts

    status = Table(title="Quality status", box=box.ROUNDED)
    status.add_column("Severity", style="cyan")
    status.add_column("Observations", justify="right")
    for severity in (Severity.CRITICAL, Severity.WARNING, Severity.INFO):
        status.add_row(_severity_text(severity), f"{counts[str(severity)]:,}")
    console.print(status)
    console.print(f"  [dim]{_status_sentence(report)}[/dim]")


def print_important_findings(console: Console, report: DatasetReport) -> None:
    """
    The observations that need attention, most urgent first.

    Nothing is printed for a dataset with no findings. The absence of this
    section is the statement; a "no findings" box would only add noise to every
    clean run.
    """
    findings = report.findings
    if not findings:
        return

    listed, omitted = _cap(findings, MAX_LISTED_FINDINGS)
    table = Table(title="Important findings", box=box.ROUNDED)
    table.add_column("Severity")
    table.add_column("Category", style="magenta")
    table.add_column("Observation")
    table.add_column("Where", style="dim")

    for finding in listed:
        table.add_row(
            _severity_text(finding.severity),
            str(finding.category),
            finding.message,
            _where(finding),
        )
    console.print(table)

    if omitted:
        console.print(f"  [dim]{omitted:,} further observation(s) are not listed here[/dim]")


def print_generic_report(console: Console, details: dict) -> None:
    """Fallback renderer for a file type without a dedicated one."""
    for key, value in details.items():
        console.print(f"[cyan]{key}[/cyan]: {value}")


def print_csv_report(console: Console, details: dict) -> None:
    """Print a CSV/TSV analysis report."""
    summary = Table(title="Summary", box=box.ROUNDED)
    summary.add_column("Metric", style="cyan")
    summary.add_column("Value", style="green")
    summary.add_row("Rows", _count(details["rows"], details.get("truncated")))
    summary.add_row("Columns", f"{details['column_count']:,}")
    summary.add_row(
        "Missing values",
        f"{details['missing_values']:,} ({details['missing_pct']}%)",
    )
    summary.add_row(
        "Duplicate rows",
        f"{details['duplicate_rows']:,} ({details['duplicate_pct']}%)",
    )
    summary.add_row("Memory used", humanize.naturalsize(details["memory_bytes"], binary=True))
    console.print(summary)

    print_stats_table(console, "Column analysis", "Column", details.get("column_stats", {}))


def print_json_report(console: Console, details: dict) -> None:
    """Print a JSON/JSON Lines analysis report."""
    summary = Table(title="Summary", box=box.ROUNDED)
    summary.add_column("Metric", style="cyan")
    summary.add_column("Value", style="green")
    summary.add_row("Format", details["format"])
    summary.add_row("Records", _count(details["records"], details.get("truncated")))
    summary.add_row("Fields", f"{details['field_count']:,}")
    summary.add_row(
        "Missing values",
        f"{details['missing_values']:,} ({details['missing_pct']}%)",
    )
    summary.add_row("Nested fields", f"{details['nested_fields']:,}")
    summary.add_row("Max nesting depth", f"{details['max_nesting_depth']:,}")
    console.print(summary)

    print_stats_table(console, "Field analysis", "Field", details.get("field_stats", {}))


def print_stats_table(console: Console, title: str, name_header: str, stats: dict) -> None:
    """Print one row per column/field: type, gaps, spread and sample values."""
    if not stats:
        return

    table = Table(title=title, box=box.ROUNDED)
    table.add_column(name_header, style="cyan")
    table.add_column("Type", style="magenta")
    table.add_column("Missing", style="red")
    table.add_column("Unique", style="green")
    table.add_column("Spread", style="yellow")
    table.add_column("Sample values", style="blue")

    for name, info in stats.items():
        table.add_row(
            str(name),
            str(info.get("dtype", "?")),
            f"{info.get('missing', 0):,} ({info.get('missing_pct', 0)}%)",
            f"{info.get('unique', 0):,}",
            _spread(info),
            ", ".join(str(value) for value in info.get("sample_values", [])) or "-",
        )

    console.print(table)


def _spread(info: dict) -> str:
    """Human readable spread of a column: numeric range, dates or text length."""
    minimum, maximum = info.get("min"), info.get("max")
    if minimum is not None and maximum is not None:
        return f"{_short(minimum)} .. {_short(maximum)}"
    if info.get("min_length") is not None:
        return f"length {info['min_length']}-{info['max_length']}"
    return "-"


def _short(value) -> str:
    """Compact formatting for a numeric or date value inside a table cell."""
    if isinstance(value, float):
        if value.is_integer() and abs(value) >= 1000:
            return f"{value:,.0f}"
        return f"{value:.4g}"
    return str(value)


def _count(value: int, truncated: bool | None) -> str:
    """A count, marked when it describes a sample instead of the whole file."""
    text = f"{value:,}"
    return f"{text} [yellow](sampled)[/yellow]" if truncated else text


def print_image_report(console: Console, details: dict) -> None:
    """Print an image analysis report."""
    properties = Table(title="Image properties", box=box.ROUNDED)
    properties.add_column("Property", style="cyan")
    properties.add_column("Value", style="green")
    properties.add_row("Dimensions", f"{details['width']} x {details['height']}")
    properties.add_row("Pixels", f"{details['pixels']:,}")
    properties.add_row("Megapixels", f"{details['megapixels']}")
    properties.add_row("Aspect ratio", f"{details['aspect_ratio']}:1")
    properties.add_row("Mode", details["mode"])
    properties.add_row("Format", details["format"] or "unknown")
    properties.add_row("Has alpha", "yes" if details["has_alpha"] else "no")
    properties.add_row("Is grayscale", "yes" if details["is_grayscale"] else "no")
    console.print(properties)

    channels = details.get("channels", {})
    if channels:
        table = Table(title="Channel statistics", box=box.ROUNDED)
        for heading in ("Channel", "Min", "Max", "Mean", "Std", "Median"):
            table.add_column(heading, style="cyan" if heading == "Channel" else "green")
        for name, stats in channels.items():
            table.add_row(
                name,
                _short(stats["min"]),
                _short(stats["max"]),
                f"{stats['mean']:.2f}",
                f"{stats['std']:.2f}",
                f"{stats['median']:.2f}",
            )
        console.print(table)

    luminance = details.get("luminance") or {}
    if luminance:
        console.print(
            "[cyan]Luminance[/cyan]: "
            f"mean={luminance['mean']:.2f}, std={luminance['std']:.2f}, "
            f"range=[{_short(luminance['min'])} .. {_short(luminance['max'])}]"
        )

    alpha = details.get("alpha")
    if alpha:
        console.print(
            "[cyan]Alpha[/cyan]: "
            f"min={_short(alpha['min'])}, max={_short(alpha['max'])}, "
            f"transparent={alpha['transparent_pixels']:,} ({alpha['transparent_pct']}%)"
        )


def print_numpy_report(console: Console, details: dict) -> None:
    """Print a NumPy (``.npy``/``.npz``) analysis report."""
    console.print(f"[cyan]Format[/cyan]: {details['format']}")
    console.print(f"[cyan]Arrays[/cyan]: {details['array_count']:,}")

    for name, info in details.get("arrays", {}).items():
        console.print(f"\n[bold]{name}[/bold]")

        shape = Table(box=box.ROUNDED, show_header=False)
        shape.add_column("Property", style="cyan")
        shape.add_column("Value", style="green")
        shape.add_row("Shape", _shape_text(info["shape"]))
        shape.add_row("Dtype", info["dtype"])
        shape.add_row("Dimensions", f"{info['ndim']}")
        shape.add_row("Values", f"{info['size']:,}")
        shape.add_row("Memory", humanize.naturalsize(info["nbytes"], binary=True))
        if info.get("sampled"):
            shape.add_row(
                "Statistics from",
                f"{info['sample_size']:,} of {info['size']:,} sampled values",
            )
        console.print(shape)

        if info.get("mean") is not None:
            stats = Table(title="Statistics", box=box.ROUNDED)
            stats.add_column("Metric", style="cyan")
            stats.add_column("Value", style="green")
            for label, key in (
                ("Min", "min"),
                ("Max", "max"),
                ("Mean", "mean"),
                ("Std", "std"),
                ("Median", "median"),
            ):
                stats.add_row(label, _short(info[key]))
            for percentile, value in (info.get("percentiles") or {}).items():
                stats.add_row(percentile.upper(), _short(value))
            console.print(stats)

        counters = _counters(info)
        if counters:
            table = Table(title="Special values", box=box.ROUNDED)
            table.add_column("Value", style="cyan")
            table.add_column("Count", style="red")
            for label, count in counters:
                table.add_row(label, f"{count:,}")
            console.print(table)


def _shape_text(shape) -> str:
    """Shape as NumPy writes it, for readability."""
    if isinstance(shape, list):
        return str(tuple(shape))
    return str(shape)


def _counters(info: dict) -> list[tuple[str, int]]:
    """The counters that exist for this array, in reporting order."""
    labels = (
        ("NaN", "nan_count"),
        ("Infinity", "inf_count"),
        ("Zeros", "zero_count"),
        ("Negative", "negative_count"),
        ("True", "true_count"),
        ("False", "false_count"),
        ("Distinct values", "unique"),
        ("Empty values", "empty_count"),
    )
    return [(label, info[key]) for label, key in labels if isinstance(info.get(key), int)]


def print_file_report(console: Console, entry: FileReport) -> None:
    """
    One file: what was measured, what was found, what the analyzer noted.

    ``note`` is an analyzer telling the truth about its own parsing (sampling,
    skipped lines); a severity word is a quality judgement on top of it. Both
    stay visible, because they answer different questions. A file that failed
    carries only the error: the integrity finding would repeat that same line.
    """
    console.print()
    console.rule(f"[bold]{entry.name}[/bold] ({entry.file_type})", align="left")

    if entry.is_unsupported:
        console.print("  [dim]no analyzer for this file type, so it was not inspected[/dim]")
        return

    analysis = entry.analysis
    if analysis is None:  # unreachable: is_unsupported covers a missing analysis
        return

    if not analysis.ok:
        console.print(f"  [red]Error:[/red] {analysis.error}")
        return

    printer = _REPORT_PRINTERS.get(entry.file_type, print_generic_report)
    printer(console, analysis.details)

    for note in analysis.warnings:
        console.print(f"  [dim]note[/dim] {note}")

    for finding in entry.findings:
        style = SEVERITY_STYLE[finding.severity]
        console.print(f"  [{style}]{finding.severity}[/] {finding.message}")


def print_recommendations(console: Console, report: DatasetReport) -> None:
    """
    The rule based next steps, most urgent first.

    Each line says what to do, why, and how many observations it answers, so a
    reader can check it against the findings above instead of taking it on
    faith. There is no scoring and no advice about what the data means - only
    what the measurements support.
    """
    if not report.recommendations:
        console.print()
        console.print("[dim]No recommendations: nothing that was measured needs action.[/dim]")
        return

    table = Table(title="Recommendations", box=box.ROUNDED, show_lines=True)
    table.add_column("#", justify="right", style="dim")
    table.add_column("Severity")
    table.add_column("Next step")
    table.add_column("Why", style="dim")

    for index, recommendation in enumerate(report.recommendations, start=1):
        table.add_row(
            str(index),
            _severity_text(recommendation.severity),
            _recommendation_action(recommendation),
            recommendation.rationale,
        )

    console.print()
    console.print(table)


def print_summary_footer(console: Console, report: DatasetReport) -> None:
    """
    Close with the counts a reader takes away.

    It always prints, even for a clean dataset: the same sentence carrying a
    zero is what makes the numbers of two runs comparable.
    """
    summary = report.summary
    counts = report.severity_counts

    excluded = f" {summary.excluded:,} excluded," if summary.excluded else ""
    console.print()
    console.print(
        f"[dim]{summary.failed:,} file(s) failed, {summary.unsupported:,} unsupported,"
        f"{excluded} {counts['critical']:,} critical / {counts['warning']:,} warning / "
        f"{counts['info']:,} info observation(s)[/dim]"
    )


def _recommendation_action(recommendation: Recommendation) -> str:
    """One recommendation line: the action, how many findings it covers, examples."""
    action = recommendation.action
    if recommendation.affected > 1:
        action += f" ({recommendation.affected:,} findings)"
    if recommendation.examples:
        names = ", ".join(path.name for path in recommendation.examples)
        action += f" - e.g. {names}"
    return action


def _severity_text(severity: Severity) -> Text:
    """Severity as a coloured word, so the table still reads when piped."""
    return Text(str(severity), style=SEVERITY_STYLE[severity])


def _status_sentence(report: DatasetReport) -> str:
    """One line saying what the counts mean, without adding a verdict."""
    highest = report.highest_severity
    counts = report.severity_counts
    if highest is None:
        return "no quality observations were recorded"

    return (
        f"highest severity: {highest} - "
        f"{counts['critical']:,} critical, {counts['warning']:,} warning, "
        f"{counts['info']:,} info"
    )


def _where(finding: QualityFinding) -> str:
    """The file a finding is about, or a marker for dataset level findings."""
    return finding.path.name if finding.path is not None else "dataset"


def _cap(entries, limit: int) -> tuple[list, int]:
    """Split a sequence into "listed" and "counted but summarised"."""
    listed = list(entries[:limit])
    return listed, max(0, len(entries) - limit)


def _timestamp(moment: datetime) -> str:
    """Readable local timestamp, without seconds: a report is not a log file."""
    return moment.strftime("%Y-%m-%d %H:%M %Z").strip()


# Keys must match the ``file_type`` each analyzer sets on its AnalysisResult.
# An unknown type falls back to the generic renderer, so adding an analyzer
# degrades gracefully instead of breaking the report.
_REPORT_PRINTERS.update(
    {
        "CSV": print_csv_report,
        "JSON": print_json_report,
        "Image": print_image_report,
        "NumPy": print_numpy_report,
    }
)
