"""
JSON rendering of a dataset report, for machine consumption.

The document is deliberately flat and stable: pipelines are expected to read
``files[].analysis.details`` and ``quality.findings`` rather than parse terminal
text. Within one ``report_version`` keys are only ever added, never renamed, so a
consumer can rely on the ones it already knows.
"""

import json
from typing import Any

from dataset_doctor import __version__
from dataset_doctor.models.analysis import AnalysisResult, ScanResults
from dataset_doctor.models.dataset import DatasetInfo
from dataset_doctor.models.file import FileInfo
from dataset_doctor.models.quality import QualityFinding, QualityReport

#: Bumped whenever the document layout changes in a breaking way.
REPORT_VERSION = 1


def build_report(
    dataset: DatasetInfo, results: ScanResults, quality: QualityReport
) -> dict[str, Any]:
    """Turn a scan, its analyses and the quality report into one document."""
    return {
        "tool": "dataset-doctor",
        "tool_version": __version__,
        "report_version": REPORT_VERSION,
        "dataset": {
            "path": str(dataset.path),
            "files": dataset.total_files,
            "size_bytes": dataset.total_size,
            "extensions": {
                # Files without an extension are grouped under "(none)".
                extension or "(none)": {
                    "files": count,
                    "size_bytes": size,
                }
                for extension, (count, size) in dataset.format_breakdown.items()
            },
        },
        # Every finding - dataset level and per file - in report order. The
        # per-file lists below are a convenience subset of this one.
        "quality": quality.to_dict(),
        "files": [_entry(file, result, quality.for_file(file.path)) for file, result in results],
    }


def render_json_report(dataset: DatasetInfo, results: ScanResults, quality: QualityReport) -> str:
    """Render the report as pretty printed JSON."""
    return json.dumps(build_report(dataset, results, quality), indent=2)


def _entry(
    file: FileInfo, result: AnalysisResult | None, findings: tuple[QualityFinding, ...]
) -> dict[str, Any]:
    """Describe one scanned file: what it is, what was measured, what was found."""
    return {
        "path": str(file.path),
        "name": file.path.name,
        "extension": file.extension,
        "size_bytes": file.size,
        "analysis": result.to_dict() if result is not None else None,
        "findings": [finding.to_dict() for finding in findings],
    }
