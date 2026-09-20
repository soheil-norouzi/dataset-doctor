from pathlib import Path

from dataset_doctor.models.dataset import DatasetInfo

def scan_dataset(
    path: Path
) -> DatasetInfo:
    """
    Scan a dataset directory.
    """

    total_files = 0
    total_size = 0


    for file in path.rglob("*"): # Recursively scan the dataset directory.

        if file.is_file():

            total_files += 1 # Count the number of files.
            total_size += file.stat().st_size # Count the total size of the files.


    return DatasetInfo(
        path=path,
        total_files=total_files,
        total_size=total_size,
    )