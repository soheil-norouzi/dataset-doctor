"""
The report model: the contracts every renderer depends on.

These tests pin the behaviour the four renderers rely on - lookups, counts,
delegation and immutability - rather than any particular output format. While
these hold, console, JSON, HTML and PDF can all trust the model they are given.
"""

from dataclasses import replace
from datetime import datetime, timezone
from pathlib import Path

import pytest

from dataset_doctor.models.analysis import AnalysisResult
from dataset_doctor.models.file import FileInfo
from dataset_doctor.models.quality import Category, QualityFinding, QualityReport, Severity
from dataset_doctor.reports.model import (
    DatasetReport,
    FileReport,
    FormatSummary,
    Recommendation,
    ReportStatistics,
    ReportSummary,
)

GENERATED_AT = datetime(2026, 9, 29, 12, 0, tzinfo=timezone.utc)


def csv_analysis():
    return AnalysisResult(file_type="CSV", details={"rows": 3, "column_count": 2})


def broken_analysis():
    return AnalysisResult(file_type="Image", error="UnidentifiedImageError: cannot identify")


def dataset_file(name, size=10):
    path = Path(name)
    return FileInfo(path=path, extension=path.suffix.lower(), size=size)


def finding(message, severity=Severity.WARNING, path=None, category=Category.METADATA):
    return QualityFinding(
        message=message,
        category=category,
        severity=severity,
        check="metadata",
        path=path,
        evidence={"checked_names": ["README.md"]},
    )


def make_report(quality=None):
    """A small report model: one good file, one unsupported, one unreadable."""
    good = dataset_file("data.csv")
    broken = dataset_file("broken.png")
    notes = dataset_file("notes.txt")
    findings = (
        # A small folder with no README is an info finding, as the engine has it.
        finding("no README file found", severity=Severity.INFO),
        finding("file is empty (0 bytes)", severity=Severity.CRITICAL, path=broken.path),
    )
    return DatasetReport(
        name="dataset",
        path=Path("dataset"),
        generated_at=GENERATED_AT,
        tool_version="1.2.3",
        report_version=1,
        summary=ReportSummary(files=3, analyzed=1, failed=1, unsupported=1, size_bytes=30),
        composition=(
            FormatSummary(extension=".png", files=1, size_bytes=10),
            FormatSummary(extension=".csv", files=1, size_bytes=10),
        ),
        quality=quality or QualityReport(findings),
        files=(
            FileReport(good, csv_analysis()),
            FileReport(broken, broken_analysis(), (findings[1],)),
            FileReport(notes, None),
        ),
        recommendations=(
            Recommendation(
                action="Add a README that describes the dataset",
                rationale="the folder carries no written description",
                severity=Severity.INFO,
                check="metadata",
                affected=1,
            ),
        ),
        statistics=ReportStatistics(
            severity_counts={"critical": 1, "warning": 0, "info": 1},
            category_counts={"metadata": 1, "integrity": 1},
            analyzed_share_pct=33.33,
            format_count=3,
        ),
    )


def test_file_report_names_the_file_it_describes():
    entry = FileReport(dataset_file("data.csv", size=42), csv_analysis())

    assert entry.name == "data.csv"
    assert entry.extension == ".csv"
    assert entry.size_bytes == 42
    assert entry.file_type == "CSV"


def test_file_report_tells_unsupported_apart_from_failed():
    """'we cannot read this' and 'this is broken' are different facts."""
    failed = FileReport(dataset_file("broken.png"), broken_analysis())
    unsupported = FileReport(dataset_file("notes.txt"), None)

    assert failed.analysis_failed is True
    assert failed.is_unsupported is False
    assert unsupported.analysis_failed is False
    assert unsupported.is_unsupported is True
    assert unsupported.file_type == "unsupported"


def test_file_report_carries_only_its_own_findings():
    report = make_report()

    good, broken, _unsupported = report.files

    assert good.findings == ()
    assert [item.message for item in broken.findings] == ["file is empty (0 bytes)"]


def test_report_summary_counts_the_files_that_contributed():
    summary = ReportSummary(files=10, analyzed=6, failed=2, unsupported=2, size_bytes=99)

    assert summary.usable == 6


def test_report_reuses_the_quality_report_instead_of_copying_it():
    """One source of truth: the report must not hold a second copy of a finding."""
    quality = QualityReport((finding("no README file found", severity=Severity.INFO),))
    report = make_report(quality)

    assert report.findings == quality.findings
    assert report.has_findings is True
    assert report.dataset_findings == quality.dataset_findings
    assert len(report.dataset_findings) == 1
    assert report.severity_counts == quality.counts
    assert report.highest_severity is Severity.INFO


def test_report_severity_counts_keep_unused_severities_at_zero():
    report = make_report()

    assert report.severity_counts == {"critical": 1, "warning": 0, "info": 1}


def test_report_finds_a_file_by_path_and_reports_its_findings():
    report = make_report()

    broken = report.file_for(dataset_file("broken.png").path)

    assert broken is not None
    assert report.findings_for(broken.file.path) == broken.findings


def test_report_lookup_returns_nothing_for_a_file_it_does_not_cover():
    report = make_report()

    assert report.file_for(dataset_file("absent.csv").path) is None
    assert report.findings_for(dataset_file("absent.csv").path) == ()


def test_report_is_immutable_so_a_renderer_cannot_rewrite_it():
    """A report is a record of a run; mutating it in place would falsify that."""
    report = make_report()

    with pytest.raises(Exception):
        report.name = "something-else"


def test_report_exposes_the_statistics_it_was_built_with():
    report = make_report()

    assert report.statistics.analyzed_share_pct == 33.33
    assert report.statistics.format_count == 3
    assert report.statistics.category_counts["integrity"] == 1


def test_threshold_provenance_label_names_profile_and_config():
    report = make_report()

    assert report.thresholds_provenance == "defaults"
    assert replace(report, profile="vision").thresholds_provenance == "profile vision"
    assert replace(report, thresholds_source="thresholds.toml").thresholds_provenance == (
        "thresholds.toml"
    )
    both = replace(report, profile="vision", thresholds_source="thresholds.toml")
    assert both.thresholds_provenance == "profile vision + thresholds.toml"
