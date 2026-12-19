"""
The report builder: turn one run into one report.

Everything that has to be decided before rendering happens here - which files
counted as analyzed, how the composition is ordered, which statistics a reader
sees first, which next steps follow from the findings. Doing it once means the
console, the JSON document, the HTML page and the PDF cannot contradict each
other, because there is nothing left for them to compute.

The builder only reads models. It does not open files, and it does not format
anything: no colours, no HTML, no digits beyond the ones the analyzers already
produced.
"""

from dataclasses import fields
from datetime import datetime
from pathlib import Path
from typing import Callable

from dataset_doctor import __version__
from dataset_doctor.models.analysis import ScanResults
from dataset_doctor.models.dataset import DatasetInfo
from dataset_doctor.models.quality import Category, QualityReport
from dataset_doctor.quality.config import DEFAULT_THRESHOLDS, QualityThresholds
from dataset_doctor.reports.model import (
    REPORT_VERSION,
    DatasetReport,
    FileReport,
    FormatSummary,
    Recommendation,
    ReportStatistics,
    ReportSummary,
)
from dataset_doctor.reports.recommendations import recommendations_for

#: How many files the statistics block quotes as the largest ones.
MAX_LARGEST_FILES = 5

#: How many excluded paths the report quotes as examples. The count is exact;
#: the list is bounded so a folder of thousands of ignored files stays readable.
MAX_EXCLUDED_EXAMPLES = 5

#: Label used for files that have no extension at all.
NO_EXTENSION = "(none)"


class ReportBuilder:
    """
    Assembles a :class:`DatasetReport` from one scan, its analyses and its findings.

    The clock and the version are injectable, so a test can build the exact same
    report twice and compare it byte for byte - a report that changes between two
    runs of the same input would be a bug, not a feature. The recommendation
    rules are injectable for the same reason.
    """

    def __init__(
        self,
        *,
        generated_at: datetime | None = None,
        tool_version: str = __version__,
        recommender: Callable[[QualityReport], tuple[Recommendation, ...]] = recommendations_for,
        thresholds: QualityThresholds = DEFAULT_THRESHOLDS,
        thresholds_source: str | None = None,
        profile: str | None = None,
    ) -> None:
        self._generated_at = generated_at
        self._tool_version = tool_version
        self._recommender = recommender
        self._thresholds = thresholds
        self._thresholds_source = thresholds_source
        self._profile = profile

    def build(
        self,
        dataset: DatasetInfo,
        analyses: ScanResults,
        quality: QualityReport,
    ) -> DatasetReport:
        """Combine everything one run produced into the report model."""
        summary = _summary(dataset, analyses)

        return DatasetReport(
            name=_dataset_name(dataset.path),
            path=dataset.path,
            generated_at=self._generated_at or datetime.now().astimezone(),
            tool_version=self._tool_version,
            report_version=REPORT_VERSION,
            summary=summary,
            composition=_composition(dataset),
            quality=quality,
            files=_files(dataset, analyses, quality),
            recommendations=self._recommender(quality),
            statistics=_statistics(dataset, summary, quality),
            exclude_patterns=dataset.exclude_patterns,
            excluded_examples=tuple(dataset.excluded[:MAX_EXCLUDED_EXAMPLES]),
            unmatched_patterns=dataset.unmatched_patterns,
            thresholds=_threshold_values(self._thresholds),
            thresholds_source=self._thresholds_source,
            profile=self._profile,
        )


def build_report(
    dataset: DatasetInfo,
    analyses: ScanResults,
    quality: QualityReport,
    *,
    generated_at: datetime | None = None,
    tool_version: str = __version__,
    recommender: Callable[[QualityReport], tuple[Recommendation, ...]] = recommendations_for,
    thresholds: QualityThresholds = DEFAULT_THRESHOLDS,
    thresholds_source: str | None = None,
    profile: str | None = None,
) -> DatasetReport:
    """Convenience wrapper for the common case: one call, default options."""
    return ReportBuilder(
        generated_at=generated_at,
        tool_version=tool_version,
        recommender=recommender,
        thresholds=thresholds,
        thresholds_source=thresholds_source,
        profile=profile,
    ).build(dataset, analyses, quality)


