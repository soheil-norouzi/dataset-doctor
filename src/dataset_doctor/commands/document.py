"""
The ``document`` command: write a Markdown dataset card.

``analyze`` answers "is anything wrong?"; ``document`` answers "what is in this
dataset, and what should a reader know about it?" The two commands share the
same pipeline (:mod:`dataset_doctor.commands._audit`), so the card cannot
disagree with the audit of the same run.

The output is a starting point meant to be edited and committed next to the
data. It is never written over an existing file unless the user asks for it: a
generated card should not silently replace a hand-written README.
"""

from pathlib import Path
from typing import Optional

import typer
from rich.console import Console

from dataset_doctor.commands._audit import audit_dataset
from dataset_doctor.quality import ConfigError
from dataset_doctor.reports.markdown import render_markdown_report

console = Console()


def document(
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
    profile: Optional[str] = typer.Option(
        None,
        "--profile",
        help=(
            "Threshold preset for a domain: general, vision, tabular, neuroscience. "
            "A --config file overrides the preset; unknown names are rejected."
        ),
    ),
    config: Optional[Path] = typer.Option(
        None,
        "--config",
        "-c",
        help=(
            "TOML file with a 'thresholds' table overriding the profile's quality limits. "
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
    title: Optional[str] = typer.Option(
        None,
        "--title",
        help="Card heading; defaults to the dataset name.",
    ),
    output: Optional[Path] = typer.Option(
        None,
        "--output",
        "-o",
        help="Write the card to this Markdown file instead of printing it.",
    ),
    force: bool = typer.Option(
        False,
        "--force",
        help="Overwrite --output if it already exists.",
    ),
) -> None:
    """
    Generate a Markdown dataset card from measured contents.
    """
    if output is not None and output.exists() and not force:
        console.print(f"[red]Error:[/red] {output} already exists; pass --force to overwrite it.")
        raise typer.Exit(code=1)

    try:
        report = audit_dataset(
            path,
            exclude=exclude,
            profile=profile,
            config=config,
            label_column=label_column,
            sample_size=sample_size,
        )
    except ConfigError as error:
        console.print(f"[red]Error:[/red] {error}")
        raise typer.Exit(code=1) from error
    except OSError as error:
        console.print(f"[red]Error:[/red] {error}")
        raise typer.Exit(code=1) from error

    card = render_markdown_report(report, title=title)
    if output is None:
        # The card already ends with a newline; a second one would add a blank
        # line to every redirect.
        typer.echo(card, nl=False)
        return

    try:
        output.write_text(card, encoding="utf-8")
    except OSError as error:
        console.print(f"[red]Error:[/red] could not write {output}: {error}")
        raise typer.Exit(code=1) from error

    console.print(f"[green]Dataset card written to[/green] {output}")
