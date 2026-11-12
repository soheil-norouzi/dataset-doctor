"""
Label balance: how many examples each class in the label column holds.

A label column that is 98% one class still has two classes, but training and
evaluating on it needs care. The analyzers count the values; this check turns
the counts into an observation. It never decides whether an imbalance is a
problem - prevalence can be the point of a study - so the line is a configurable
threshold, not a verdict.
"""

from typing import Any

from dataset_doctor.models.analysis import ScanResults
from dataset_doctor.models.dataset import DatasetInfo
from dataset_doctor.models.file import FileInfo
from dataset_doctor.models.quality import (
    SEVERITY_ORDER,
    Category,
    QualityFinding,
    Severity,
)
from dataset_doctor.quality.base import QualityCheck
from dataset_doctor.quality.checks._helpers import capped, share_pct, tabular_stats
from dataset_doctor.quality.config import QualityThresholds

#: How many class counts a finding quotes in its sentence. The full distribution
#: stays in evidence; the message has to stay readable at any class count.
MAX_CLASSES_IN_MESSAGE = 4

#: Longest class value printed in a sentence. A free-text label is not a class
#: name, and one long value should not turn the finding into a paragraph.
MAX_VALUE_LENGTH = 40


class ClassBalanceCheck(QualityCheck):
    """
    Report the class distribution of the column the user nominated.

    The check is only registered when ``--label-column`` is given: without a
    name there is no label to balance, and guessing one would be exactly the
    kind of assumption this tool avoids.
    """

    name = "class_balance"
    category = Category.CLASS_BALANCE

    def __init__(self, thresholds: QualityThresholds, label_column: str | None) -> None:
        super().__init__(thresholds)
        self.label_column = label_column

    def run(self, dataset: DatasetInfo, analyses: ScanResults) -> list[QualityFinding]:
        if not self.label_column:
            return []

        findings: list[QualityFinding] = []
        columns: set[str] = set()
        tabular_files = 0

        for file, result in analyses:
            if result is None or not result.ok:
                continue  # a file that could not be read is an integrity finding

            tabular = tabular_stats(result)
            if tabular is None:
                continue
            noun, _, stats = tabular
            tabular_files += 1
            columns.update(str(name) for name in stats)

            info = stats.get(self.label_column)
            if info is None:
                continue

            findings.append(self._file_finding(file, noun, info))

        if not findings:
            return [self._missing_column(tabular_files, columns)]

        # Most urgent first, so the cap names the files that need attention
        # rather than the first ones alphabetically.
        findings.sort(key=lambda finding: SEVERITY_ORDER[finding.severity])
        named, omitted = capped(findings, self.thresholds.max_named_files)
        if omitted:
            named.append(self._omitted_finding(findings, named, omitted))
        return named

    def _file_finding(self, file: FileInfo, noun: str, info: dict[str, Any]) -> QualityFinding:
        """One file's distribution, or an explanation of why it was not counted."""
        missing = int(info.get("missing") or 0)
        present = int(info.get("values") or 0)
        counts = info.get("value_counts")

        if present == 0:
            return QualityFinding(
                message=(
                    f"label {noun} '{self.label_column}' has no present values, "
                    "so class balance could not be assessed"
                ),
                category=self.category,
                severity=Severity.INFO,
                check=self.name,
                path=file.path,
                evidence={
                    "label_column": self.label_column,
                    "kind": noun,
                    "labels": 0,
                    "missing_labels": missing,
                    "reason": "no_values",
                },
            )

        if not counts:
            unique = int(info.get("unique") or 0)
            return QualityFinding(
                message=(
                    f"label {noun} '{self.label_column}' holds {unique:,} distinct value(s); "
                    "class balance was not assessed because they are not a small set "
                    "of scalar classes"
                ),
                category=self.category,
                severity=Severity.INFO,
                check=self.name,
                path=file.path,
                evidence={
                    "label_column": self.label_column,
                    "kind": noun,
                    "labels": present,
                    "missing_labels": missing,
                    "unique": unique,
                    "reason": "not_counted",
                },
            )

        total = sum(int(item["count"]) for item in counts)
        largest, smallest = counts[0], counts[-1]
        majority_pct = share_pct(int(largest["count"]), total)
        severity = self._severity(majority_pct)
        threshold = (
            self.thresholds.class_balance_pct_critical
            if severity is Severity.CRITICAL
            else self.thresholds.class_balance_pct_warning
        )

        counted = f"{total:,} present label(s)" if missing else f"{total:,} labels"
        if len(counts) == 1:
            message = (
                f"label {noun} '{self.label_column}' holds a single class: "
                f"{self._class_line(largest, total)} out of {counted}"
            )
        elif len(counts) <= MAX_CLASSES_IN_MESSAGE:
            distribution = ", ".join(self._class_line(item, total) for item in counts)
            message = (
                f"label {noun} '{self.label_column}' holds {len(counts)} classes "
                f"among {counted}: {distribution}"
            )
        else:
            message = (
                f"label {noun} '{self.label_column}' holds {len(counts)} classes "
                f"among {counted}; the largest is {self._class_line(largest, total)} "
                f"and the smallest is {self._class_line(smallest, total)}"
            )

        return QualityFinding(
            message=message,
            category=self.category,
            severity=severity,
            check=self.name,
            path=file.path,
            evidence={
                "label_column": self.label_column,
                "kind": noun,
                "classes": len(counts),
                "labels": total,
                "missing_labels": missing,
                "majority": self._summary(largest, total),
                "minority": self._summary(smallest, total),
                "threshold_pct": threshold,
                "distribution": counts,
            },
        )

    def _severity(self, majority_pct: float) -> Severity:
        if majority_pct >= self.thresholds.class_balance_pct_critical:
            return Severity.CRITICAL
        if majority_pct >= self.thresholds.class_balance_pct_warning:
            return Severity.WARNING
        return Severity.INFO

    @staticmethod
    def _summary(item: dict[str, Any], total: int) -> dict[str, Any]:
        return {
            "value": item["value"],
            "count": int(item["count"]),
            "pct": share_pct(int(item["count"]), total),
        }

    @staticmethod
    def _class_line(item: dict[str, Any], total: int) -> str:
        pct = share_pct(int(item["count"]), total)
        return f"{_quote(item['value'])} {int(item['count']):,} ({pct}%)"

    def _omitted_finding(
        self, findings: list[QualityFinding], named: list[QualityFinding], omitted: int
    ) -> QualityFinding:
        """Summarise files the cap left out, keeping their worst severity."""
        rest = findings[len(named) :]
        severity = min((finding.severity for finding in rest), key=SEVERITY_ORDER.__getitem__)
        flagged = sum(1 for finding in rest if finding.severity is not Severity.INFO)
        detail = ""
        if flagged:
            verb = "exceeds" if flagged == 1 else "exceed"
            detail = f"; {flagged:,} of them {verb} the warning threshold"

        return QualityFinding(
            message=(
                f"{omitted:,} further file(s) were assessed for label "
                f"'{self.label_column}' balance{detail}"
            ),
            category=self.category,
            severity=severity,
            check=self.name,
            evidence={
                "label_column": self.label_column,
                "assessed_files": len(findings),
                "listed": len(named),
                "above_threshold": flagged,
            },
        )

    def _missing_column(self, tabular_files: int, columns: set[str]) -> QualityFinding:
        """A typo must not turn the check into a silent no-op."""
        if tabular_files == 0:
            message = (
                "no analyzed tabular file was found, so label column "
                f"'{self.label_column}' could not be assessed"
            )
            evidence: dict[str, Any] = {
                "label_column": self.label_column,
                "tabular_files": 0,
            }
        else:
            listed, omitted = capped(sorted(columns), self.thresholds.max_named_files)
            message = (
                f"label column '{self.label_column}' was not found in any analyzed tabular file"
            )
            if listed:
                message += f"; available columns: {', '.join(_quote(name) for name in listed)}"
            if omitted:
                message += f" (and {omitted:,} more)"
            evidence = {
                "label_column": self.label_column,
                "tabular_files": tabular_files,
                "available_columns": listed,
                "omitted_columns": omitted,
            }

        return QualityFinding(
            message=message,
            category=self.category,
            severity=Severity.WARNING,
            check=self.name,
            evidence=evidence,
        )


def _quote(value: Any) -> str:
    """A class value as a short, quoted token inside a sentence."""
    text = str(value)
    if len(text) > MAX_VALUE_LENGTH:
        text = text[: MAX_VALUE_LENGTH - 3] + "..."
    return f"'{text}'"
