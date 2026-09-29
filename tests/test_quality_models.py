import json
from dataclasses import FrozenInstanceError
from pathlib import Path

import pytest

from dataset_doctor.models.quality import (
    SEVERITY_ORDER,
    Category,
    QualityFinding,
    QualityReport,
    Severity,
)


def finding(**overrides) -> QualityFinding:
    """A representative finding, with any field overridable."""
    defaults = {
        "message": "column 'age' is 25.0% missing (25 of 100 cells)",
        "category": Category.MISSING_DATA,
        "severity": Severity.WARNING,
        "check": "missing_values",
    }
    return QualityFinding(**{**defaults, **overrides})


def test_finding_to_dict_is_json_serializable():
    document = json.loads(
        json.dumps(finding(path=Path("data.csv"), evidence={"missing_pct": 25.0}).to_dict())
    )

    assert document == {
        "category": "missing_data",
        "severity": "warning",
        "message": "column 'age' is 25.0% missing (25 of 100 cells)",
        "check": "missing_values",
        "path": "data.csv",
        "evidence": {"missing_pct": 25.0},
    }


def test_finding_without_a_path_is_a_dataset_level_finding():
    assert finding().is_dataset_level is True
    assert finding().to_dict()["path"] is None
    assert finding(path=Path("a.csv")).is_dataset_level is False


def test_findings_are_immutable():
    with pytest.raises(FrozenInstanceError):
        finding().message = "changed"


def test_an_empty_report_is_not_a_failure():
    report = QualityReport()

    assert report.has_findings is False
    assert report.highest_severity is None
    assert report.counts == {"info": 0, "warning": 0, "critical": 0}
    assert report.dataset_findings == ()
    assert report.file_findings == ()
    assert report.meets(Severity.INFO) is False


def test_report_counts_every_severity():
    report = QualityReport(
        (
            finding(severity=Severity.CRITICAL),
            finding(severity=Severity.WARNING),
            finding(severity=Severity.WARNING),
            finding(severity=Severity.INFO),
        )
    )

    assert report.counts == {"critical": 1, "warning": 2, "info": 1}
    assert report.highest_severity is Severity.CRITICAL


def test_report_meets_a_threshold_inclusively():
    report = QualityReport((finding(severity=Severity.WARNING),))

    assert report.meets(Severity.INFO) is True
    assert report.meets(Severity.WARNING) is True
    assert report.meets(Severity.CRITICAL) is False


def test_info_findings_do_not_meet_a_warning_gate():
    report = QualityReport((finding(severity=Severity.INFO),))

    assert report.meets(Severity.INFO) is True
    assert report.meets(Severity.WARNING) is False


def test_report_groups_findings_per_file():
    first = Path("a.csv")
    second = Path("b.csv")
    on_file = finding(path=first)
    on_dataset = finding(message="no README file found")
    also_first = finding(message="duplicate rows", path=first)
    report = QualityReport((on_file, on_dataset, also_first))

    assert report.for_file(first) == (on_file, also_first)
    assert report.for_file(second) == ()
    assert report.dataset_findings == (on_dataset,)
    assert report.file_findings == (on_file, also_first)
    assert set(report.by_file) == {first}


def test_report_to_dict_is_json_serializable():
    document = json.loads(json.dumps(QualityReport((finding(path=Path("a.csv")),)).to_dict()))

    assert document["counts"] == {"info": 0, "warning": 1, "critical": 0}
    assert document["highest_severity"] == "warning"
    assert document["findings"][0]["path"] == "a.csv"


def test_empty_report_to_dict_has_no_highest_severity():
    assert QualityReport().to_dict()["highest_severity"] is None


def test_severity_order_ranks_critical_first():
    assert SEVERITY_ORDER[Severity.CRITICAL] < SEVERITY_ORDER[Severity.WARNING]
    assert SEVERITY_ORDER[Severity.WARNING] < SEVERITY_ORDER[Severity.INFO]
