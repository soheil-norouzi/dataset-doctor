"""Run the quality checks and collect what they found."""

from typing import Sequence

from dataset_doctor.models.analysis import ScanResults
from dataset_doctor.models.dataset import DatasetInfo
from dataset_doctor.models.quality import (
    SEVERITY_ORDER,
    Category,
    QualityFinding,
    QualityReport,
    Severity,
)
from dataset_doctor.quality.base import QualityCheck
from dataset_doctor.quality.checks import default_checks
from dataset_doctor.quality.config import QualityThresholds


class QualityEngine:
    """
    Coordinates the checks.

    It knows *which* checks exist and in what order they run, and nothing about
    CSV, images or duplicates themselves. Both the checks and the thresholds are
    injectable, so tests can exercise one check (or one threshold) at a time.
    """

    def __init__(
        self,
        checks: Sequence[QualityCheck] | None = None,
        thresholds: QualityThresholds | None = None,
        label_column: str | None = None,
    ) -> None:
        self.thresholds = thresholds or QualityThresholds()
        self.label_column = label_column
        self.checks: tuple[QualityCheck, ...] = (
            tuple(checks) if checks is not None else default_checks(self.thresholds, label_column)
        )

    def evaluate(self, dataset: DatasetInfo, analyses: ScanResults) -> QualityReport:
        """
        Run every check and return one ordered report.

        A check that raises does not take the other checks' findings down with
        it: the failure becomes a critical ``INTERNAL`` finding naming the check,
        which is the same policy the analyzers follow (report it, do not raise).
        """
        findings: list[QualityFinding] = []

        for check in self.checks:
            try:
                findings.extend(check.run(dataset, analyses))
            except Exception as error:  # one broken check must not hide the rest
                findings.append(
                    QualityFinding(
                        message=(
                            f"quality check '{check.name}' failed: {type(error).__name__}: {error}"
                        ),
                        category=Category.INTERNAL,
                        severity=Severity.CRITICAL,
                        check=check.name,
                        evidence={"check": check.name, "error": type(error).__name__},
                    )
                )

        return QualityReport(tuple(sorted(findings, key=_order)))


def evaluate(
    dataset: DatasetInfo,
    analyses: ScanResults,
    thresholds: QualityThresholds | None = None,
    label_column: str | None = None,
) -> QualityReport:
    """Convenience wrapper for the common case: default checks, default thresholds."""
    return QualityEngine(thresholds=thresholds, label_column=label_column).evaluate(
        dataset, analyses
    )


def _order(finding: QualityFinding) -> tuple[int, str, str, str]:
    """Most urgent first, then a stable order so two runs produce one report."""
    return (
        SEVERITY_ORDER[finding.severity],
        str(finding.category),
        str(finding.path or ""),
        finding.message,
    )
