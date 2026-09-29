from dataset_doctor.models.quality import Category, Severity
from dataset_doctor.quality.checks.missing_values import MissingValuesCheck
from dataset_doctor.quality.config import QualityThresholds


def check(thresholds=None):
    return MissingValuesCheck(thresholds or QualityThresholds())


def stat(missing, values):
    """One column/field entry, shaped exactly as series_stats() produces it."""
    total = missing + values
    return {
        "dtype": "float64",
        "values": values,
        "missing": missing,
        "missing_pct": round(missing / total * 100, 2) if total else 0.0,
        "unique": values,
    }


def csv_of(analysis, name, stats):
    return analysis.pair(name, details={"column_stats": stats})


def test_missing_below_the_threshold_is_not_reported(analysis):
    pairs = [csv_of(analysis, "data.csv", {"age": stat(1, 99)})]

    assert check().run(analysis.dataset(*pairs), pairs) == []


def test_a_column_above_the_warning_threshold_is_reported(analysis):
    pairs = [csv_of(analysis, "data.csv", {"age": stat(25, 75)})]

    (finding,) = check().run(analysis.dataset(*pairs), pairs)

    assert finding.severity is Severity.WARNING
    assert finding.category is Category.MISSING_DATA
    assert finding.check == "missing_values"
    assert finding.message == "column 'age' is 25.0% missing (25 of 100 cells)"
    assert finding.path == pairs[0][0].path
    assert finding.evidence == {
        "kind": "column",
        "name": "age",
        "missing_values": 25,
        "values": 100,
        "missing_pct": 25.0,
        "threshold_pct": 10.0,
    }


def test_a_column_above_the_critical_threshold_is_critical(analysis):
    pairs = [csv_of(analysis, "data.csv", {"salary": stat(60, 40)})]

    (finding,) = check().run(analysis.dataset(*pairs), pairs)

    assert finding.severity is Severity.CRITICAL
    assert finding.evidence["threshold_pct"] == 50.0


def test_a_completely_empty_column_is_critical(analysis):
    pairs = [csv_of(analysis, "data.csv", {"b": stat(2, 0)})]

    (finding,) = check().run(analysis.dataset(*pairs), pairs)

    assert finding.message == "column 'b' is 100.0% missing (2 of 2 cells)"
    assert finding.severity is Severity.CRITICAL


def test_every_affected_column_is_reported_worst_first(analysis):
    pairs = [csv_of(analysis, "data.csv", {"age": stat(25, 75), "salary": stat(60, 40)})]

    findings = check().run(analysis.dataset(*pairs), pairs)

    assert [finding.evidence["name"] for finding in findings] == ["salary", "age"]


def test_many_affected_columns_are_summarised(analysis):
    stats = {f"c{index}": stat(20, 80) for index in range(8)}
    pairs = [csv_of(analysis, "wide.csv", stats)]

    findings = check(QualityThresholds(max_missing_columns=2)).run(analysis.dataset(*pairs), pairs)

    assert len(findings) == 3
    assert findings[-1].message == (
        "6 further column(s) are at or above 10.0% missing (worst: 'c0' at 20.0%)"
    )
    assert findings[-1].evidence["above_threshold"] == 8
    assert findings[-1].evidence["listed"] == 2


def test_the_threshold_is_configurable(analysis):
    pairs = [csv_of(analysis, "data.csv", {"age": stat(5, 95)})]
    dataset = analysis.dataset(*pairs)

    assert check().run(dataset, pairs) == []

    (finding,) = check(QualityThresholds(missing_pct_warning=1.0)).run(dataset, pairs)
    assert finding.message == "column 'age' is 5.0% missing (5 of 100 cells)"


def test_json_fields_are_named_as_fields(analysis):
    pairs = [
        analysis.pair(
            "data.jsonl",
            file_type="JSON",
            details={"field_stats": {"meta.subject": stat(3, 7)}},
        )
    ]

    (finding,) = check().run(analysis.dataset(*pairs), pairs)

    assert finding.message == "field 'meta.subject' is 30.0% missing (3 of 10 records)"
    assert finding.evidence["kind"] == "field"


def test_numpy_arrays_report_their_nan_share(analysis):
    pairs = [
        analysis.pair(
            "signal.npy",
            file_type="NumPy",
            details={"arrays": {"signal": {"size": 100, "nan_count": 25}}},
        )
    ]

    (finding,) = check().run(analysis.dataset(*pairs), pairs)

    assert finding.message == "array 'signal' holds 25 NaN values (25.0% of 100)"
    assert finding.severity is Severity.WARNING
    assert finding.evidence["kind"] == "array"


def test_arrays_with_a_few_nan_values_are_not_reported(analysis):
    pairs = [
        analysis.pair(
            "signal.npy",
            file_type="NumPy",
            details={"arrays": {"signal": {"size": 1000, "nan_count": 5}}},
        )
    ]

    assert check().run(analysis.dataset(*pairs), pairs) == []


def test_integer_arrays_are_not_missing_data(analysis):
    pairs = [
        analysis.pair(
            "labels.npy",
            file_type="NumPy",
            details={"arrays": {"labels": {"size": 10, "nan_count": 0}}},
        )
    ]

    assert check().run(analysis.dataset(*pairs), pairs) == []


def test_arrays_without_a_size_are_skipped(analysis):
    pairs = [
        analysis.pair(
            "weird.npy", file_type="NumPy", details={"arrays": {"weird": {"nan_count": 5}}}
        )
    ]

    assert check().run(analysis.dataset(*pairs), pairs) == []


def test_a_failed_analysis_is_not_treated_as_missing_data(analysis):
    pairs = [analysis.failed("broken.csv", file_type="CSV", error="boom")]

    assert check().run(analysis.dataset(*pairs), pairs) == []


def test_files_without_tabular_statistics_are_ignored(analysis):
    pairs = [analysis.pair("image.png", file_type="Image", details={"width": 8})]

    assert check().run(analysis.dataset(*pairs), pairs) == []
