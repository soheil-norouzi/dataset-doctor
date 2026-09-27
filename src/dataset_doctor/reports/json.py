"""
JSON rendering of a dataset report, for machine consumption.

The shape of the document is deliberately flat and stable: pipelines are
expected to read ``files[].analysis.details`` rather than parse terminal text.
"""

import json
from typing import Any

from dataset_doctor import __version__
from dataset_doctor.models.analysis import AnalysisResult
from dataset_doctor.models.dataset import DatasetInfo
from dataset_doctor.models.file import FileInfo

#: Bumped whenever the document layout changes in a breaking way.
REPORT_VERSION = 1

ScanResults = list[tuple[FileInfo, AnalysisResult | None]]


def build_report(dataset: DatasetInfo, results: ScanResults) -> dict[str, Any]:
    """Turn a scan plus its analysis results into a serializable document."""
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
        "files": [_entry(file, result) for file, result in results],
    }


def render_json_report(dataset: DatasetInfo, results: ScanResults) -> str:
    """Render the report as pretty printed JSON."""
    return json.dumps(build_report(dataset, results), indent=2)


def _entry(file: FileInfo, result: AnalysisResult | None) -> dict[str, Any]:
    """Describe one scanned file and what the analyzers made of it."""
    return {
        "path": str(file.path),
        "name": file.path.name,
        "extension": file.extension,
        "size_bytes": file.size,
        "analysis": result.to_dict() if result is not None else None,
    }
