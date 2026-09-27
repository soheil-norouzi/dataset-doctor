from pathlib import Path
from typing import Any

import pandas as pd

from dataset_doctor.models.analysis import AnalysisResult


def analyze_csv(
    path: Path,
    sample_size: int = 1000
) -> AnalysisResult:
    """
    Analyze CSV files with comprehensive data quality metrics.
    """
    
    # Read with optional sampling for large files
    dataframe = pd.read_csv(path, nrows=sample_size if sample_size > 0 else None)
    
    # Basic metrics
    total_rows = len(dataframe)
    total_cols = len(dataframe.columns)
    missing_total = int(dataframe.isna().sum().sum())
    
    # Column-level analysis
    columns_info = {}
    for col in dataframe.columns:
        series = dataframe[col]
        col_info = {
            "dtype": str(series.dtype),
            "missing": int(series.isna().sum()),
            "missing_pct": round(series.isna().sum() / len(series) * 100, 2),
            "unique": int(series.nunique()),
        }
        
        # Numeric statistics
        if pd.api.types.is_numeric_dtype(series):
            col_info.update({
                "min": float(series.min()) if not series.isna().all() else None,
                "max": float(series.max()) if not series.isna().all() else None,
                "mean": float(series.mean()) if not series.isna().all() else None,
                "std": float(series.std()) if not series.isna().all() else None,
                "median": float(series.median()) if not series.isna().all() else None,
                "zeros": int((series == 0).sum()),
                "negative": int((series < 0).sum()),
            })
        
        # String statistics
        elif pd.api.types.is_string_dtype(series) or pd.api.types.is_object_dtype(series):
            non_null = series.dropna()
            if len(non_null) > 0:
                col_info.update({
                    "avg_length": round(non_null.astype(str).str.len().mean(), 2),
                    "min_length": int(non_null.astype(str).str.len().min()),
                    "max_length": int(non_null.astype(str).str.len().max()),
                    "sample_values": non_null.astype(str).unique()[:5].tolist(),
                })
        
        # Datetime statistics
        elif pd.api.types.is_datetime64_any_dtype(series):
            non_null = series.dropna()
            if len(non_null) > 0:
                col_info.update({
                    "min": str(non_null.min()),
                    "max": str(non_null.max()),
                    "range_days": (non_null.max() - non_null.min()).days,
                })
        
        columns_info[col] = col_info
    
    # Duplicate rows
    duplicate_count = int(dataframe.duplicated().sum())
    
    # Memory usage
    memory_usage = int(dataframe.memory_usage(deep=True).sum())
    
    return AnalysisResult(
        file_type="CSV",
        details={
            "rows": total_rows,
            "columns": total_cols,
            "missing_values": missing_total,
            "missing_pct": round(missing_total / (total_rows * total_cols) * 100, 2) if total_rows * total_cols > 0 else 0,
            "duplicate_rows": duplicate_count,
            "duplicate_pct": round(duplicate_count / total_rows * 100, 2) if total_rows > 0 else 0,
            "memory_bytes": memory_usage,
            "columns": columns_info,
        },
    )