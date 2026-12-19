"""
Shared orchestration for commands that need one complete audit.

``analyze`` and ``document`` differ in what they emit, not in what they measure.
Keeping the scan -> analyze -> judge -> build sequence in one place means a
dataset card cannot be produced from different numbers than the report printed
next to it.

The failures a caller has to handle are deliberate: an unknown profile or a
broken configuration file raises :class:`ConfigError` before any file is read,
and a path that cannot be scanned raises :class:`OSError`. Both are user errors,
so they travel up to the command layer, which knows how to print them.
"""

from pathlib import Path

from dataset_doctor.analyzers import analyze_file
from dataset_doctor.models.analysis import ScanResults
from dataset_doctor.quality import evaluate, resolve_thresholds
from dataset_doctor.reports.builder import build_report
from dataset_doctor.reports.model import DatasetReport
from dataset_doctor.scanner.filesystem import scan_dataset


def audit_dataset(
    path: Path,
    *,
    exclude: list[str] | None = None,
    profile: str | None = None,
    config: Path | None = None,
    label_column: str | None = None,
    sample_size: int = 1000,
) -> DatasetReport:
    """
    Measure one dataset and assemble its report.

    Configuration (profile and threshold file) is loaded first: a typo in a
    profile name or threshold file should fail in the first second, not after
    minutes of scanning. A config file overrides the chosen profile, which
    overrides the defaults. The scan, the analyses and the findings are
    produced once, and every renderer consumes the same report.
    """
    thresholds, profile_name, thresholds_source = resolve_thresholds(profile=profile, config=config)
    dataset = scan_dataset(path, exclude=exclude or [])

    results: ScanResults = [
        (file, analyze_file(file.path, sample_size=sample_size)) for file in dataset.files
    ]

    return build_report(
        dataset,
        results,
        evaluate(dataset, results, thresholds, label_column=label_column or None),
        thresholds=thresholds,
        thresholds_source=thresholds_source,
        profile=profile_name,
    )
