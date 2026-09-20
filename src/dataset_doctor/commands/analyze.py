from pathlib import Path
from rich.console import Console
from dataset_doctor.scanner.filesystem import scan_dataset

console = Console()


def analyze(
    path: Path
):
    """
    Analyze a dataset directory.
    """
    dataset = scan_dataset(path)

    console.print(
        f"Dataset Analysis"
    )

    console.print(
        f"Location: {dataset.path}")

    console.print(
        f"Files: {dataset.total_files}"
    )

    console.print(
        f"Size: {dataset.total_size} bytes"
    )