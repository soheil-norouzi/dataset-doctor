from dataclasses import dataclass
from pathlib import Path
from dataset_doctor.models.file import FileInfo

@dataclass
class DatasetInfo:
    """
    Information about a dataset.
    """

    path: Path 
    files: list[FileInfo] # The list of files in the dataset.

    @property
    def total_files(self) -> int:
        return len(self.files) # The total number of files in the dataset.

    @property
    def total_size(self) -> int:
        return sum(
            file.size
            for file in self.files
        )
    