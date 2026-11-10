"""
Filesystem scanning: turn a directory into a DatasetInfo.

This module never interprets file contents; it only discovers what is there.
It also applies the user's ``--exclude`` patterns, because deciding which files
belong to a dataset is part of discovering it - doing it later would mean
stat-ing files the user asked us to ignore.
"""

from pathlib import Path, PurePosixPath
from typing import Sequence

from dataset_doctor.models.dataset import DatasetInfo, ExcludedFile
from dataset_doctor.models.file import FileInfo
from dataset_doctor.scanner.excludes import match_exclude, normalize_patterns


def scan_dataset(path: Path, exclude: Sequence[str] = ()) -> DatasetInfo:
    """
    Discover every file below ``path`` that the exclude patterns keep.

    Raises ``FileNotFoundError``/``NotADirectoryError`` instead of quietly
    returning an empty dataset, so "this directory is empty" and "this path
    does not exist" cannot be confused in a report.

    Excluded files are recorded with the pattern that matched them rather than
    dropped silently: the report has to be able to say how much of the folder it
    describes. Filtering happens before ``stat()``, so a large ignored folder
    costs a directory walk but no per-file work.

    Files come back in a stable order (sorted by path) so that two runs over
    the same directory produce identical reports.
    """
    path = Path(path)

    if not path.exists():
        raise FileNotFoundError(f"dataset path does not exist: {path}")
    if not path.is_dir():
        raise NotADirectoryError(f"dataset path is not a directory: {path}")

    patterns = normalize_patterns(exclude)
    files: list[FileInfo] = []
    excluded: list[ExcludedFile] = []

    # ``rglob("*")`` walks subdirectories as well, and ``sorted()`` keeps the
    # order stable so two runs over the same folder produce identical reports.
    # ``is_file()`` filters out directories and broken symlinks: neither has
    # contents to analyze.
    for entry in sorted(path.rglob("*")):
        if not entry.is_file():
            continue

        relative = PurePosixPath(entry.relative_to(path).as_posix())
        pattern = match_exclude(relative, patterns)
        if pattern is not None:
            excluded.append(ExcludedFile(path=entry, pattern=pattern))
            continue

        files.append(
            FileInfo(
                path=entry,
                # Lowercase once, here, so ".CSV" and ".csv" are the same format
                # for every lookup downstream (registry, reports, tests).
                extension=entry.suffix.lower(),
                size=entry.stat().st_size,
            )
        )

    return DatasetInfo(
        path=path,
        files=files,
        excluded=excluded,
        exclude_patterns=patterns,
    )
