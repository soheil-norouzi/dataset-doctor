from dataset_doctor.models.quality import Category, Severity
from dataset_doctor.quality.checks.duplicates import DuplicateRecordsCheck
from dataset_doctor.quality.config import QualityThresholds


def check(thresholds=None):
    return DuplicateRecordsCheck(thresholds or QualityThresholds())


def tabular(analysis, duplicates, rows=100, truncated=False, name="data.csv"):
    """A tabular analysis carrying only what the duplicates check reads."""
    return analysis.pair(
        name,
        details={
            "rows": rows,
            "duplicate_rows": duplicates,
            "duplicate_pct": round(duplicates / rows * 100, 2),
            "truncated": truncated,
        },
    )


def test_no_duplicates_means_no_finding(analysis):
    pairs = [tabular(analysis, 0)]

    assert check().run(analysis.dataset(*pairs), pairs) == []


def test_duplicates_below_the_threshold_are_not_reported(analysis):
    pairs = [tabular(analysis, 2)]

    assert check().run(analysis.dataset(*pairs), pairs) == []


def test_duplicates_above_the_warning_threshold_are_reported(analysis):
    pairs = [tabular(analysis, 10)]

    (finding,) = check().run(analysis.dataset(*pairs), pairs)

    assert finding.severity is Severity.WARNING
    assert finding.category is Category.DUPLICATES
    assert finding.message == "10 duplicate rows (10.0% of the analyzed rows)"
    assert finding.path == pairs[0][0].path
    assert finding.evidence == {
        "duplicate_rows": 10,
        "duplicate_pct": 10.0,
        "rows": 100,
        "truncated": False,
        "threshold_pct": 5.0,
    }


def test_duplicates_above_the_critical_threshold_are_critical(analysis):
    pairs = [tabular(analysis, 25)]

    (finding,) = check().run(analysis.dataset(*pairs), pairs)

    assert finding.severity is Severity.CRITICAL
    assert finding.evidence["threshold_pct"] == 20.0


def test_a_sampled_file_says_the_count_is_within_the_sample(analysis):
    pairs = [tabular(analysis, 10, truncated=True)]

    (finding,) = check().run(analysis.dataset(*pairs), pairs)

    assert finding.message == (
        "10 duplicate rows (10.0% of the analyzed rows within the analyzed sample)"
    )
    assert finding.evidence["truncated"] is True


def test_files_without_duplicate_metrics_are_ignored(analysis):
    pairs = [analysis.pair("image.png", file_type="Image", details={"width": 8})]

    assert check().run(analysis.dataset(*pairs), pairs) == []


def test_a_failed_analysis_is_ignored(analysis):
    pairs = [analysis.failed("broken.csv", file_type="CSV")]

    assert check().run(analysis.dataset(*pairs), pairs) == []


def test_the_threshold_is_configurable(analysis):
    pairs = [tabular(analysis, 2)]
    dataset = analysis.dataset(*pairs)

    assert check().run(dataset, pairs) == []
    assert len(check(QualityThresholds(duplicate_pct_warning=1.0)).run(dataset, pairs)) == 1
