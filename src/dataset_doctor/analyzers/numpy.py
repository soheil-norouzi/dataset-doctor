"""
Analyzer for NumPy files: ``.npy`` single arrays and ``.npz`` archives.
"""

from pathlib import Path
from typing import Any

import numpy as np

from dataset_doctor.analyzers._helpers import error_result, native, safe_pct
from dataset_doctor.models.analysis import AnalysisResult

FILE_TYPE = "NumPy"

#: Percentiles reported for numeric arrays.
PERCENTILES = (1, 5, 25, 50, 75, 95, 99)

#: String-like array kinds: unicode, bytes and Python objects.
STRING_KINDS = {"U", "S", "O"}

#: Only NumPy data files are loaded, so failures are I/O or format problems.
LOAD_ERRORS = (OSError, ValueError)


def analyze_numpy(path: Path, sample_size: int = 100_000) -> AnalysisResult:
    """
    Analyze a ``.npy`` array or an ``.npz`` archive of arrays.

    Large arrays are described through a deterministic strided sample, so the
    numbers are reproducible between runs. ``sampled`` says whether the spread
    statistics come from a sample; the counts of special values (NaN, infinity)
    are always exact because they are taken from the whole array.
    """
    path = Path(path)

    try:
        arrays = _load_arrays(path)
    except LOAD_ERRORS as error:
        return error_result(FILE_TYPE, error)

    described: dict[str, dict[str, Any]] = {}
    warnings: list[str] = []

    for name, array in arrays.items():
        info, array_warnings = _describe(array, sample_size)
        described[name] = info
        warnings.extend(f"array '{name}': {warning}" for warning in array_warnings)

    return AnalysisResult(
        file_type=FILE_TYPE,
        details={
            "format": "NPZ" if path.suffix.lower() == ".npz" else "NPY",
            "array_count": len(described),
            "arrays": described,
        },
        warnings=warnings,
    )


def _load_arrays(path: Path) -> dict[str, np.ndarray]:
    """
    Read the array(s) held in a file.

    ``allow_pickle=False`` keeps loading a data file safe (no arbitrary code
    execution) and a ``.npy`` file is memory mapped, so a huge array does not
    have to be copied into RAM just to be measured.
    """
    if path.suffix.lower() == ".npz":
        # The context manager closes the underlying zip archive again.
        with np.load(path, allow_pickle=False) as archive:
            return {name: archive[name] for name in archive.files}
    return {"array": np.load(path, allow_pickle=False, mmap_mode="r")}


def _describe(array: np.ndarray, sample_size: int) -> tuple[dict[str, Any], list[str]]:
    """Describe one array: shape, dtype, spread and special values."""
    warnings: list[str] = []
    # Statistics are computed on a flat view, so the shape does not affect them.
    # A 0-d array flattens to one value rather than to nothing.
    flat = array.reshape(-1) if array.ndim else array.reshape(1)
    sampled = sample_size > 0 and flat.size > sample_size
    sample = _strided_sample(flat, sample_size) if sampled else flat

    info: dict[str, Any] = {
        "shape": native(array.shape),
        "dtype": str(array.dtype),
        "ndim": int(array.ndim),
        "size": int(array.size),
        "nbytes": int(array.nbytes),
        "sampled": sampled,
        "sample_size": int(sample.size) if sampled else None,
    }

    if array.size == 0:
        warnings.append("contains no elements")
        return info, warnings

    # ``array`` and ``sample`` are passed separately on purpose: special-value
    # counts must be exact, while percentiles must not require touching every
    # element of a multi-gigabyte array.
    if _has_distribution(array.dtype):
        info.update(_numeric_stats(array, sample))
        if info["nan_count"]:
            warnings.append(f"contains {info['nan_count']:,} NaN value(s)")
        if info["inf_count"]:
            warnings.append(f"contains {info['inf_count']:,} infinite value(s)")
    elif array.dtype == np.bool_:
        true_count = int(array.sum())
        info.update({"true_count": true_count, "false_count": int(array.size) - true_count})
    elif array.dtype.kind in STRING_KINDS:
        info.update(_string_stats(sample.tolist()))
        if info["empty_count"]:
            warnings.append(f"contains {info['empty_count']:,} empty value(s)")
    elif np.issubdtype(array.dtype, np.datetime64):
        info.update({"min": str(array.min()), "max": str(array.max())})

    return info, warnings


def _has_distribution(dtype: np.dtype) -> bool:
    """Whether min/max/mean/percentiles are meaningful for a dtype."""
    if not np.issubdtype(dtype, np.number):
        return False
    return not np.issubdtype(dtype, np.complexfloating)


def _numeric_stats(array: np.ndarray, sample: np.ndarray) -> dict[str, Any]:
    """
    Spread of a numeric array.

    Mean, standard deviation and percentiles are computed on the finite values
    of the sample, so a single NaN cannot turn every statistic into NaN.
    """
    stats: dict[str, Any] = {
        "nan_count": 0,
        "inf_count": 0,
        "zero_count": int((array == 0).sum()),
        "negative_count": int((array < 0).sum()),
    }

    if np.issubdtype(array.dtype, np.floating):
        stats["nan_count"] = int(np.isnan(array).sum())
        stats["inf_count"] = int(np.isinf(array).sum())

    finite = sample[np.isfinite(sample)] if sample.dtype.kind == "f" else sample
    if finite.size == 0:
        stats.update(
            {
                "min": None,
                "max": None,
                "mean": None,
                "std": None,
                "median": None,
                "percentiles": {},
            }
        )
        return stats

    stats.update(
        {
            "min": native(finite.min()),
            "max": native(finite.max()),
            "mean": round(float(finite.mean()), 4),
            "std": round(float(finite.std()), 4) if finite.size > 1 else 0.0,
            "median": native(np.median(finite)),
            "percentiles": {
                f"p{percent}": native(value)
                for percent, value in zip(
                    PERCENTILES, np.percentile(finite, PERCENTILES), strict=True
                )
            },
        }
    )
    return stats


def _string_stats(values: list[Any]) -> dict[str, Any]:
    """Describe string/object arrays: uniqueness, empties and value lengths."""
    empty = sum(1 for value in values if _is_empty(value))
    lengths = [len(str(value)) for value in values if not _is_empty(value)]

    return {
        "unique": len({repr(value) for value in values}),
        "empty_count": empty,
        "empty_pct": safe_pct(empty, len(values)),
        "avg_length": round(float(np.mean(lengths)), 2) if lengths else None,
        "min_length": int(min(lengths)) if lengths else None,
        "max_length": int(max(lengths)) if lengths else None,
    }


def _is_empty(value: Any) -> bool:
    """Whether a string-like value carries nothing (``None``, ``""``, ``b""``)."""
    if value is None:
        return True
    if isinstance(value, (str, bytes, np.str_, np.bytes_)):
        return len(value) == 0
    return False


def _strided_sample(flat: np.ndarray, sample_size: int) -> np.ndarray:
    """
    Take at most ``sample_size`` values spread evenly across ``flat``.

    Striding (instead of a random choice) keeps reports reproducible: the same
    file always produces the same numbers, which is what makes them citable.
    """
    step = max(1, flat.size // sample_size)
    return flat[::step][:sample_size]
