from pathlib import Path
from typing import Any
import json

import pandas as pd

from dataset_doctor.models.analysis import AnalysisResult


def analyze_json(
    path: Path,
    sample_size: int = 1000
) -> AnalysisResult:
    """
    Analyze JSON/JSONL files with comprehensive data quality metrics.
    Supports both JSON Lines (.jsonl) and regular JSON arrays/objects.
    """
    
    # Detect format: JSONL vs regular JSON
    with open(path, 'r') as f:
        first_line = f.readline().strip()
        f.seek(0)
        try:
            json.loads(first_line)
            second_line = f.readline().strip()
            is_jsonl = bool(second_line)
        except json.JSONDecodeError:
            is_jsonl = False
    
    records = []
    
    if is_jsonl:
        with open(path, 'r') as f:
            for i, line in enumerate(f):
                if sample_size > 0 and i >= sample_size:
                    break
                line = line.strip()
                if line:
                    try:
                        records.append(json.loads(line))
                    except json.JSONDecodeError:
                        continue
    else:
        with open(path, 'r') as f:
            data = json.load(f)
        
        if isinstance(data, list):
            records = data[:sample_size] if sample_size > 0 else data
        elif isinstance(data, dict):
            records = [data]
        else:
            records = [{"value": data}]
    
    if not records:
        return AnalysisResult(
            file_type="JSON",
            details={
                "records": 0,
                "format": "JSONL" if is_jsonl else "JSON",
                "error": "No valid records found",
            },
        )
    
    df = pd.json_normalize(records, sep='.')
    
    total_records = len(records)
    total_fields = len(df.columns)
    missing_total = int(df.isna().sum().sum())
    
    fields_info = {}
    for col in df.columns:
        series = df[col]
        field_info = {
            "dtype": str(series.dtype),
            "missing": int(series.isna().sum()),
            "missing_pct": round(series.isna().sum() / len(series) * 100, 2),
            "unique": int(series.nunique()),
        }
        
        if pd.api.types.is_numeric_dtype(series):
            field_info.update({
                "min": float(series.min()) if not series.isna().all() else None,
                "max": float(series.max()) if not series.isna().all() else None,
                "mean": float(series.mean()) if not series.isna().all() else None,
                "std": float(series.std()) if not series.isna().all() else None,
                "median": float(series.median()) if not series.isna().all() else None,
            })
        
        elif pd.api.types.is_string_dtype(series) or pd.api.types.is_object_dtype(series):
            non_null = series.dropna()
            if len(non_null) > 0:
                field_info.update({
                    "avg_length": round(non_null.astype(str).str.len().mean(), 2),
                    "min_length": int(non_null.astype(str).str.len().min()),
                    "max_length": int(non_null.astype(str).str.len().max()),
                    "sample_values": non_null.astype(str).unique()[:5].tolist(),
                })
        
        fields_info[col] = field_info
    
    nested_fields = [c for c in df.columns if '.' in c]
    
    return AnalysisResult(
        file_type="JSON",
        details={
            "records": total_records,
            "format": "JSONL" if is_jsonl else "JSON",
            "fields": total_fields,
            "missing_values": missing_total,
            "missing_pct": round(missing_total / (total_records * total_fields) * 100, 2) if total_records * total_fields > 0 else 0,
            "nested_fields": len(nested_fields),
            "max_nesting_depth": max([c.count('.') for c in nested_fields]) if nested_fields else 0,
            "fields": fields_info,
        },
    )