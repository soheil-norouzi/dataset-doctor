"""
Shared internals for the analyzer implementations.

Everything in here is plumbing: it exists so that ``csv.py``, ``json.py``,
``image.py`` and ``numpy.py`` agree on the same vocabulary, the same rounding
and the same serialization rules instead of duplicating - and slowly
diverging on - that logic.
"""

import math
from typing import Any

import numpy as np
import pandas as pd

from dataset_doctor.models.analysis import AnalysisResult

#: How many distinct sample values are kept per column/field.
SAMPLE_VALUES = 5

#: How many columns/fields get a detailed entry in the report. Wide scientific
#: tables (hundreds of channels) would otherwise bury the terminal and the
#: JSON export; the total count is always reported, the detail is capped.
MAX_REPORTED_COLUMNS = 50

#: Columns with at most this many distinct values keep an exact distribution in
#: the report. Label columns are small; identifier columns are not, and counting
#: every value of every high-cardinality column would cost more than it explains.
MAX_COUNTED_VALUES = 50


def native(value: Any) -> Any:
    """
    Convert numpy/pandas values into plain Python ones.

    ``np.float64`` and friends are neither readable in the terminal nor
    JSON-serializable, and non-finite floats (NaN/Infinity) are not valid JSON,
    so those are reported as ``None``.
    """
    if isinstance(value, dict):
        return {key: native(item) for key, item in value.items()}
    if isinstance(value, (list, tuple)):
        return [native(item) for item in value]
    # Order matters: numpy scalars are unwrapped first so that the finiteness
    # check below sees a plain Python float.
    if isinstance(value, np.ndarray):
        return native(value.tolist())
    if isinstance(value, np.generic):
        value = value.item()
    if isinstance(value, float) and not math.isfinite(value):
        return None
    return value


def safe_pct(part: int, whole: int) -> float:
    """Percentage of ``part`` in ``whole``, without dividing by zero."""
    if whole <= 0:
        return 0.0
    return round(part / whole * 100, 2)


def row_limit(sample_size: int) -> int | None:
    """
    Translate a user facing ``sample_size`` into a pandas ``nrows`` limit.

    One extra row is requested so that truncation can be *detected* instead of
    guessed from ``len(dataframe) == sample_size``.
    """
    return None if sample_size <= 0 else sample_size + 1


def unique_count(series: pd.Series) -> int:
    """Number of distinct values, tolerating unhashable ones (JSON lists)."""
    try:
        return int(series.nunique())
    except TypeError:
        # A JSON field can hold lists or dicts, which pandas cannot hash.
        return len({repr(value) for value in series})


def series_stats(series: pd.Series) -> dict[str, Any]:
    """
    Describe a single column/field: type, missing values, spread and samples.

    Shared by the CSV and JSON analyzers so that tabular data is described with
    the same keys and the same units no matter which format it came from. A
    column with few enough distinct values also carries its exact value
    distribution, which is how the label-balance check sees class counts
    without a second pass over the file.
    """
    length = len(series)
    missing = int(series.isna().sum())
    unique = unique_count(series)
    stats: dict[str, Any] = {
        "dtype": str(series.dtype),
        # Present values, so a caller (or a quality finding) can say "x of y".
        "values": int(series.notna().sum()),
        "missing": missing,
        "missing_pct": safe_pct(missing, length),
        "unique": unique,
    }

    # Spread is computed on the present values only: missing cells are already
    # reported by ``missing``, they must not turn a mean into NaN as well.
    values = series.dropna()

    if pd.api.types.is_numeric_dtype(series):
        stats.update(
            {
                "min": native(values.min()),
                "max": native(values.max()),
                "mean": native(values.mean()),
                "std": native(values.std()),
                "median": native(values.median()),
                "zeros": int((values == 0).sum()),
                "negative": int((values < 0).sum()),
            }
        )
    elif pd.api.types.is_datetime64_any_dtype(series):
        if not values.empty:
            stats.update(
                {
                    "min": str(values.min()),
                    "max": str(values.max()),
                    "range_days": int((values.max() - values.min()).days),
                }
            )
    elif not values.empty:
        text = values.astype(str)
        lengths = text.str.len()
        stats.update(
            {
                "avg_length": round(float(lengths.mean()), 2),
                "min_length": int(lengths.min()),
                "max_length": int(lengths.max()),
                "sample_values": text.drop_duplicates().head(SAMPLE_VALUES).tolist(),
            }
        )

    # Bounded so a free-text or identifier column does not add thousands of
    # entries to the report; absent (rather than empty) when not counted, so a
    # consumer can tell "not a class column" from "no values".
    if 0 < unique <= MAX_COUNTED_VALUES:
        counts = _value_counts(values, unique)
        if counts:
            stats["value_counts"] = counts

    return stats


def _value_counts(values: pd.Series, unique: int) -> list[dict[str, Any]]:
    """
    Exact counts of the present values, most frequent first.

    A list of ``{"value", "count"}`` rather than a mapping, because JSON field
    values are not always strings and a mapping would force them to be keys.
    Unhashable values (lists, objects) have no useful class identity here, so
    they get no distribution. Ties are broken by the printed value, which keeps
    two runs of one dataset identical.
    """
    if unique > MAX_COUNTED_VALUES:
        return []

    try:
        counts = values.value_counts()
    except TypeError:
        return []  # unhashable values cannot be counted as classes

    ordered = sorted(counts.items(), key=lambda item: (-int(item[1]), str(item[0])))
    return [
        {"value": _class_value(value), "count": int(count)}
        for value, count in ordered
        if int(count) > 0
    ]


def _class_value(value: Any) -> Any:
    """
    A value as the report can carry it.

    ``native`` handles numpy scalars, but timestamps and other date-like values
    are not JSON-serializable. They become their printed form, which is what a
    label reader needs anyway.
    """
    value = native(value)
    if value is None or isinstance(value, (str, int, float, bool, list, dict)):
        return value
    return str(value)


def error_result(file_type: str, error: BaseException | str) -> AnalysisResult:
    """Build a failed result; analyzers report failures instead of raising."""
    message = f"{type(error).__name__}: {error}" if isinstance(error, BaseException) else str(error)
    return AnalysisResult(file_type=file_type, error=message)
