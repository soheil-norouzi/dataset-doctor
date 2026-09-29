from dataset_doctor.models.quality import Category, Severity
from dataset_doctor.quality.checks.coverage import CoverageCheck
from dataset_doctor.quality.config import QualityThresholds


def check(thresholds=None):
    return CoverageCheck(thresholds or QualityThresholds())


def dataset_of(analysis, analyzable, unsupported, extension="edf"):
    """A dataset with ``analyzable`` readable files and ``unsupported`` others."""
    pairs = [analysis.pair(f"data{index}.csv", details={"rows": 1}) for index in range(analyzable)]
    pairs += [analysis.unsupported(f"file{index}.{extension}") for index in range(unsupported)]
    return analysis.dataset(*pairs), pairs


def test_an_empty_dataset_is_critical(analysis):
    dataset = analysis.dataset()

    (finding,) = check().run(dataset, [])

    assert finding.severity is Severity.CRITICAL
    assert finding.category is Category.COVERAGE
    assert finding.check == "coverage"
    assert finding.message == "dataset contains no files"
    assert finding.path is None


def test_a_small_dataset_is_not_judged_on_coverage(analysis):
    dataset, pairs = dataset_of(analysis, analyzable=1, unsupported=2)

    assert check().run(dataset, pairs) == []


def test_low_coverage_is_reported_with_the_unsupported_extensions(analysis):
    dataset, pairs = dataset_of(analysis, analyzable=2, unsupported=8)

    (finding,) = check().run(dataset, pairs)

    assert finding.severity is Severity.WARNING
    assert finding.message == (
        "only 2 of 10 files (20.0%) could be analyzed, so this report covers part of the dataset"
    )
    assert finding.evidence == {
        "analyzable_files": 2,
        "files": 10,
        "share_pct": 20.0,
        "unsupported_extensions": [".edf"],
        "threshold_pct": 50.0,
    }


def test_partial_coverage_above_the_threshold_is_not_reported(analysis):
    dataset, pairs = dataset_of(analysis, analyzable=8, unsupported=2)

    assert check().run(dataset, pairs) == []


def test_full_coverage_is_confirmed(analysis):
    dataset, pairs = dataset_of(analysis, analyzable=10, unsupported=0)

    (finding,) = check().run(dataset, pairs)

    assert finding.severity is Severity.INFO
    assert finding.message == "all 10 files could be analyzed"
    assert finding.evidence == {"files": 10}


def test_the_coverage_threshold_is_configurable(analysis):
    dataset, pairs = dataset_of(analysis, analyzable=8, unsupported=2)

    (finding,) = check(QualityThresholds(min_analyzable_share=0.9)).run(dataset, pairs)

    assert finding.message.startswith("only 8 of 10 files (80.0%)")
    assert finding.evidence["threshold_pct"] == 90.0


def test_the_dataset_size_threshold_is_configurable(analysis):
    dataset, pairs = dataset_of(analysis, analyzable=1, unsupported=1)

    # A two-file folder is left alone by default...
    assert check().run(dataset, pairs) == []

    # ...but once small datasets are in scope, 50% coverage is below 90%.
    findings = check(QualityThresholds(coverage_min_files=1, min_analyzable_share=0.9)).run(
        dataset, pairs
    )
    assert findings[0].message.startswith("only 1 of 2 files (50.0%)")
