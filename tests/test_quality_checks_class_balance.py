"""
The class-balance check: label distributions, read from analyzed tables.

The check only reads models, so these tests build the exact column statistics an
analyzer would produce and check the sentence, severity and evidence. Threshold
boundaries are tested here; the analyzer and CLI wiring have their own tests.
"""

from dataset_doctor.models.quality import Category, Severity
from dataset_doctor.quality.checks.class_balance import ClassBalanceCheck
from dataset_doctor.quality.config import QualityThresholds


def check(label_column="label", thresholds=None):
    return ClassBalanceCheck(thresholds or QualityThresholds(), label_column)


def column(counts, missing=0):
    """One column/field entry, shaped exactly as series_stats() produces it."""
    present = sum(counts.values())
    total = present + missing
    ordered = sorted(counts.items(), key=lambda item: (-item[1], str(item[0])))
    return {
        "dtype": "object",
        "values": present,
        "missing": missing,
        "missing_pct": round(missing / total * 100, 2) if total else 0.0,
        "unique": len(counts),
        "value_counts": [{"value": value, "count": count} for value, count in ordered],
    }


def uncounted(unique, values=10):
    """A column whose values were not counted as classes."""
    return {
        "dtype": "object",
        "values": values,
        "missing": 0,
        "missing_pct": 0.0,
        "unique": unique,
    }


def csv_of(analysis, name, stats):
    return analysis.pair(name, details={"column_stats": stats})


def json_of(analysis, name, stats):
    return analysis.pair(name, file_type="JSON", details={"field_stats": stats})


def test_no_label_column_means_no_check(analysis):
    pair = csv_of(analysis, "data.csv", {"label": column({"a": 1, "b": 1})})

    assert check(label_column=None).run(analysis.dataset(pair), [pair]) == []


def test_a_balanced_binary_column_is_reported_as_context(analysis):
    pair = csv_of(analysis, "data.csv", {"label": column({"control": 2, "disease": 2})})

    (finding,) = check().run(analysis.dataset(pair), [pair])

    assert finding.severity is Severity.INFO
    assert finding.category is Category.CLASS_BALANCE
    assert finding.check == "class_balance"
    assert finding.path == pair[0].path
    assert finding.message == (
        "label column 'label' holds 2 classes among 4 labels: "
        "'control' 2 (50.0%), 'disease' 2 (50.0%)"
    )
    assert finding.evidence == {
        "label_column": "label",
        "kind": "column",
        "classes": 2,
        "labels": 4,
        "missing_labels": 0,
        "majority": {"value": "control", "count": 2, "pct": 50.0},
        "minority": {"value": "disease", "count": 2, "pct": 50.0},
        "threshold_pct": 80.0,
        "distribution": [
            {"value": "control", "count": 2},
            {"value": "disease", "count": 2},
        ],
    }


def test_a_ninety_ten_split_is_a_warning(analysis):
    pair = csv_of(analysis, "data.csv", {"label": column({"a": 9, "b": 1})})

    (finding,) = check().run(analysis.dataset(pair), [pair])

    assert finding.severity is Severity.WARNING
    assert finding.evidence["majority"] == {"value": "a", "count": 9, "pct": 90.0}
    assert finding.evidence["minority"] == {"value": "b", "count": 1, "pct": 10.0}
    assert finding.evidence["threshold_pct"] == 80.0


def test_the_warning_boundary_includes_the_threshold(analysis):
    pair = csv_of(analysis, "data.csv", {"label": column({"a": 8, "b": 2})})

    (finding,) = check().run(analysis.dataset(pair), [pair])

    assert finding.severity is Severity.WARNING
    assert finding.evidence["threshold_pct"] == 80.0


def test_a_ninety_five_one_split_is_critical(analysis):
    pair = csv_of(analysis, "data.csv", {"label": column({"a": 99, "b": 1})})

    (finding,) = check().run(analysis.dataset(pair), [pair])

    assert finding.severity is Severity.CRITICAL
    assert finding.evidence["threshold_pct"] == 95.0


def test_a_single_class_is_critical_and_says_so(analysis):
    pair = csv_of(analysis, "data.csv", {"label": column({"only": 5})})

    (finding,) = check().run(analysis.dataset(pair), [pair])

    assert finding.severity is Severity.CRITICAL
    assert finding.message == (
        "label column 'label' holds a single class: 'only' 5 (100.0%) out of 5 labels"
    )


def test_thresholds_are_tunable(analysis):
    pair = csv_of(analysis, "data.csv", {"label": column({"a": 9, "b": 1})})
    thresholds = QualityThresholds(class_balance_pct_warning=95, class_balance_pct_critical=100)

    (finding,) = check(thresholds=thresholds).run(analysis.dataset(pair), [pair])

    assert finding.severity is Severity.INFO
    assert finding.evidence["threshold_pct"] == 95.0


def test_missing_labels_are_excluded_from_the_balance_but_counted(analysis):
    pair = csv_of(analysis, "data.csv", {"label": column({"a": 8, "b": 2}, missing=3)})

    (finding,) = check().run(analysis.dataset(pair), [pair])

    assert finding.evidence["labels"] == 10
    assert finding.evidence["missing_labels"] == 3
    assert "among 10 present label(s)" in finding.message


