from dataclasses import dataclass
from pathlib import Path


@dataclass
class FileInfo:
    """
    Information about a single dataset file.
    """

    path: Path
    extension: str
    size: int