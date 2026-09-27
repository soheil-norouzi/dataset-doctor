from dataclasses import dataclass
from pathlib import Path


@dataclass
class FileInfo:
    """
    Information about a single dataset file.
    """

    path: Path
    extension: str  # lowercase and including the dot, "" when there is none
    size: int  # size in bytes, exactly as the filesystem reports it
