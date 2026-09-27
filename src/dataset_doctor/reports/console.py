"""
Rich console rendering of the dataset summary and the per-file reports.

This module only formats: it receives models and results, and never reads a
file or computes a statistic itself.
"""

from typing import Callable

import humanize
from rich import box
from rich.console import Console
from rich.panel import Panel
from rich.table import Table

from dataset_doctor.models.analysis import AnalysisResult
from dataset_doctor.models.dataset import DatasetInfo
from dataset_doctor.models.file import FileInfo

#: Label used for files that have no extension at all.
NO_EXTENSION = "(none)"

#: A pair of "what was scanned" and "what came out of it".
ScanResults = list[tuple[FileInfo, AnalysisResult | None]]

#: file_type -> dedicated renderer, filled in at the end of the module so that
#: the functions can be referenced after they are defined.
_REPORT_PRINTERS: dict[str, Callable[[Console, dict], None]] = {}


def print_dataset_summary(console: Console, dataset: DatasetInfo, results: ScanResults) -> None:
    """Print the dataset panel: location, size, composition and coverage."""
    analyzed = [result for _, result in results if result is not None]
    failed = [result for result in analyzed if not result.ok]
    unsupported = [file for file, result in results if result is None]

    console.print(
        Panel.fit(
            "[bold cyan]Dataset Doctor[/bold cyan] - data quality analysis",
            subtitle=f"[dim]{dataset.path}[/dim]",
        )
    )

    summary = Table(box=box.ROUNDED, show_header=False)
    summary.add_column("Metric", style="cyan")
    summary.add_column("Value", style="green")
    summary.add_row("Location", str(dataset.path))
    summary.add_row("Files", f"{dataset.total_files:,}")
    summary.add_row("Total size", humanize.naturalsize(dataset.total_size, binary=True))
    summary.add_row(
        "Analyzed", f"{len(analyzed) - len(failed):,} of {dataset.total_files:,} file(s)"
    )
    if unsupported:
        summary.add_row("Unsupported", f"[yellow]{len(unsupported):,}[/yellow]")
    if failed:
        summary.add_row("Failed", f"[red]{len(failed):,}[/red]")
    console.print(summary)

    if not dataset.files:
        return

    composition = Table(title="Composition", box=box.ROUNDED)
    composition.add_column("Extension", style="cyan")
    composition.add_column("Files", justify="right", style="green")
    composition.add_column("Size", justify="right", style="green")
    for extension, count, size in format_rows(dataset):
        composition.add_row(extension, f"{count:,}", humanize.naturalsize(size, binary=True))
    console.print(composition)


def format_rows(dataset: DatasetInfo) -> list[tuple[str, int, int]]:
    """Format breakdown as (extension, files, bytes), most common first."""
    rows = [
        (extension or NO_EXTENSION, count, size)
        for extension, (count, size) in dataset.format_breakdown.items()
    ]
    return sorted(rows, key=lambda row: (-row[1], row[0]))


def print_analysis_report(console: Console, file_info: FileInfo, result: AnalysisResult) -> None:
    """Print the report of a single file, dispatching on the detected type."""
    console.print()
    console.rule(f"[bold]{file_info.path.name}[/bold] ({result.file_type})", align="left")

    if not result.ok:
        console.print(f"[red]Error:[/red] {result.error}")
        return

    printer = _REPORT_PRINTERS.get(result.file_type, print_generic_report)
    printer(console, result.details)

    for warning in result.warnings:
        console.print(f"  [yellow]warning[/yellow] {warning}")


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


def print_observations(console: Console, results: ScanResults) -> None:
    """
    Collect every failure and warning into one closing section.

    Observations are statements about the data, not verdicts: Dataset Doctor
    reports what it found, it does not decide whether a dataset is "good".
    """
    failures = [(file, result) for file, result in results if result is not None and not result.ok]
    flagged = [
        (file, result)
        for file, result in results
        if result is not None and result.ok and result.warnings
    ]
    if not failures and not flagged:
        return

    console.print()
    console.rule("[bold]Observations[/bold]", align="left")
    for file, result in failures:
        console.print(f"[red]failed[/red]  {file.path.name}: {result.error}")
    for file, result in flagged:
        for warning in result.warnings:
            console.print(f"[yellow]note[/yellow]  {file.path.name}: {warning}")

    note_count = sum(len(result.warnings) for _, result in flagged)
    console.print(
        f"\n[dim]{len(failures)} file(s) failed, {note_count} observation(s) raised[/dim]"
    )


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
