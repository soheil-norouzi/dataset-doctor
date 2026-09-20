from pathlib import Path

from dataset_doctor.models.dataset import DatasetInfo
from dataset_doctor.models.file import FileInfo


def scan_dataset(
    path: Path
) -> DatasetInfo:
    """
    Scan a dataset directory.
    """

    files = []


    for file in path.rglob("*"):

        if file.is_file():

            files.append(
                FileInfo(
                    path=file,
                    extension=file.suffix.lower(),
                    size=file.stat().st_size,
                )
            )


    return DatasetInfo(
        path=path,
        files=files,
    )