"""
Shared orchestration for commands that need one complete audit.

``analyze`` and ``document`` differ in what they emit, not in what they measure.
Keeping the scan -> analyze -> judge -> build sequence in one place means a
dataset card cannot be produced from different numbers than the report printed
next to it.

The two failures a caller has to handle are deliberate: a broken configuration
file raises :class:`ConfigError` before any file is read, and a path that cannot
be scanned raises :class:`OSError`. Both are user errors, so they travel up to
the command layer, which knows how to print them.
"""

from pathlib import Path

from dataset_doctor.analyzers import analyze_file
from dataset_doctor.models.analysis import ScanResults
from dataset_doctor.quality import DEFAULT_THRESHOLDS, evaluate, load_thresholds
from dataset_doctor.reports.builder import build_report
from dataset_doctor.reports.model import DatasetReport
from dataset_doctor.scanner.filesystem import scan_dataset


def audit_dataset(
    path: Path,
    *,
    exclude: list[str] | None = None,
    config: Path | None = None,
    label_column: str | None = None,
    sample_size: int = 1000,
) -> DatasetReport:
    """
    Measure one dataset and assemble its report.

    Configuration is loaded first: a typo in a threshold file should fail in the
    first second, not after minutes of scanning. The scan, the analyses and the
    findings are produced once, and every renderer consumes the same report.
    """
    thresholds = load_thresholds(config) if config is not None else DEFAULT_THRESHOLDS
    dataset = scan_dataset(path, exclude=exclude or [])

    results: ScanResults = [
        (file, analyze_file(file.path, sample_size=sample_size)) for file in dataset.files
    ]

    return build_report(
        dataset,
        results,
        evaluate(dataset, results, thresholds, label_column=label_column or None),
        thresholds=thresholds,
        thresholds_source=str(config) if config is not None else None,
    )
