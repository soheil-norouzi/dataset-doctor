from pathlib import Path
from rich.console import Console
from rich.table import Table
from rich.panel import Panel
from rich import box

from dataset_doctor.scanner.filesystem import scan_dataset
from dataset_doctor.analyzers import get_analyzer, analyze_file
from dataset_doctor.reports.console import print_analysis_report

console = Console()


def analyze(
    path: Path,
    sample_size: int = 1000,
    output: str = None,
    format: str = "console",
):
    """
    Analyze a dataset directory with data quality reports.
    """
    dataset = scan_dataset(path)

    console.print(
        Panel.fit(
            f"[bold cyan]Dataset Doctor[/bold cyan] - Data Quality Analysis",
            subtitle=f"[dim]{dataset.path}[/dim]",
        )
    )

    console.print(f"\n[bold]Dataset Summary[/bold]")
    console.print(f"  Location: {dataset.path}")
    console.print(f"  Files: {dataset.total_files}")
    console.print(f"  Total Size: {dataset.total_size / (1024*1024):.2f} MB")

    # Analyze each file with appropriate analyzer
    results = []
    for file in dataset.files:
        analyzer = get_analyzer(file.extension)
        if analyzer:
            # Only pass sample_size if the analyzer supports it
            # Most analyzers accept it, but we handle it gracefully
            try:
                result = analyze_file(file.path, sample_size=sample_size)
                results.append((file, result))
            except TypeError:
                # analyzer doesn't accept sample_size, try without it
                try:
                    result = analyze_file(file.path)
                    results.append((file, result))
                except Exception as e:
                    console.print(f"    [red]Error analyzing {file.path.name}: {e}[/red]")
                    results.append((file, None))
        else:
            console.print(f"  [yellow]No analyzer[/yellow] for {file.path.name}")

    # Print detailed reports
    for file, result in results:
        if result:
            print_analysis_report(console, file, result)

    # Export to requested format
    if output:
        console.print(f"\n[yellow]Export to {output} not yet implemented[/yellow]")