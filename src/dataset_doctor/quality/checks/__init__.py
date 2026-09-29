"""The quality checks Dataset Doctor ships with."""

from dataset_doctor.quality.base import QualityCheck
from dataset_doctor.quality.checks.consistency import ImageConsistencyCheck
from dataset_doctor.quality.checks.coverage import CoverageCheck
from dataset_doctor.quality.checks.duplicates import DuplicateRecordsCheck
from dataset_doctor.quality.checks.files import FileIntegrityCheck
from dataset_doctor.quality.checks.metadata import MetadataCheck
from dataset_doctor.quality.checks.missing_values import MissingValuesCheck
from dataset_doctor.quality.config import QualityThresholds


def default_checks(thresholds: QualityThresholds) -> tuple[QualityCheck, ...]:
    """
    Every check, in a fixed order.

    Registration is explicit rather than discovered by magic: the order is part
    of the report, and adding a check should be a deliberate one-line change
    that a reviewer can see.
    """
    return (
        FileIntegrityCheck(thresholds),
        MissingValuesCheck(thresholds),
        DuplicateRecordsCheck(thresholds),
        ImageConsistencyCheck(thresholds),
        MetadataCheck(thresholds),
        CoverageCheck(thresholds),
    )


__all__ = [
    "CoverageCheck",
    "DuplicateRecordsCheck",
    "FileIntegrityCheck",
    "ImageConsistencyCheck",
    "MetadataCheck",
    "MissingValuesCheck",
    "QualityCheck",
    "default_checks",
]
