"""The contract every quality check follows."""

from abc import ABC, abstractmethod

from dataset_doctor.models.analysis import ScanResults
from dataset_doctor.models.dataset import DatasetInfo
from dataset_doctor.models.quality import Category, QualityFinding
from dataset_doctor.quality.config import QualityThresholds


class QualityCheck(ABC):
    """
    One quality theme.

    A check receives everything the analyzers measured and returns findings; it
    never opens a file itself. That keeps the expensive I/O in a single pass,
    makes checks deterministic, and makes them testable with hand-written
    analyses instead of fixture files.
    """

    #: Stable identifier: it appears in findings, tests and the JSON report.
    name: str
    #: Theme this check reports under.
    category: Category

    def __init__(self, thresholds: QualityThresholds) -> None:
        self.thresholds = thresholds

    @abstractmethod
    def run(self, dataset: DatasetInfo, analyses: ScanResults) -> list[QualityFinding]:
        """Return every finding this check can support with evidence."""

    def __repr__(self) -> str:
        return f"{type(self).__name__}(name={self.name!r})"
