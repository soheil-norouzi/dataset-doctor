from dataclasses import dataclass, field
from typing import Any


@dataclass
class AnalysisResult:
    """
    Standardized outcome produced by every analyzer.

    Analyzers never raise for bad input: a file that cannot be read returns a
    result with ``error`` set, so a single unreadable file cannot abort a whole
    dataset scan.

    ``details`` holds analyzer specific metrics (rows, shape, channels, ...).
    ``warnings`` holds human readable observations about the file that are
    worth surfacing in reports. Both must contain only plain Python values so
    that a result can be serialized (see :meth:`to_dict`).
    """

    file_type: str
    details: dict[str, Any] = field(default_factory=dict)
    warnings: list[str] = field(default_factory=list)
    error: str | None = None

    @property
    def ok(self) -> bool:
        """Whether the file was analyzed without a failure."""
        return self.error is None

    def to_dict(self) -> dict[str, Any]:
        """Return a plain, JSON-serializable representation of the result."""
        return {
            "file_type": self.file_type,
            "ok": self.ok,
            "error": self.error,
            "warnings": list(self.warnings),
            "details": self.details,
        }