def _summary(dataset: DatasetInfo, analyses: ScanResults) -> ReportSummary:
    """
    Count the files three ways: usable, failed, and not understood.

    The three counts are what make a coverage statement checkable - a reader can
    add them up and get ``files`` back, instead of taking the report's word for
    how much of the dataset it saw. ``excluded`` is kept outside that sum: the
    files a user excluded were never candidates for analysis.
    """
    analyzed = 0
    failed = 0
    unsupported = 0

    for _, result in analyses:
        if result is None:
            unsupported += 1
        elif result.ok:
            analyzed += 1
        else:
            failed += 1

    return ReportSummary(
        files=dataset.total_files,
        analyzed=analyzed,
        failed=failed,
        unsupported=unsupported,
        size_bytes=dataset.total_size,
        excluded=dataset.excluded_count,
    )


def _composition(dataset: DatasetInfo) -> tuple[FormatSummary, ...]:
    """
    The file type breakdown, most common first.

    Sorted here rather than in each renderer: the ordering is part of what the
    report says (the biggest group leads), and two renderers sorting for
    themselves is how a table and a chart start to disagree.
    """
    rows = [
        FormatSummary(extension=extension or NO_EXTENSION, files=count, size_bytes=size)
        for extension, (count, size) in dataset.format_breakdown.items()
    ]
    return tuple(sorted(rows, key=lambda row: (-row.files, row.extension)))


def _files(
    dataset: DatasetInfo, analyses: ScanResults, quality: QualityReport
) -> tuple[FileReport, ...]:
    """
    Pair every scanned file with its analysis and its findings.

    The scan order is kept: a reader comparing the report with a directory
    listing should meet the files in the same order.
    """
    by_path = {file.path: result for file, result in analyses}
    return tuple(
        FileReport(
            file=file,
            analysis=by_path.get(file.path),
            findings=quality.for_file(file.path),
        )
        for file in dataset.files
    )


def _statistics(
    dataset: DatasetInfo, summary: ReportSummary, quality: QualityReport
) -> ReportStatistics:
    """The aggregates a reader wants before the detail."""
    categories = {category.value: 0 for category in Category}
    for finding in quality.findings:
        categories[str(finding.category)] += 1

    largest = sorted(dataset.files, key=lambda file: (-file.size, str(file.path)))

    return ReportStatistics(
        severity_counts=quality.counts,
        category_counts=categories,
        analyzed_share_pct=_share_pct(summary.analyzed, summary.files),
        format_count=len(dataset.format_breakdown),
        largest_files=tuple((file.path, file.size) for file in largest[:MAX_LARGEST_FILES]),
    )


def _dataset_name(path: Path) -> str:
    """
    A human readable name for the dataset: the folder's own name.

    ``analyze .`` and ``analyze ..`` arrive without a folder component, so the
    name falls back to the resolved folder. The full path is reported separately,
    so repeating it in a heading would only add noise.
    """
    resolved = path.resolve()
    return path.name or resolved.name or str(resolved)


def _share_pct(part: int, whole: int) -> float:
    """
    Percentage of ``part`` inside ``whole``, rounded like the analyzers do.

    Local arithmetic on purpose, matching the convention in
    ``quality/checks/_helpers.py``: no layer reaches into another layer's private
    helper for four lines of maths.
    """
    if whole <= 0:
        return 0.0
    return round(part / whole * 100, 2)


def _threshold_values(thresholds: QualityThresholds) -> tuple[tuple[str, float], ...]:
    """
    The effective thresholds, in declaration order.

    A report stores the values, not only the name of the config file: a report
    shared or archived later has to stay interpretable after the file it was
    produced with is gone. Declaration order keeps two reports comparable.
    """
    return tuple(
        (field.name, getattr(thresholds, field.name)) for field in fields(QualityThresholds)
    )
