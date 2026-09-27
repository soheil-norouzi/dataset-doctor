from pathlib import Path
from typing import Any

import numpy as np

from dataset_doctor.models.analysis import AnalysisResult


def analyze_numpy(
    path: Path,
    sample_size: int = 100000
) -> AnalysisResult:
    """
    Analyze NumPy .npy/.npz files with comprehensive quality metrics.
    """
    
    try:
        # Load the array
        if path.suffix == '.npz':
            data = np.load(path, allow_pickle=False)
            # NPZ can contain multiple arrays
            arrays = {k: data[k] for k in data.files}
            data.close()
        else:
            # NPY single array
            arr = np.load(path, allow_pickle=False, mmap_mode='r')
            arrays = {'array': arr}
        
        results = {}
        
        for name, arr in arrays.items():
            # Handle memory mapping for large arrays
            if hasattr(arr, 'shape'):
                shape = arr.shape
                dtype = str(arr.dtype)
                ndim = arr.ndim
                size = arr.size
                
                # For very large arrays, sample for statistics
                if size > sample_size and ndim > 0:
                    # Flatten and sample
                    flat = arr.ravel()
                    indices = np.random.choice(size, sample_size, replace=False)
                    sample = flat[indices]
                else:
                    sample = arr.ravel()
                
                # Basic stats
                info = {
                    "shape": shape,
                    "dtype": dtype,
                    "ndim": ndim,
                    "size": int(size),
                    "nbytes": int(arr.nbytes),
                }
                
                # Numeric statistics (only for numeric dtypes)
                if np.issubdtype(arr.dtype, np.number):
                    # Handle special values
                    info.update({
                        "min": float(np.nanmin(sample)) if not np.all(np.isnan(sample)) else None,
                        "max": float(np.nanmax(sample)) if not np.all(np.isnan(sample)) else None,
                        "mean": float(np.nanmean(sample)) if not np.all(np.isnan(sample)) else None,
                        "std": float(np.nanstd(sample)) if not np.all(np.isnan(sample)) else None,
                        "median": float(np.nanmedian(sample)) if not np.all(np.isnan(sample)) else None,
                    })
                    
                    # Count special values
                    if np.issubdtype(arr.dtype, np.floating):
                        info.update({
                            "nan_count": int(np.isnan(arr).sum()),
                            "inf_count": int(np.isinf(arr).sum()),
                            "pos_inf_count": int(np.isposinf(arr).sum()),
                            "neg_inf_count": int(np.isneginf(arr).sum()),
                            "zero_count": int((arr == 0).sum()),
                            "negative_count": int((arr < 0).sum()),
                        })
                    elif np.issubdtype(arr.dtype, np.integer):
                        info.update({
                            "zero_count": int((arr == 0).sum()),
                            "negative_count": int((arr < 0).sum()),
                        })
                    
                    # Percentiles
                    if not np.all(np.isnan(sample)):
                        percentiles = np.nanpercentile(sample, [1, 5, 25, 50, 75, 95, 99])
                        info["percentiles"] = {
                            "p1": float(percentiles[0]),
                            "p5": float(percentiles[1]),
                            "p25": float(percentiles[2]),
                            "p50": float(percentiles[3]),
                            "p75": float(percentiles[4]),
                            "p95": float(percentiles[5]),
                            "p99": float(percentiles[6]),
                        }
                
                # For string/object arrays
                elif arr.dtype.kind in ('U', 'S', 'O'):
                    flat = arr.ravel()
                    non_null = flat[flat != ''] if arr.dtype.kind in ('U', 'S') else flat[flat is not None]
                    info.update({
                        "unique": len(np.unique(flat)),
                        "null_count": int((flat == '').sum()) if arr.dtype.kind in ('U', 'S') else int((flat is None).sum()),
                    })
                    if len(non_null) > 0:
                        lengths = np.array([len(str(x)) for x in non_null])
                        info.update({
                            "avg_length": float(lengths.mean()),
                            "min_length": int(lengths.min()),
                            "max_length": int(lengths.max()),
                        })
                
                results[name] = info
            else:
                results[name] = {"error": "Not a valid numpy array"}
        
        return AnalysisResult(
            file_type="NumPy",
            details={
                "format": "NPZ" if path.suffix == '.npz' else "NPY",
                "arrays": results,
            },
        )
    except Exception as e:
        return AnalysisResult(
            file_type="NumPy",
            details={
                "error": str(e),
                "path": str(path),
            },
        )