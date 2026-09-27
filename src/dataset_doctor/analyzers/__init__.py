from pathlib import Path
from typing import Any, Callable

from dataset_doctor.analyzers.csv import analyze_csv
from dataset_doctor.analyzers.json import analyze_json
from dataset_doctor.analyzers.image import analyze_image
from dataset_doctor.analyzers.numpy import analyze_numpy


ANALYZERS = {
    '.csv': analyze_csv,
    '.tsv': analyze_csv,
    '.json': analyze_json,
    '.jsonl': analyze_json,
    '.png': analyze_image,
    '.jpg': analyze_image,
    '.jpeg': analyze_image,
    '.tiff': analyze_image,
    '.tif': analyze_image,
    '.bmp': analyze_image,
    '.webp': analyze_image,
    '.npy': analyze_numpy,
    '.npz': analyze_numpy,
}


def get_analyzer(extension: str):
    """Get the appropriate analyzer for a file extension."""
    return ANALYZERS.get(extension.lower())


def analyze_file(
    path: Path,
    sample_size: int = 1000,
    fallback: bool = True
):
    """Analyze a file using the appropriate analyzer.
    
    If fallback=True and the analyzer doesn't accept sample_size,
    it will retry without that parameter.
    """
    path = Path(path)
    analyzer = get_analyzer(path.suffix)
    if not analyzer:
        return None
    
    # Try with sample_size first
    try:
        result = analyzer(path, sample_size=sample_size)
        return result
    except TypeError:
        # Analyzer doesn't accept sample_size, retry without it
        if fallback:
            try:
                result = analyzer(path)
                return result
            except Exception as e:
                # Return an error result
                from dataset_doctor.models.analysis import AnalysisResult
                return AnalysisResult(
                    file_type=path.suffix.lstrip('.'),
                    details={"error": str(e), "path": str(path)}
                )
        else:
            raise


def analyze(
    path: Path,
    sample_size: int = 1000,
    fallback: bool = True
):
    """Analyze a directory of files."""
    from dataset_doctor.scanner.filesystem import scan_dataset
    from dataset_doctor.reports.console import print_analysis_report
    from dataset_doctor.commands.analyze import analyze as analyze_cmd
    
    dataset = scan_dataset(path)
    
    results = []
    for file in dataset.files:
        result = analyze_file(file.path, sample_size=sample_size, fallback=fallback)
        results.append((file, result))
    
    # Print reports
    for file, result in results:
        if result and result.details and 'error' not in result.details:
            print_analysis_report(None, file, result)
        elif result:
            # Print error info
            console = Console()
            console.print(f"\n[bold]{file.path.name}[/bold]")
            if 'error' in result.details:
                console.print(f"[red]Error: {result.details['error']}[/red]")
    
    return results


__all__ = [
    'analyze_csv',
    'analyze_json', 
    'analyze_image',
    'analyze_numpy',
    'get_analyzer',
    'analyze_file',
    'analyze',
    'ANALYZERS',
]