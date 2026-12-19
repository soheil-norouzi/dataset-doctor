"""
JSON rendering of a dataset report, for machine consumption.

The document is deliberately flat and stable: pipelines are expected to read
``files[].analysis.details`` and ``quality.findings`` rather than parse terminal
text. Within one ``report_version`` keys are only ever added, never renamed, so a
consumer can rely on the ones it already knows.

This module serializes the report *model*; it computes nothing. The counts, the
composition order and the findings order come from ``reports/builder.py``, which
is why this document and the console report can never disagree about a dataset.
"""

import json
from typing import Any

from dataset_doctor.reports.model import DatasetReport, FileReport, Recommendation


def build_document(report: DatasetReport) -> dict[str, Any]:
    """Turn one report model into the plain dictionary that becomes the file."""
    return {
        "tool": "dataset-doctor",
        "tool_version": report.tool_version,
        "report_version": report.report_version,
        "generated_at": report.generated_at.isoformat(timespec="seconds"),
        "dataset": {
            "name": report.name,
            "path": str(report.path),
            "files": report.summary.files,
            "size_bytes": report.summary.size_bytes,
            "analyzed": report.summary.analyzed,
            "failed": report.summary.failed,
            "unsupported": report.summary.unsupported,
            # Exclusion is scope, not quality: `files + excluded` is the folder.
            "excluded": report.summary.excluded,
            "files_on_disk": report.summary.files_on_disk,
            "exclude_patterns": list(report.exclude_patterns),
            "unmatched_patterns": list(report.unmatched_patterns),
            "excluded_examples": [
                {"path": str(item.path), "pattern": item.pattern}
                for item in report.excluded_examples
            ],
            "extensions": {
                # Files without an extension are grouped under "(none)".
                row.extension: {
                    "files": row.files,
                    "size_bytes": row.size_bytes,
                }
                for row in report.composition
            },
        },
        # Provenance: which preset and/or file overrode the defaults, and the
        # values that actually produced the findings. A report must stay
        # interpretable after the profile or config file is gone.
        "thresholds": {
            "profile": report.profile,
            "source": report.thresholds_source,
            "values": dict(report.thresholds),
        },
        # Every finding - dataset level and per file - in report order. The
        # per-file lists below are a convenience subset of this one.
        "quality": report.quality.to_dict(),
        "statistics": {
            "analyzed_share_pct": report.statistics.analyzed_share_pct,
            "format_count": report.statistics.format_count,
            "category_counts": report.statistics.category_counts,
            "largest_files": [
                {"path": str(path), "size_bytes": size}
                for path, size in report.statistics.largest_files
            ],
        },
        "recommendations": [_recommendation(item) for item in report.recommendations],
        "files": [_entry(entry) for entry in report.files],
    }


def render_json_report(report: DatasetReport) -> str:
    """Render the report model as pretty printed JSON."""
    return json.dumps(build_document(report), indent=2)


def _entry(entry: FileReport) -> dict[str, Any]:
    """Describe one scanned file: what it is, what was measured, what was found."""
    return {
        "path": str(entry.file.path),
        "name": entry.name,
        "extension": entry.extension,
        "size_bytes": entry.size_bytes,
        "analysis": entry.analysis.to_dict() if entry.analysis is not None else None,
        "findings": [finding.to_dict() for finding in entry.findings],
    }


def _recommendation(recommendation: Recommendation) -> dict[str, Any]:
    """One rule based next step, with the check that triggered it."""
    return {
        "action": recommendation.action,
        "rationale": recommendation.rationale,
        "severity": str(recommendation.severity),
        "check": recommendation.check,
        "affected": recommendation.affected,
        "examples": [str(path) for path in recommendation.examples],
    }
