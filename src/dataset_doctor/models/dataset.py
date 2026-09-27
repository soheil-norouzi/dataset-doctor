from dataclasses import dataclass
from pathlib import Path

from dataset_doctor.models.file import FileInfo


@dataclass
class DatasetInfo:
    """
    Information about a dataset.
    """

    path: Path
    files: list[FileInfo]  # The list of files in the dataset.

    @property
    def total_files(self) -> int:
        return len(self.files)  # The total number of files in the dataset.

    @property
    def total_size(self) -> int:
        return sum(file.size for file in self.files)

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
