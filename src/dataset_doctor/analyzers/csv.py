"""
Analyzer for delimited text files: ``.csv``, ``.tsv`` and ``.tab``.
"""

from pathlib import Path

import pandas as pd

from dataset_doctor.analyzers._helpers import (
    DUPLICATE_PCT_WARNING,
    MAX_REPORTED_COLUMNS,
    MISSING_PCT_WARNING,
    error_result,
    row_limit,
    safe_pct,
    series_stats,
)
from dataset_doctor.models.analysis import AnalysisResult

FILE_TYPE = "CSV"

#: Extensions that use the CSV dialect but a tab separator.
TAB_SEPARATED = {".tsv", ".tab"}

#: Everything pandas can throw at us while parsing a text file.
READ_ERRORS = (
    OSError,
    UnicodeDecodeError,
    pd.errors.ParserError,
    pd.errors.EmptyDataError,
)


def analyze_csv(path: Path, sample_size: int = 1000) -> AnalysisResult:
    """
    Analyze a CSV/TSV file.

    ``sample_size`` caps how many rows are read (0 or less means "read
    everything"). The result always states whether it was truncated, so a
    sampled row count can never be mistaken for the real one.

    Returns a result with ``error`` set when the file cannot be parsed; it
    never raises, so one broken file cannot abort a dataset scan.
    """
    path = Path(path)
    limit = row_limit(sample_size)
    # The separator follows the extension instead of being sniffed from the
    # content: deterministic, cheap, and one less way for a report to differ
    # between machines. Files using something else are flagged as suspicious.
    separator = "\t" if path.suffix.lower() in TAB_SEPARATED else ","

    try:
        dataframe = pd.read_csv(path, sep=separator, nrows=limit)
    except pd.errors.EmptyDataError:
        return AnalysisResult(file_type=FILE_TYPE, error="file is empty")
    except READ_ERRORS as error:
        return error_result(FILE_TYPE, error)

    # One extra row is read on purpose so truncation can be detected exactly.
    truncated = limit is not None and len(dataframe) > sample_size
    if truncated:
        dataframe = dataframe.iloc[:sample_size]

    rows = len(dataframe)
    column_count = len(dataframe.columns)
    cell_count = rows * column_count  # denominator of the missing-cell rate
    missing_values = int(dataframe.isna().sum().sum())
    # Duplicates are counted among the analyzed rows, so a sampled file reports
    # duplicates "within the sample" instead of claiming an exact total.
    duplicate_rows = int(dataframe.duplicated().sum())
    missing_pct = safe_pct(missing_values, cell_count)
    duplicate_pct = safe_pct(duplicate_rows, rows)

    warnings: list[str] = []
    if truncated:
        warnings.append(f"only the first {rows:,} rows were analyzed (file is longer)")
    if rows == 0:
        warnings.append("file contains a header but no data rows")
    if missing_pct >= MISSING_PCT_WARNING:
        warnings.append(f"{missing_pct}% of all cells are missing")
    if duplicate_pct >= DUPLICATE_PCT_WARNING:
        warnings.append(f"{duplicate_rows:,} duplicate rows ({duplicate_pct}%)")
    if column_count == 1:
        warnings.append("only one column detected - is the separator correct?")
    empty_columns = [
        str(column) for column in dataframe.columns if rows > 0 and dataframe[column].isna().all()
    ]
    if empty_columns:
        warnings.append("column(s) without any value: " + ", ".join(empty_columns))

    column_names = [str(column) for column in dataframe.columns]
    column_stats = {str(column): series_stats(dataframe[column]) for column in dataframe.columns}
    if len(column_names) > MAX_REPORTED_COLUMNS:
        truncated_columns = column_names[MAX_REPORTED_COLUMNS:]
        for column in truncated_columns:
            column_stats.pop(column, None)
        warnings.append(
            f"column details for {len(truncated_columns):,} column(s) omitted "
            f"from the report (showing the first {MAX_REPORTED_COLUMNS})"
        )

    return AnalysisResult(
        file_type=FILE_TYPE,
        details={
            "rows": rows,
            "column_count": column_count,
            "truncated": truncated,
            "sample_size": sample_size if truncated else None,
            "missing_values": missing_values,
            "missing_pct": missing_pct,
            "duplicate_rows": duplicate_rows,
            "duplicate_pct": duplicate_pct,
            "memory_bytes": int(dataframe.memory_usage(deep=True).sum()),
            "column_stats": column_stats,
        },
        warnings=warnings,
    )
