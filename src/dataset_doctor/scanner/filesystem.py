"""
Filesystem scanning: turn a directory into a DatasetInfo.

This module never interprets file contents; it only discovers what is there.
"""

from pathlib import Path

from dataset_doctor.models.dataset import DatasetInfo
from dataset_doctor.models.file import FileInfo


def scan_dataset(path: Path) -> DatasetInfo:
    """
    Discover every file below ``path``.

    Raises ``FileNotFoundError``/``NotADirectoryError`` instead of quietly
    returning an empty dataset, so "this directory is empty" and "this path
    does not exist" cannot be confused in a report.

    Files come back in a stable order (sorted by path) so that two runs over
    the same directory produce identical reports.
    """
    path = Path(path)

    if not path.exists():
        raise FileNotFoundError(f"dataset path does not exist: {path}")
    if not path.is_dir():
        raise NotADirectoryError(f"dataset path is not a directory: {path}")

    # ``rglob("*")`` walks subdirectories as well, and ``sorted()`` keeps the
    # order stable so two runs over the same folder produce identical reports.
    # ``is_file()`` filters out directories and broken symlinks: neither has
    # contents to analyze.
    files = [
        FileInfo(
            path=file,
            # Lowercase once, here, so ".CSV" and ".csv" are the same format for
            # every lookup downstream (registry, reports, tests).
            extension=file.suffix.lower(),
            size=file.stat().st_size,
        )
        for file in sorted(path.rglob("*"))
        if file.is_file()
    ]

    return DatasetInfo(
        path=path,
        files=files,
    )
