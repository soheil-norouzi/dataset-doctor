import numpy as np
import pandas as pd

from dataset_doctor.analyzers._helpers import (
    MAX_COUNTED_VALUES,
    native,
    row_limit,
    safe_pct,
    series_stats,
    unique_count,
)


def test_native_converts_numpy_scalars_to_python_values():
    assert native(np.float64(1.5)) == 1.5
    assert isinstance(native(np.float64(1.5)), float)
    assert isinstance(native(np.int64(3)), int)
    assert native(np.bool_(True)) is True


def test_native_replaces_non_finite_floats_because_json_has_no_nan():
    assert native(float("nan")) is None
    assert native(float("inf")) is None
    assert native(np.float32("-inf")) is None


def test_native_walks_containers_and_arrays():
    assert native({"a": np.int64(1), "b": [np.float64(2.0), float("nan")]}) == {
        "a": 1,
        "b": [2.0, None],
    }
    assert native(np.array([1, 2], dtype=np.int64)) == [1, 2]


def test_native_keeps_ordinary_values_untouched():
    assert native("text") == "text"
    assert native(None) is None
    assert native(5) == 5


def test_safe_pct_never_divides_by_zero():
    assert safe_pct(1, 4) == 25.0
    assert safe_pct(0, 0) == 0.0
    assert safe_pct(1, 3) == 33.33


def test_row_limit_reads_one_row_beyond_the_sample():
    """The extra row is how truncation is detected instead of guessed."""
    assert row_limit(10) == 11
    assert row_limit(0) is None
    assert row_limit(-1) is None


def test_unique_count_handles_unhashable_values():
    assert unique_count(pd.Series([1, 1, 2])) == 2
    assert unique_count(pd.Series([[1], [1], [2]], dtype=object)) == 2


def test_series_stats_describes_datetime_columns():
    stats = series_stats(pd.Series(pd.to_datetime(["2024-01-01", "2024-01-05"])))

    assert stats["min"].startswith("2024-01-01")
    assert stats["max"].startswith("2024-01-05")
    assert stats["range_days"] == 4


def test_series_stats_keeps_spread_missing_for_all_null_columns():
    stats = series_stats(pd.Series([np.nan, np.nan], dtype="float64"))

    assert stats["missing"] == 2
    assert stats["missing_pct"] == 100.0
    assert stats["min"] is None
    assert stats["mean"] is None
    assert stats["zeros"] == 0


def test_series_stats_reports_text_lengths():
    stats = series_stats(pd.Series(["a", "bbb", None]))

    assert stats["missing"] == 1
    assert stats["min_length"] == 1
    assert stats["max_length"] == 3


def test_series_stats_counts_present_values_alongside_missing_ones():
    stats = series_stats(pd.Series(["a", None, "c"]))

    assert stats["values"] == 2
    assert stats["missing"] == 1


def test_series_stats_counts_boolean_columns_as_numbers():
    stats = series_stats(pd.Series([True, False, True]))

    assert stats["unique"] == 2
    assert stats["zeros"] == 1
    assert stats["max"] is True


def test_series_stats_counts_the_distribution_of_a_low_cardinality_column():
    stats = series_stats(pd.Series(["control", "disease", "control", "control"]))

    assert stats["value_counts"] == [
        {"value": "control", "count": 3},
        {"value": "disease", "count": 1},
    ]


def test_series_stats_breaks_count_ties_by_value():
    """Two runs over the same file must produce the same order."""
    stats = series_stats(pd.Series(["b", "a", "b", "a"]))

    assert stats["value_counts"] == [
        {"value": "a", "count": 2},
        {"value": "b", "count": 2},
    ]


def test_series_stats_does_not_count_missing_values_as_a_class():
    stats = series_stats(pd.Series(["a", "a", None]))

    assert stats["value_counts"] == [{"value": "a", "count": 2}]
    assert stats["missing"] == 1


def test_series_stats_omits_the_distribution_of_a_high_cardinality_column():
    values = [f"id-{index}" for index in range(MAX_COUNTED_VALUES + 1)]

    stats = series_stats(pd.Series(values))

    assert "value_counts" not in stats


def test_series_stats_keeps_datetime_distributions_json_safe():
    stats = series_stats(pd.Series(pd.to_datetime(["2024-01-01", "2024-01-01", "2024-01-05"])))

    assert stats["value_counts"] == [
        {"value": "2024-01-01 00:00:00", "count": 2},
        {"value": "2024-01-05 00:00:00", "count": 1},
    ]
