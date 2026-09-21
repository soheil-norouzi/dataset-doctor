from dataclasses import dataclass


@dataclass
class AnalysisResult:
    """
    Result of analyzing a file.
    """

    file_type: str
    details: dict
    