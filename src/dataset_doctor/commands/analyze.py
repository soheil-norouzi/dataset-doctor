"""
The ``analyze`` command: scan a dataset, analyze every file, report.

This layer only coordinates. It does not read files (scanner), compute
statistics (analyzers) or format output (reports).
"""

from pathlib import Path
from typing import Literal, Optional

import typer
from rich.console import Console

from dataset_doctor.analyzers import analyze_file
from dataset_doctor.reports.console import (
    ScanResults,
    print_analysis_report,
    print_dataset_summary,
    print_observations,
)
from dataset_doctor.reports.json import render_json_report
from dataset_doctor.scanner.filesystem import scan_dataset

console = Console()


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

    if output_format == "json":
        _write_json(dataset, results, output)
        return

    print_dataset_summary(console, dataset, results)
    for file, result in results:
        if result is not None:
            print_analysis_report(console, file, result)
    print_observations(console, results)


def _write_json(dataset, results: ScanResults, output: Optional[Path]) -> None:
    """Print the JSON report, or write it to a file when asked."""
    report = render_json_report(dataset, results)

    if output is None:
        typer.echo(report)
        return

    try:
        output.write_text(report + "\n", encoding="utf-8")
    except OSError as error:
        console.print(f"[red]Error:[/red] could not write {output}: {error}")
        raise typer.Exit(code=1) from error

    console.print(f"[green]Report written to[/green] {output}")
