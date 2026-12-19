"""
The report model: the one object every output format renders.

Milestone 6 inserts a layer between the pipeline and the renderers. The scanner,
the analyzers and the quality engine answer *what is inside this dataset*; this
module holds the answer to *what a reader should be told*, once, in one shape.

The indirection is not decoration. Rendering straight from ``DatasetInfo``,
``AnalysisResult`` and ``QualityFinding`` would couple every format to three
models, and each format would re-derive the same aggregates - counts, shares,
sort orders - which is exactly how two reports of the same run start to
disagree. Here the arithmetic happens once, in
:mod:`dataset_doctor.reports.builder`, and a renderer only lays text out.

Nothing in this module reads a file, computes a statistic, or knows what JSON,
HTML or a terminal look like. A report is data: ``reports/json.py``,
``reports/console.py``, ``reports/html.py`` and ``reports/pdf.py`` each know how
to display it.
"""

from dataclasses import dataclass
from datetime import datetime
from pathlib import Path

from dataset_doctor.models.analysis import AnalysisResult
from dataset_doctor.models.dataset import ExcludedFile
from dataset_doctor.models.file import FileInfo
from dataset_doctor.models.quality import QualityFinding, QualityReport, Severity

#: Bumped when the model changes in a way that breaks existing renderers or
#: consumers. The JSON document keeps the same number for additive changes.
REPORT_VERSION = 1


@dataclass(frozen=True)
class FormatSummary:
    """One row of the composition table: what one file type contributes."""

    extension: str  #: lowercase extension including the dot, "(none)" when absent
    files: int
    size_bytes: int


@dataclass(frozen=True)
class ReportSummary:
    """
    The headline numbers of a run.

    ``analyzed`` counts files whose analysis succeeded, ``failed`` counts files
    an analyzer tried and could not read, and ``unsupported`` counts files no
    analyzer claims. The three add up to ``files``, which is what makes the
    coverage statement in the report verifiable.

    ``excluded`` counts files the user's ``--exclude`` patterns removed. They are
    not part of ``files``, so ``files + excluded`` is every file in the folder:
    a reader can always tell the dataset described from the folder on disk.
    """

    files: int
    analyzed: int
    failed: int
    unsupported: int
    size_bytes: int
    excluded: int = 0

    @property
    def usable(self) -> int:
        """Files that actually contributed measurements to this report."""
        return self.analyzed

    @property
    def files_on_disk(self) -> int:
        """Every file in the folder, including the ones the patterns removed."""
        return self.files + self.excluded


@dataclass(frozen=True)
class ReportStatistics:
    """
    Aggregates a reader wants before the detail, computed once.

    These numbers are derived from the quality report and the file list rather
    than measured again, so a renderer never has to count anything - and two
    renderers can never disagree.
    """

    severity_counts: dict[str, int]
    category_counts: dict[str, int]
    analyzed_share_pct: float
    format_count: int
    largest_files: tuple[tuple[Path, int], ...] = ()


@dataclass(frozen=True)
class FileReport:
    """
    One scanned file with what was measured and what was found about it.

    The three parts stay together on purpose: a measurement without the finding
    that interprets it, or a finding whose file is not shown next to it, is the
    kind of half-statement this tool exists to avoid.
    """

    file: FileInfo
    analysis: AnalysisResult | None
    findings: tuple[QualityFinding, ...] = ()

    @property
    def name(self) -> str:
        return self.file.path.name

    @property
    def extension(self) -> str:
        return self.file.extension

    @property
    def size_bytes(self) -> int:
        return self.file.size

    @property
    def analysis_failed(self) -> bool:
        """Whether an analyzer tried and failed on this file."""
        return self.analysis is not None and not self.analysis.ok

    @property
    def is_unsupported(self) -> bool:
        """Whether no analyzer understands this file type."""
        return self.analysis is None

    @property
    def file_type(self) -> str:
        """Analyzer name for the file, or a label saying there was none."""
        if self.analysis is None:
            return "unsupported"
        return self.analysis.file_type


@dataclass(frozen=True)
class Recommendation:
    """
    One rule-based next step, derived from the findings - never invented.

    Recommendations are a lookup over what the checks already reported: the
    ``check`` field names the finding that produced this line, so a reader can
    always trace a suggestion back to the measurement behind it. Nothing here
    interprets the research question, and nothing fixes data automatically.
    """

    action: str
    rationale: str
    severity: Severity
    check: str
    affected: int = 0  #: how many findings this recommendation covers
    examples: tuple[Path, ...] = ()  #: a few affected paths, for orientation


@dataclass(frozen=True)
class DatasetReport:
    """
    Everything one run learned, in the shape every renderer consumes.

    ``quality`` is reused rather than flattened: the findings, their ordering
    and their evidence are already a well-tested model, and copying them into a
    second structure would create two sources of truth for one fact.

    The ``exclude_patterns`` and ``excluded_examples`` fields carry the user's
    own filter into the report; ``thresholds`` records the effective quality
    limits. Without them a report would describe a subset of the folder and a
    particular set of rules while leaving the reader to assume both were the
    defaults.
    """

    name: str
    path: Path
    generated_at: datetime
    tool_version: str
    report_version: int
    summary: ReportSummary
    composition: tuple[FormatSummary, ...]
    quality: QualityReport
    files: tuple[FileReport, ...]
    recommendations: tuple[Recommendation, ...]
    statistics: ReportStatistics
    exclude_patterns: tuple[str, ...] = ()
    excluded_examples: tuple[ExcludedFile, ...] = ()
    unmatched_patterns: tuple[str, ...] = ()
    thresholds: tuple[tuple[str, float], ...] = ()
    thresholds_source: str | None = None
    profile: str | None = None

    # -- convenience accessors, so renderers never re-derive structure --------

    @property
    def thresholds_provenance(self) -> str:
        """
        One compact label naming which preset and/or file produced the limits.

        Kept here so the console header and HTML meta line cannot describe the
        same run differently. ``defaults`` means no profile and no config file.
        """
        parts: list[str] = []
        if self.profile is not None:
            parts.append(f"profile {self.profile}")
        if self.thresholds_source is not None:
            parts.append(self.thresholds_source)
        return " + ".join(parts) if parts else "defaults"

    @property
    def findings(self) -> tuple[QualityFinding, ...]:
        """Every finding, most urgent first, exactly as the engine ordered them."""
        return self.quality.findings

    @property
    def dataset_findings(self) -> tuple[QualityFinding, ...]:
        """Findings about the dataset as a whole."""
        return self.quality.dataset_findings

    @property
    def has_findings(self) -> bool:
        return self.quality.has_findings

    @property
    def severity_counts(self) -> dict[str, int]:
        return self.quality.counts

    @property
    def highest_severity(self) -> Severity | None:
        return self.quality.highest_severity

    def file_for(self, path: Path) -> FileReport | None:
        """The report entry for one file, or ``None`` when it is not in the report."""
        for entry in self.files:
            if entry.file.path == path:
                return entry
        return None

    def findings_for(self, path: Path) -> tuple[QualityFinding, ...]:
        """Findings about one file; empty when nothing was observed."""
        return self.quality.for_file(path)
