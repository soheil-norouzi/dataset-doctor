from dataclasses import dataclass
from pathlib import Path

@dataclass
class DatasetInfo:
    """
    Basic information about a dataset.
    """
    path: Path # The path to the dataset.
    
    total_files: int # The total number of files in the dataset.
    
    total_size: int # The total size of the dataset.
    