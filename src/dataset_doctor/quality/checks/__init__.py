"""The quality checks Dataset Doctor ships with."""

from dataset_doctor.quality.base import QualityCheck
from dataset_doctor.quality.checks.class_balance import ClassBalanceCheck
from dataset_doctor.quality.checks.consistency import ImageConsistencyCheck
from dataset_doctor.quality.checks.coverage import CoverageCheck
from dataset_doctor.quality.checks.duplicates import DuplicateRecordsCheck
from dataset_doctor.quality.checks.files import FileIntegrityCheck
from dataset_doctor.quality.checks.metadata import MetadataCheck
from dataset_doctor.quality.checks.missing_values import MissingValuesCheck
from dataset_doctor.quality.config import QualityThresholds


def default_checks(
    thresholds: QualityThresholds, label_column: str | None = None
) -> tuple[QualityCheck, ...]:
    """
    Every check, in a fixed order.

    Registration is explicit rather than discovered by magic: the order is part
    of the report, and adding a check should be a deliberate one-line change
    that a reviewer can see.

    ``ClassBalanceCheck`` is only registered when the user named a label column.
    Without one there is nothing to balance, and guessing a label column would
    be the kind of silent assumption the rest of the tool refuses to make.
    """
    checks: list[QualityCheck] = [
        FileIntegrityCheck(thresholds),
        MissingValuesCheck(thresholds),
        DuplicateRecordsCheck(thresholds),
        ImageConsistencyCheck(thresholds),
        MetadataCheck(thresholds),
        CoverageCheck(thresholds),
    ]
    if label_column:
        # After duplicates: the order is for readers, and related observations
        # sit together before the engine sorts by severity.
        checks.insert(3, ClassBalanceCheck(thresholds, label_column))
    return tuple(checks)


__all__ = [
    "ClassBalanceCheck",
    "CoverageCheck",
    "DuplicateRecordsCheck",
    "FileIntegrityCheck",
    "ImageConsistencyCheck",
    "MetadataCheck",
    "MissingValuesCheck",
    "QualityCheck",
    "default_checks",
]
