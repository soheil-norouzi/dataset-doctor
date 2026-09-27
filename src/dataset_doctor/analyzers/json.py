"""
Analyzer for ``.json``, ``.jsonl`` and ``.ndjson`` files.
"""

import json
from pathlib import Path
from typing import Any

import pandas as pd

from dataset_doctor.analyzers._helpers import (
    MAX_REPORTED_COLUMNS,
    MISSING_PCT_WARNING,
    error_result,
    safe_pct,
    series_stats,
)
from dataset_doctor.models.analysis import AnalysisResult

FILE_TYPE = "JSON"

#: Extensions that are JSON Lines by definition.
JSONL_SUFFIXES = {".jsonl", ".ndjson"}

#: ``json.JSONDecodeError`` and ``UnicodeDecodeError`` are both ``ValueError``.
LOAD_ERRORS = (OSError, ValueError)


def analyze_json(path: Path, sample_size: int = 1000) -> AnalysisResult:
    """
    Analyze a JSON document or JSON Lines file.

    Records are flattened (``{"a": {"b": 1}}`` becomes field ``a.b``) so that
    nested documents are described field by field, with the same statistics the
    CSV analyzer reports. ``sample_size`` caps how many records are inspected;
    0 or less means "read everything". Failures are reported through
    ``AnalysisResult.error`` instead of raising.
    """
    path = Path(path)

    try:
        if path.stat().st_size == 0:
            return AnalysisResult(file_type=FILE_TYPE, error="file is empty")

        document_format = _detect_format(path)
        if document_format == "JSONL":
            records, truncated, malformed = _load_jsonl(path, sample_size)
        else:
            records, truncated = _load_json(path, sample_size)
            malformed = 0
    except LOAD_ERRORS as error:
        return error_result(FILE_TYPE, error)

    # A JSONL file may hold scalars (numbers, strings); wrapping them keeps the
    # field table meaningful instead of producing an empty dataframe.
    records = [record if isinstance(record, dict) else {"value": record} for record in records]

    details: dict[str, Any] = {
        "format": document_format,
        "records": len(records),
        "truncated": truncated,
        "sample_size": sample_size if truncated else None,
        "field_count": 0,
        "missing_values": 0,
        "missing_pct": 0.0,
        "memory_bytes": 0,
        "nested_fields": 0,
        "max_nesting_depth": 0,
        "field_stats": {},
    }

    warnings: list[str] = []
    if malformed:
        warnings.append(f"{malformed:,} line(s) are not valid JSON and were skipped")
    if truncated:
        warnings.append(f"only the first {len(records):,} records were analyzed (file is longer)")
    if not records:
        warnings.append("no records found")
        return AnalysisResult(file_type=FILE_TYPE, details=details, warnings=warnings)

    # Nested objects become dotted field names (``meta.subject``), which is what
    # lets a nested JSON document be described with the same statistics the CSV
    # analyzer uses.
    dataframe = pd.json_normalize(records, sep=".")
    field_names = [str(field) for field in dataframe.columns]
    missing_values = int(dataframe.isna().sum().sum())
    missing_pct = safe_pct(missing_values, len(records) * len(field_names))
    nested_fields = [field for field in field_names if "." in field]

    if missing_pct >= MISSING_PCT_WARNING:
        warnings.append(f"{missing_pct}% of all fields are missing")
    empty_fields = [
        str(field)
        for field in dataframe.columns
        if len(dataframe) > 0 and dataframe[field].isna().all()
    ]
    if empty_fields:
        warnings.append("field(s) without any value: " + ", ".join(empty_fields))

    field_stats = {str(field): series_stats(dataframe[field]) for field in dataframe.columns}
    if len(field_names) > MAX_REPORTED_COLUMNS:
        omitted = field_names[MAX_REPORTED_COLUMNS:]
        for field in omitted:
            field_stats.pop(field, None)
        warnings.append(
            f"field details for {len(omitted):,} field(s) omitted from the report "
            f"(showing the first {MAX_REPORTED_COLUMNS})"
        )

    details.update(
        {
            "field_count": len(field_names),
            "missing_values": missing_values,
            "missing_pct": missing_pct,
            "memory_bytes": int(dataframe.memory_usage(deep=True).sum()),
            "nested_fields": len(nested_fields),
            "max_nesting_depth": max((field.count(".") for field in nested_fields), default=0),
            "field_stats": field_stats,
        }
    )

    return AnalysisResult(file_type=FILE_TYPE, details=details, warnings=warnings)


def _detect_format(path: Path) -> str:
    """
    Decide between JSON Lines and a single JSON document.

    An explicit extension wins. Otherwise the first line is inspected: a JSONL
    file starts with a complete JSON value on every line, while a (possibly
    pretty printed) JSON document starts with a lone ``{`` or ``[`` that does
    not parse on its own.
    """
    if path.suffix.lower() in JSONL_SUFFIXES:
        return "JSONL"

    with open(path, encoding="utf-8") as handle:
        first_line = handle.readline()
        try:
            json.loads(first_line)
        except json.JSONDecodeError:
            return "JSON"
        return "JSONL" if handle.readline().strip() else "JSON"


def _load_jsonl(path: Path, sample_size: int) -> tuple[list[Any], bool, int]:
    """
    Stream records out of a JSON Lines file.

    Lines are consumed one at a time so a huge file does not have to be loaded
    into memory just to be described. Returns the records, whether the sample
    was cut short, and how many lines were unparseable.
    """
    records: list[Any] = []
    malformed = 0
    truncated = False

    with open(path, encoding="utf-8") as handle:
        for line in handle:
            if not line.strip():
                continue
            if sample_size > 0 and len(records) >= sample_size:
                truncated = True
                break
            try:
                records.append(json.loads(line))
            except json.JSONDecodeError:
                malformed += 1

    return records, truncated, malformed


def _load_json(path: Path, sample_size: int) -> tuple[list[Any], bool]:
    """Load records from a single JSON document (object or array)."""
    with open(path, encoding="utf-8") as handle:
        document = json.load(handle)

    if not isinstance(document, list):
        return [document], False

    truncated = sample_size > 0 and len(document) > sample_size
    return (document[:sample_size] if truncated else document), truncated