def test_a_column_with_no_present_values_is_reported_as_context(analysis):
    pair = csv_of(
        analysis,
        "data.csv",
        {
            "label": {
                "dtype": "float64",
                "values": 0,
                "missing": 5,
                "missing_pct": 100.0,
                "unique": 0,
            }
        },
    )

    (finding,) = check().run(analysis.dataset(pair), [pair])

    assert finding.severity is Severity.INFO
    assert finding.evidence["reason"] == "no_values"
    assert "no present values" in finding.message


def test_values_that_were_not_counted_are_named_as_such(analysis):
    pair = csv_of(analysis, "data.csv", {"label": uncounted(unique=200)})

    (finding,) = check().run(analysis.dataset(pair), [pair])

    assert finding.severity is Severity.INFO
    assert finding.evidence["reason"] == "not_counted"
    assert "holds 200 distinct value(s)" in finding.message
    assert "not a small set of scalar classes" in finding.message


def test_many_classes_keep_the_full_distribution_in_evidence(analysis):
    counts = {"a": 50, "b": 20, "c": 10, "d": 8, "e": 5, "f": 4, "g": 2, "h": 1}
    pair = csv_of(analysis, "data.csv", {"label": column(counts)})

    (finding,) = check().run(analysis.dataset(pair), [pair])

    assert "holds 8 classes" in finding.message
    assert "the largest is 'a' 50 (50.0%)" in finding.message
    assert "the smallest is 'h' 1 (1.0%)" in finding.message
    assert len(finding.evidence["distribution"]) == 8


def test_long_class_values_are_shortened_in_the_sentence(analysis):
    value = "x" * 100
    pair = csv_of(analysis, "data.csv", {"label": column({value: 1})})

    (finding,) = check().run(analysis.dataset(pair), [pair])

    assert "'" + "x" * 37 + "...'" in finding.message
    assert finding.evidence["distribution"][0]["value"] == value


def test_json_files_use_the_field_noun(analysis):
    pair = json_of(analysis, "records.jsonl", {"label": column({"a": 1, "b": 1})})

    (finding,) = check().run(analysis.dataset(pair), [pair])

    assert finding.message.startswith("label field 'label'")
    assert finding.evidence["kind"] == "field"


def test_a_missing_label_column_is_a_warning_not_a_silent_noop(analysis):
    pairs = [
        csv_of(analysis, "data.csv", {"age": column({"1": 1}), "score": column({"2": 1})}),
        json_of(analysis, "records.jsonl", {"sex": column({"f": 1})}),
    ]

    (finding,) = check().run(analysis.dataset(*pairs), pairs)

    assert finding.severity is Severity.WARNING
    assert finding.path is None
    assert finding.message == (
        "label column 'label' was not found in any analyzed tabular file; "
        "available columns: 'age', 'score', 'sex'"
    )
    assert finding.evidence == {
        "label_column": "label",
        "tabular_files": 2,
        "available_columns": ["age", "score", "sex"],
        "omitted_columns": 0,
    }


def test_a_dataset_without_tabular_files_says_why_it_could_not_check(analysis):
    pair = analysis.pair("image.png", file_type="Image", details={"width": 4})

    (finding,) = check().run(analysis.dataset(pair), [pair])

    assert finding.severity is Severity.WARNING
    assert finding.message == (
        "no analyzed tabular file was found, so label column 'label' could not be assessed"
    )
    assert finding.evidence == {"label_column": "label", "tabular_files": 0}


def test_the_available_column_list_is_capped(analysis):
    stats = {f"column{index}": column({"x": 1}) for index in range(6)}
    pair = csv_of(analysis, "data.csv", stats)
    thresholds = QualityThresholds(max_named_files=3)

    (finding,) = check(thresholds=thresholds).run(analysis.dataset(pair), [pair])

    assert "available columns: 'column0', 'column1', 'column2' (and 3 more)" in finding.message
    assert finding.evidence["omitted_columns"] == 3


def test_names_the_most_urgent_files_first_and_summarises_the_rest(analysis):
    pairs = [
        csv_of(analysis, "balanced1.csv", {"label": column({"a": 1, "b": 1})}),
        csv_of(analysis, "critical.csv", {"label": column({"a": 99, "b": 1})}),
        csv_of(analysis, "balanced2.csv", {"label": column({"a": 1, "b": 1})}),
        csv_of(analysis, "warning.csv", {"label": column({"a": 9, "b": 1})}),
    ]
    thresholds = QualityThresholds(max_named_files=2)

    findings = check(thresholds=thresholds).run(analysis.dataset(*pairs), pairs)

    assert [finding.severity for finding in findings] == [
        Severity.CRITICAL,
        Severity.WARNING,
        Severity.INFO,
    ]
    assert [finding.path.name for finding in findings[:2]] == ["critical.csv", "warning.csv"]
    summary = findings[-1]
    assert summary.path is None
    assert summary.message == "2 further file(s) were assessed for label 'label' balance"
    assert summary.evidence == {
        "label_column": "label",
        "assessed_files": 4,
        "listed": 2,
        "above_threshold": 0,
    }


def test_the_summary_keeps_the_worst_omitted_severity(analysis):
    pairs = [
        csv_of(analysis, "one.csv", {"label": column({"a": 99, "b": 1})}),
        csv_of(analysis, "two.csv", {"label": column({"a": 99, "b": 1})}),
    ]
    thresholds = QualityThresholds(max_named_files=1)

    findings = check(thresholds=thresholds).run(analysis.dataset(*pairs), pairs)

    summary = findings[-1]
    assert summary.severity is Severity.CRITICAL
    assert "1 of them exceeds the warning threshold" in summary.message
    assert summary.evidence["above_threshold"] == 1
