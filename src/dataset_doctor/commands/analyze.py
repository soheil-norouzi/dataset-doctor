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
from dataset_doctor.models.dataset import DatasetInfo
from dataset_doctor.models.quality import QualityReport, Severity
from dataset_doctor.quality import evaluate
from dataset_doctor.reports.console import (
    print_analysis_report,
    print_dataset_summary,
    print_summary_footer,
)
from dataset_doctor.reports.json import render_json_report
from dataset_doctor.scanner.filesystem import scan_dataset

console = Console()

#: ``--fail-on`` value -> the severity a report has to reach to change the exit code.
FAIL_ON_SEVERITY: dict[str, Severity] = {
    "warning": Severity.WARNING,
    "critical": Severity.CRITICAL,
}


def analyze(
    path: Path = typer.Argument(..., help="Directory containing the dataset."),
    sample_size: int = typer.Option(
        1000,
        "--sample-size",
        help="Rows/values inspected per file (0 = analyze everything).",
    ),
    output_format: Literal["console", "json"] = typer.Option(
        "console",
        "--format",
        help="Report format: human readable console output, or JSON.",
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
    try:
        dataset = scan_dataset(path)
    except OSError as error:
        # Only a bad path is fatal. Unreadable files *inside* the dataset are
        # reported as part of the report, so the scan keeps going.
        console.print(f"[red]Error:[/red] {error}")
        raise typer.Exit(code=1) from error

    # Analyzed once and then handed to whichever renderer was requested, so the
    # console and the JSON report can never disagree about the numbers.
    results: ScanResults = [
        (file, analyze_file(file.path, sample_size=sample_size)) for file in dataset.files
    ]

    # The quality engine never raises: a failing check arrives as a finding, so
    # one broken check cannot cost the user the rest of the report.
    quality = evaluate(dataset, results)

    if output_format == "json":
        _write_json(dataset, results, quality, output)
    else:
        print_dataset_summary(console, dataset, results, quality)
        for file, result in results:
            if result is not None:
                print_analysis_report(console, file, result, quality.for_file(file.path))
        print_summary_footer(console, results, quality)

    _fail_if_requested(quality, fail_on)


def _write_json(
    dataset: DatasetInfo,
    results: ScanResults,
    quality: QualityReport,
    output: Optional[Path],
) -> None:
    """Print the JSON report, or write it to a file when asked."""
    report = render_json_report(dataset, results, quality)

    if output is None:
        typer.echo(report)
        return

    try:
        output.write_text(report + "\n", encoding="utf-8")
    except OSError as error:
        console.print(f"[red]Error:[/red] could not write {output}: {error}")
        raise typer.Exit(code=1) from error

    console.print(f"[green]Report written to[/green] {output}")


def _fail_if_requested(quality: QualityReport, fail_on: str) -> None:
    """
    Turn a severity threshold into an exit code for CI use.

    Silent on purpose: the findings that caused it are already in the report, so
    a build log shows the reason without a second message repeating the count.
    """
    severity = FAIL_ON_SEVERITY.get(fail_on)
    if severity is not None and quality.meets(severity):
        raise typer.Exit(code=1)
