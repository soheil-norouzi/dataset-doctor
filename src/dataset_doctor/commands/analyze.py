from pathlib import Path

from rich.console import Console


console = Console()


def analyze(
    path: Path
):
    """
    Analyze a dataset directory.
    """

    console.print(
        f"Analyzing dataset: {path}"
    )