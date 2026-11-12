"""
Quality findings: what the quality engine concludes from the raw measurements.

A finding is a statement about **what was measured**, never a verdict about
whether a dataset is usable. Dataset Doctor cannot know the research question
behind a dataset, so it reports observations, thresholds and evidence - and
leaves the judgement to the researcher.
"""

from dataclasses import dataclass, field
from enum import StrEnum
from pathlib import Path
from typing import Any


class Severity(StrEnum):
    """
    How urgently an observation deserves attention.

    ``INFO``     context or confirmation, no action implied
    ``WARNING``  likely to need attention before the data is used
    ``CRITICAL`` the affected data probably cannot be used as it stands

    Severity expresses urgency of attention, not blame: it never means the
    dataset is "bad".
    """

    INFO = "info"
    WARNING = "warning"
    CRITICAL = "critical"


class Category(StrEnum):
    """The theme a finding belongs to, so reports and profiles can filter."""

    COVERAGE = "coverage"
    INTEGRITY = "integrity"
    MISSING_DATA = "missing_data"
    DUPLICATES = "duplicates"
    CLASS_BALANCE = "class_balance"
    CONSISTENCY = "consistency"
    METADATA = "metadata"
    INTERNAL = "internal"


#: Sort order for reports: most urgent first.
SEVERITY_ORDER: dict[Severity, int] = {
    Severity.CRITICAL: 0,
    Severity.WARNING: 1,
    Severity.INFO: 2,
}


@dataclass(frozen=True)
class QualityFinding:
    """
    One measured observation about a dataset or about one of its files.

    ``check`` names the check that produced it (traceability), ``path`` is the
    file it concerns (``None`` for dataset level findings) and ``evidence``
    holds the numbers behind the message, so a reader can verify the claim
    instead of trusting it.
    """

    message: str
    category: Category
    severity: Severity
    check: str
    path: Path | None = None
    evidence: dict[str, Any] = field(default_factory=dict)

    @property
    def is_dataset_level(self) -> bool:
        """Whether this finding describes the dataset rather than one file."""
        return self.path is None

    def to_dict(self) -> dict[str, Any]:
        """Plain, JSON-serializable representation."""
        return {
            "category": str(self.category),
            "severity": str(self.severity),
            "message": self.message,
            "check": self.check,
            "path": str(self.path) if self.path is not None else None,
            "evidence": self.evidence,
        }


@dataclass(frozen=True)
class QualityReport:
    """
    Every finding for one dataset, plus the lookups the reports need.

    Findings arrive already ordered by the engine (most urgent first); this
    object only groups and counts them, so console and JSON rendering stay
    trivial and can never disagree about what was found.
    """

    findings: tuple[QualityFinding, ...] = ()

    @property
    def has_findings(self) -> bool:
        return bool(self.findings)

    @property
    def counts(self) -> dict[str, int]:
        """Findings per severity; severities without findings are kept at zero."""
        counts = {severity.value: 0 for severity in Severity}
        for finding in self.findings:
            counts[str(finding.severity)] += 1
        return counts

    @property
    def highest_severity(self) -> Severity | None:
        """The most urgent severity present, or ``None`` for an empty report."""
        if not self.findings:
            return None
        return min(
            (finding.severity for finding in self.findings),
            key=SEVERITY_ORDER.__getitem__,
        )

    @property
    def dataset_findings(self) -> tuple[QualityFinding, ...]:
        """Findings that describe the dataset as a whole."""
        return tuple(finding for finding in self.findings if finding.is_dataset_level)

    @property
    def file_findings(self) -> tuple[QualityFinding, ...]:
        """Findings that describe one specific file."""
        return tuple(finding for finding in self.findings if not finding.is_dataset_level)

    @property
    def by_file(self) -> dict[Path, tuple[QualityFinding, ...]]:
        """Findings grouped per file path, severity order kept inside a file."""
        grouped: dict[Path, list[QualityFinding]] = {}
        for finding in self.file_findings:
            grouped.setdefault(finding.path, []).append(finding)
        return {path: tuple(items) for path, items in grouped.items()}

    def for_file(self, path: Path) -> tuple[QualityFinding, ...]:
        """Findings concerning one file; empty when nothing was observed."""
        return self.by_file.get(path, ())

    def meets(self, severity: Severity) -> bool:
        """
        Whether any finding is at least as urgent as ``severity``.

        Used by ``--fail-on`` to decide a process exit code; asking for
        ``WARNING`` also matches ``CRITICAL``.
        """
        limit = SEVERITY_ORDER[severity]
        return any(SEVERITY_ORDER[finding.severity] <= limit for finding in self.findings)

    def to_dict(self) -> dict[str, Any]:
        """Plain, JSON-serializable representation."""
        highest = self.highest_severity
        return {
            "counts": self.counts,
            "highest_severity": str(highest) if highest is not None else None,
            "findings": [finding.to_dict() for finding in self.findings],
        }
