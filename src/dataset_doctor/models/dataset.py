from dataclasses import dataclass, field
from pathlib import Path

from dataset_doctor.models.file import FileInfo


@dataclass(frozen=True)
class ExcludedFile:
    """
    A file the user asked the scan to leave out, and the pattern that matched it.

    The pattern is kept next to the path on purpose: when a pattern is broader
    than intended (``*.csv`` excluding the labels file), the report has to be
    able to name the rule that removed it. "Some files were excluded" would not
    be enough to debug.
    """

    path: Path
    pattern: str


@dataclass
class DatasetInfo:
    """
    Information about a dataset.

    ``files`` is the dataset as the report describes it: the files that were not
    excluded. ``excluded`` keeps what the ``--exclude`` patterns removed, so the
    report can state its own scope instead of silently reporting a subset.
    """

    path: Path
    files: list[FileInfo]  # The list of files in the dataset.
    excluded: list[ExcludedFile] = field(default_factory=list)
    exclude_patterns: tuple[str, ...] = ()

    @property
    def total_files(self) -> int:
        return len(self.files)  # The total number of files in the dataset.

    @property
    def total_size(self) -> int:
        return sum(file.size for file in self.files)

    @property
    def excluded_count(self) -> int:
        """How many files the exclude patterns removed from this dataset."""
        return len(self.excluded)

    @property
    def files_on_disk(self) -> int:
        """Every file below the dataset root, included and excluded alike."""
        return self.total_files + self.excluded_count

    @property
    def unmatched_patterns(self) -> tuple[str, ...]:
        """
        Patterns that removed no file, usually because they are too narrow.

        ``raw/*`` does not reach ``raw/2024/x.csv`` (``**`` does), and a typo
        excludes nothing. Reporting these turns a silent no-op into a hint.
        """
        matched = {item.pattern for item in self.excluded}
        return tuple(pattern for pattern in self.exclude_patterns if pattern not in matched)

    @property
    def format_breakdown(self) -> dict[str, tuple[int, int]]:
        """
        File count and total size per extension, e.g. {".csv": (3, 1024)}.

        Derived on demand like ``total_files``/``total_size``, so it can never
        disagree with ``files``.
        """
        breakdown: dict[str, tuple[int, int]] = {}

        for file in self.files:
            count, size = breakdown.get(file.extension, (0, 0))
            breakdown[file.extension] = (count + 1, size + file.size)

        return breakdown
