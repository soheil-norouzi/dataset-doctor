"""
Analyzer registry and dispatcher.

The registry answers "which analyzer understands this file?" and the dispatcher
is the single entry point the command layer talks to. Analyzers are never
called directly by commands, so the failure policy (report it, do not raise)
lives in exactly one place.
"""

import inspect
from functools import lru_cache
from pathlib import Path
from typing import Callable

from dataset_doctor.analyzers._helpers import error_result
from dataset_doctor.analyzers.csv import analyze_csv
from dataset_doctor.analyzers.image import analyze_image
from dataset_doctor.analyzers.json import analyze_json
from dataset_doctor.analyzers.numpy import analyze_numpy
from dataset_doctor.models.analysis import AnalysisResult

Analyzer = Callable[..., AnalysisResult]

#: Extension -> analyzer. Keys are lowercase, matching ``FileInfo.extension``.
ANALYZERS: dict[str, Analyzer] = {
    ".csv": analyze_csv,
    ".tsv": analyze_csv,
    ".tab": analyze_csv,
    ".json": analyze_json,
    ".jsonl": analyze_json,
    ".ndjson": analyze_json,
    ".png": analyze_image,
    ".jpg": analyze_image,
    ".jpeg": analyze_image,
    ".tif": analyze_image,
    ".tiff": analyze_image,
    ".bmp": analyze_image,
    ".webp": analyze_image,
    ".npy": analyze_numpy,
    ".npz": analyze_numpy,
}


def supported_extensions() -> list[str]:
    """Every analyzable extension, sorted so that output is stable."""
    return sorted(ANALYZERS)


def is_supported(extension: str) -> bool:
    """Whether an extension (with or without dot, any case) can be analyzed."""
    return _normalize(extension) in ANALYZERS


def get_analyzer(extension: str) -> Analyzer | None:
    """Return the analyzer for an extension, or ``None`` when unsupported."""
    return ANALYZERS.get(_normalize(extension))


def analyze_file(path: Path, sample_size: int = 1000) -> AnalysisResult | None:
    """
    Analyze a single file through the analyzer that matches its extension.

    Returns ``None`` when no analyzer understands the file type, and a result
    with ``error`` set when analysis failed. Analyzers are not supposed to
    raise; the guard here makes sure that a surprise in one file still cannot
    abort the scan of an entire dataset.
    """
    path = Path(path)
    analyzer = get_analyzer(path.suffix.lower())
    if analyzer is None:
        return None

    try:
        if _accepts_sample_size(analyzer):
            return analyzer(path, sample_size=sample_size)
        return analyzer(path)
    except Exception as error:  # one bad file must not stop the whole dataset
        return error_result(path.suffix.lstrip(".").upper() or "Unknown", error)


@lru_cache(maxsize=None)
def _accepts_sample_size(analyzer: Analyzer) -> bool:
    """
    Whether an analyzer can be limited to a sample.

    Not every analyzer has rows to sample (images do not), so the dispatcher
    inspects the signature instead of passing the argument and hoping for the
    best - which used to turn unrelated ``TypeError``s into silent retries.
    """
    return "sample_size" in inspect.signature(analyzer).parameters


def _normalize(extension: str) -> str:
    """Accept ``csv``, ``.CSV`` and ``.csv`` alike."""
    extension = extension.strip().lower()
    return extension if extension.startswith(".") else f".{extension}"


__all__ = [
    "ANALYZERS",
    "Analyzer",
    "analyze_csv",
    "analyze_file",
    "analyze_image",
    "analyze_json",
    "analyze_numpy",
    "get_analyzer",
    "is_supported",
    "supported_extensions",
]
