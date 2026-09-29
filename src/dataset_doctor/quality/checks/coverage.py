"""
Coverage: how much of the dataset Dataset Doctor could actually look inside.

When most files cannot be analyzed, every other number in the report describes
a minority of the data. Saying so is part of being trustworthy instead of
listing findings as if they covered the whole dataset.
"""

from dataset_doctor.models.analysis import ScanResults
from dataset_doctor.models.dataset import DatasetInfo
from dataset_doctor.models.quality import Category, QualityFinding, Severity
from dataset_doctor.quality.base import QualityCheck
from dataset_doctor.quality.checks._helpers import share_pct


class CoverageCheck(QualityCheck):
    """Report datasets that are empty or mostly unanalyzable."""

    name = "coverage"
    category = Category.COVERAGE

    def run(self, dataset: DatasetInfo, analyses: ScanResults) -> list[QualityFinding]:
        if dataset.total_files == 0:
            return [
                QualityFinding(
                    message="dataset contains no files",
                    category=self.category,
                    severity=Severity.CRITICAL,
                    check=self.name,
                    evidence={"path": str(dataset.path)},
                )
            ]

        analyzable = [file for file, result in analyses if result is not None]
        share = share_pct(len(analyzable), dataset.total_files)
        threshold = round(self.thresholds.min_analyzable_share * 100, 2)

        if dataset.total_files < self.thresholds.coverage_min_files:
            # Small folders legitimately mix in notes, scripts and leftovers.
            return []

        if share >= threshold:
            if share == 100.0:
                return [
                    QualityFinding(
                        message=f"all {dataset.total_files:,} files could be analyzed",
                        category=self.category,
                        severity=Severity.INFO,
                        check=self.name,
                        evidence={"files": dataset.total_files},
                    )
                ]
            return []

        unsupported = sorted(
            {file.extension or "(none)" for file, result in analyses if result is None}
        )
        return [
            QualityFinding(
                message=(
                    f"only {len(analyzable):,} of {dataset.total_files:,} files "
                    f"({share}%) could be analyzed, so this report covers part of "
                    "the dataset"
                ),
                category=self.category,
                severity=Severity.WARNING,
                check=self.name,
                evidence={
                    "analyzable_files": len(analyzable),
                    "files": dataset.total_files,
                    "share_pct": share,
                    "unsupported_extensions": unsupported,
                    "threshold_pct": threshold,
                },
            )
        ]
