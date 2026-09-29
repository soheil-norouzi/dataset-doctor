"""
Duplicate records: rows that repeat inside one tabular file.

The analyzers count them; this check only decides whether the count matters and
writes the message. Locating the duplicates stays the user's job - removing
rows automatically would be a data modification, not an observation.
"""

from dataset_doctor.models.analysis import ScanResults
from dataset_doctor.models.dataset import DatasetInfo
from dataset_doctor.models.quality import Category, QualityFinding, Severity
from dataset_doctor.quality.base import QualityCheck


class DuplicateRecordsCheck(QualityCheck):
    """Report repeated rows in tabular files."""

    name = "duplicates"
    category = Category.DUPLICATES

    def run(self, dataset: DatasetInfo, analyses: ScanResults) -> list[QualityFinding]:
        findings: list[QualityFinding] = []

        for file, result in analyses:
            if result is None or not result.ok:
                continue  # unreadable files are reported by the integrity check

            duplicate_rows = result.details.get("duplicate_rows")
            duplicate_pct = result.details.get("duplicate_pct")

            if not isinstance(duplicate_rows, int) or not duplicate_rows:
                continue  # only tabular analyzers count duplicates
            if not isinstance(duplicate_pct, (int, float)):
                continue
            if duplicate_pct < self.thresholds.duplicate_pct_warning:
                continue

            severity = (
                Severity.CRITICAL
                if duplicate_pct >= self.thresholds.duplicate_pct_critical
                else Severity.WARNING
            )
            truncated = bool(result.details.get("truncated"))
            scope = " within the analyzed sample" if truncated else ""

            findings.append(
                QualityFinding(
                    message=(
                        f"{duplicate_rows:,} duplicate rows "
                        f"({duplicate_pct}% of the analyzed rows{scope})"
                    ),
                    category=self.category,
                    severity=severity,
                    check=self.name,
                    path=file.path,
                    evidence={
                        "duplicate_rows": duplicate_rows,
                        "duplicate_pct": duplicate_pct,
                        "rows": result.details.get("rows"),
                        "truncated": truncated,
                        "threshold_pct": (
                            self.thresholds.duplicate_pct_critical
                            if severity is Severity.CRITICAL
                            else self.thresholds.duplicate_pct_warning
                        ),
                    },
                )
            )

        return findings
