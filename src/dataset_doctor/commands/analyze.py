"""
The ``analyze`` command: scan a dataset, measure every file, report.

This layer only coordinates. It does not read files (scanner), compute
statistics (analyzers), decide what matters (quality checks) or format output
(reports).
"""

from pathlib import Path
from typing import Literal, Optional

import typer
from rich.console import Console

from dataset_doctor.analyzers import analyze_file
from dataset_doctor.models.analysis import ScanResults
from dataset_doctor.models.quality import Severity
from dataset_doctor.quality import DEFAULT_THRESHOLDS, ConfigError, evaluate, load_thresholds
from dataset_doctor.reports.builder import build_report
from dataset_doctor.reports.console import print_report
from dataset_doctor.reports.html import render_html_report
from dataset_doctor.reports.json import render_json_report
from dataset_doctor.reports.model import DatasetReport
from dataset_doctor.reports.pdf import render_pdf_report
from dataset_doctor.scanner.filesystem import scan_dataset

console = Console()

#: ``--fail-on`` value -> the severity a report has to reach to change the exit code.
FAIL_ON_SEVERITY: dict[str, Severity] = {
    "warning": Severity.WARNING,
    "critical": Severity.CRITICAL,
}


def analyze(
    path: Path = typer.Argument(..., help="Directory containing the dataset."),
    exclude: Optional[list[str]] = typer.Option(
        None,
        "--exclude",
        "-x",
        help=(
            "Glob of files to leave out; repeat for several patterns. Matched against the "
            "path relative to the dataset: '*' stays inside one folder, '**' crosses "
            "folders, and a pattern without '/' also matches any file or folder name."
        ),
    ),
    config: Optional[Path] = typer.Option(
        None,
        "--config",
        "-c",
        help=(
            "TOML file with a 'thresholds' table overriding the default quality limits. "
            "Unknown keys are rejected so a typo cannot be ignored."
        ),
    ),
    label_column: Optional[str] = typer.Option(
        None,
        "--label-column",
        help=(
            "Column (CSV) or field (JSON) holding class labels. Reports the class "
            "distribution of every analyzed file that contains it."
        ),
    ),
    sample_size: int = typer.Option(
        1000,
        "--sample-size",
        help="Rows/values inspected per file (0 = analyze everything).",
    ),
    output_format: Literal["console", "json", "html", "pdf"] = typer.Option(
        "console",
        "--format",
        "-f",
        help="Report format: console, JSON, a self-contained HTML page, or a printable PDF.",
    ),
    output: Optional[Path] = typer.Option(
        None,
        "--output",
        help="Write the report to this file instead of printing it.",
    ),
    fail_on: Literal["none", "warning", "critical"] = typer.Option(
        "none",
        "--fail-on",
        help="Exit with status 1 when findings reach this severity (for CI).",
    ),
) -> None:
    """
    Analyze a dataset directory and report on its data quality.
    """
    # Configuration is read before the dataset: a broken config should stop the
    # run immediately, not after minutes of scanning and analyzing.
    try:
        thresholds = load_thresholds(config) if config is not None else DEFAULT_THRESHOLDS
    except ConfigError as error:
        console.print(f"[red]Error:[/red] {error}")
        raise typer.Exit(code=1) from error

    try:
        dataset = scan_dataset(path, exclude=exclude or [])
    except OSError as error:
        # Only a bad path is fatal. Unreadable files *inside* the dataset are
        # reported as part of the report, so the scan keeps going.
        console.print(f"[red]Error:[/red] {error}")
        raise typer.Exit(code=1) from error

    # Analyzed once, judged once, and assembled into one report that is then
    # handed to whichever renderer was requested: the console and the file
    # outputs can never disagree about the numbers.
    results: ScanResults = [
        (file, analyze_file(file.path, sample_size=sample_size)) for file in dataset.files
    ]

    # The quality engine never raises: a failing check arrives as a finding, so
    # one broken check cannot cost the user the rest of the report.
    report = build_report(
        dataset,
        results,
        evaluate(dataset, results, thresholds, label_column=label_column or None),
        thresholds=thresholds,
        thresholds_source=str(config) if config is not None else None,
    )

    if output_format == "console":
        print_report(console, report)
    elif output_format == "json":
        _emit(render_json_report(report) + "\n", output)
    elif output_format == "html":
        _emit(render_html_report(report), output)
    else:
        _emit_bytes(render_pdf_report(report), output)

    _fail_if_requested(report, fail_on)


def _emit(document: str, output: Optional[Path]) -> None:
    """
    Print a rendered report, or write it to a file when asked.

    Shared by every file format so they all behave the same way on screen, on
    disk, and when the destination cannot be written.
    """
    if output is None:
        typer.echo(document)
        return

    try:
        output.write_text(document, encoding="utf-8")
    except OSError as error:
        console.print(f"[red]Error:[/red] could not write {output}: {error}")
        raise typer.Exit(code=1) from error

    console.print(f"[green]Report written to[/green] {output}")


def _emit_bytes(document: bytes, output: Optional[Path]) -> None:
    """
    Write a binary report (PDF) to a file, or refuse to print it on screen.

    PDF bytes on stdout would corrupt a terminal and a pipe alike, so the
    command requires ``--output`` instead of guessing.
    """
    if output is None:
        console.print("[red]Error:[/red] --format pdf requires --output PATH")
        raise typer.Exit(code=1)

    try:
        output.write_bytes(document)
    except OSError as error:
        console.print(f"[red]Error:[/red] could not write {output}: {error}")
        raise typer.Exit(code=1) from error

    console.print(f"[green]Report written to[/green] {output}")


def _fail_if_requested(report: DatasetReport, fail_on: str) -> None:
    """
    Turn a severity threshold into an exit code for CI use.

    Silent on purpose: the findings that caused it are already in the report, so
    a build log shows the reason without a second message repeating the count.
    """
    severity = FAIL_ON_SEVERITY.get(fail_on)
    if severity is not None and report.quality.meets(severity):
        raise typer.Exit(code=1)
