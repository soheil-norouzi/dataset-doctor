"""
Missing data: the share of a column, field or array that carries nothing.

This is the question researchers ask first, and the reason the analyzers count
empties instead of judging them: the line between "worth a look" and "cannot be
used" is configurable here rather than buried in a CSV parser.
"""

from dataset_doctor.models.analysis import AnalysisResult, ScanResults
from dataset_doctor.models.dataset import DatasetInfo
from dataset_doctor.models.file import FileInfo
from dataset_doctor.models.quality import Category, QualityFinding, Severity
from dataset_doctor.quality.base import QualityCheck
from dataset_doctor.quality.checks._helpers import capped, share_pct, tabular_stats


class MissingValuesCheck(QualityCheck):
    """Report columns, fields and NumPy arrays that are substantially empty."""

    name = "missing_values"
    category = Category.MISSING_DATA

    def run(self, dataset: DatasetInfo, analyses: ScanResults) -> list[QualityFinding]:
        findings: list[QualityFinding] = []

        for file, result in analyses:
            if result is None or not result.ok:
                continue  # a file that could not be read is an integrity finding
            if result.file_type == "NumPy":
                findings.extend(self._arrays(file, result))
                continue
            tabular = tabular_stats(result)
            if tabular is not None:
                noun, unit, stats = tabular
                findings.extend(self._columns(file, noun, unit, stats))

        return findings

    def _columns(self, file: FileInfo, noun: str, unit: str, stats: dict) -> list[QualityFinding]:
        """One finding per affected column, summarised when there are many."""
        threshold = self.thresholds.missing_pct_warning
        affected = [
            (name, info)
            for name, info in stats.items()
            if (info.get("missing_pct") or 0.0) >= threshold
        ]
        if not affected:
            return []

        # Worst first, so a summary names the column that hurts most.
        affected.sort(key=lambda item: item[1].get("missing_pct") or 0.0, reverse=True)
        named, omitted = capped(affected, self.thresholds.max_missing_columns)

        findings = [self._column_finding(file, noun, unit, name, info) for name, info in named]

        if omitted:
            worst_name, worst_info = affected[0]
            findings.append(
                QualityFinding(
                    message=(
                        f"{omitted:,} further {noun}(s) are at or above "
                        f"{threshold}% missing (worst: '{worst_name}' at "
                        f"{worst_info['missing_pct']}%)"
                    ),
                    category=self.category,
                    severity=Severity.WARNING,
                    check=self.name,
                    path=file.path,
                    evidence={
                        "above_threshold": len(affected),
                        "listed": len(named),
                        "worst": {
                            "name": worst_name,
                            "missing_pct": worst_info["missing_pct"],
                        },
                        "threshold_pct": threshold,
                    },
                )
            )
        return findings

    def _column_finding(
        self, file: FileInfo, noun: str, unit: str, name: str, info: dict
    ) -> QualityFinding:
        """Turn one column's missing count into a citable sentence."""
        missing_pct = info["missing_pct"]
        missing = int(info.get("missing") or 0)
        values = int(info.get("values") or 0)
        severity = (
            Severity.CRITICAL
            if missing_pct >= self.thresholds.missing_pct_critical
            else Severity.WARNING
        )

        return QualityFinding(
            message=(
                f"{noun} '{name}' is {missing_pct}% missing "
                f"({missing:,} of {missing + values:,} {unit})"
            ),
            category=self.category,
            severity=severity,
            check=self.name,
            path=file.path,
            evidence={
                "kind": noun,
                "name": name,
                "missing_values": missing,
                "values": missing + values,
                "missing_pct": missing_pct,
                "threshold_pct": (
                    self.thresholds.missing_pct_critical
                    if severity is Severity.CRITICAL
                    else self.thresholds.missing_pct_warning
                ),
            },
        )

    def _arrays(self, file: FileInfo, result: AnalysisResult) -> list[QualityFinding]:
        """NaN count and array size come from the NumPy analyzer as they are."""
        findings: list[QualityFinding] = []

        for name, info in (result.details.get("arrays") or {}).items():
            nan_count = info.get("nan_count")
            size = info.get("size") or 0
            if not isinstance(nan_count, int) or not nan_count or size <= 0:
                continue

            nan_pct = share_pct(nan_count, size)
            if nan_pct < self.thresholds.missing_pct_warning:
                continue

            severity = (
                Severity.CRITICAL
                if nan_pct >= self.thresholds.missing_pct_critical
                else Severity.WARNING
            )
            findings.append(
                QualityFinding(
                    message=(
                        f"array '{name}' holds {nan_count:,} NaN values ({nan_pct}% of {size:,})"
                    ),
                    category=self.category,
                    severity=severity,
                    check=self.name,
                    path=file.path,
                    evidence={
                        "kind": "array",
                        "name": name,
                        "nan_count": nan_count,
                        "values": size,
                        "missing_pct": nan_pct,
                        "threshold_pct": (
                            self.thresholds.missing_pct_critical
                            if severity is Severity.CRITICAL
                            else self.thresholds.missing_pct_warning
                        ),
                    },
                )
            )

        return findings
