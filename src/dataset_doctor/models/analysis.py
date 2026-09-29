from dataclasses import dataclass, field
from typing import Any

from dataset_doctor.models.file import FileInfo


@dataclass
class AnalysisResult:
    """
    Standardized outcome produced by every analyzer.

    Analyzers never raise for bad input: a file that cannot be read returns a
    result with ``error`` set, so a single unreadable file cannot abort a whole
    dataset scan.

    ``details`` holds analyzer specific metrics (rows, shape, channels, ...) and
    ``warnings`` holds structural notes about the file (sampling, skipped lines,
    special values). Both must contain only plain Python values so that a result
    can be serialized (see :meth:`to_dict`).

    Deciding that those numbers *matter* - that 30% missing cells is worth
    flagging - is the job of the quality layer, not of an analyzer.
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


#: A scanned file paired with what the analyzers made of it. ``None`` in the
#: second slot means no analyzer understands that file type.
ScanResults = list[tuple[FileInfo, AnalysisResult | None]]
