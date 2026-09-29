"""
File level integrity: files that cannot contribute to the dataset.

Whatever the domain, a dataset can hold a file that is empty, a file no
analyzer could read, or a format Dataset Doctor does not understand yet. These
are the findings that explain why a report may only cover part of the data.
"""

from dataset_doctor.models.analysis import ScanResults
from dataset_doctor.models.dataset import DatasetInfo
from dataset_doctor.models.file import FileInfo
from dataset_doctor.models.quality import Category, QualityFinding, Severity
from dataset_doctor.quality.base import QualityCheck
from dataset_doctor.quality.checks._helpers import capped, is_documentation


class FileIntegrityCheck(QualityCheck):
    """Report empty files, unreadable files and unsupported file types."""

    name = "file_integrity"
    category = Category.INTEGRITY

    def run(self, dataset: DatasetInfo, analyses: ScanResults) -> list[QualityFinding]:
        return [
            *self._empty_files(analyses),
            *self._failed_analyses(analyses),
            *self._unsupported_files(analyses),
        ]

    def _empty_files(self, analyses: ScanResults) -> list[QualityFinding]:
        """An empty file is a fact, and one that breaks most pipelines."""
        empty = [file for file, _ in analyses if file.size == 0]
        named, omitted = capped(empty, self.thresholds.max_named_files)

        findings = [
            QualityFinding(
                message="file is empty (0 bytes)",
                category=self.category,
                severity=Severity.CRITICAL,
                check=self.name,
                path=file.path,
                evidence={"size_bytes": 0},
            )
            for file in named
        ]

        if omitted:
            findings.append(
                QualityFinding(
                    message=f"{omitted:,} further empty file(s) are not listed individually",
                    category=self.category,
                    severity=Severity.CRITICAL,
                    check=self.name,
                    evidence={"empty_files": len(empty), "listed": len(named)},
                )
            )
        return findings

    def _failed_analyses(self, analyses: ScanResults) -> list[QualityFinding]:
        """Carry the analyzer's own error message through instead of paraphrasing."""
        # A 0-byte file fails to parse by definition; it was already reported as
        # empty above, and reporting it twice would only inflate the counts.
        failed = [
            (file, result)
            for file, result in analyses
            if result is not None and not result.ok and file.size > 0
        ]
        named, omitted = capped(failed, self.thresholds.max_named_files)

        findings = [
            QualityFinding(
                message=f"could not be analyzed: {result.error}",
                category=self.category,
                severity=Severity.CRITICAL,
                check=self.name,
                path=file.path,
                evidence={"error": result.error, "file_type": result.file_type},
            )
            for file, result in named
        ]

        if omitted:
            findings.append(
                QualityFinding(
                    message=f"{omitted:,} further file(s) could not be analyzed",
                    category=self.category,
                    severity=Severity.CRITICAL,
                    check=self.name,
                    evidence={"failed_files": len(failed), "listed": len(named)},
                )
            )
        return findings

    def _unsupported_files(self, analyses: ScanResults) -> list[QualityFinding]:
        """
        Group skipped files by extension.

        One finding per file would add thousands of lines that only say "this
        folder holds data we cannot read yet"; one finding per extension answers
        the same question in a few lines. Documentation and metadata files are
        excluded: skipping a README is expected, not a gap in the report.
        """
        grouped: dict[str, list[FileInfo]] = {}
        for file, result in analyses:
            if result is None and not is_documentation(file):
                # Grouped by the raw extension, so the evidence stays factual
                # ("" for files without one) while the message can label it.
                grouped.setdefault(file.extension, []).append(file)

        return [
            QualityFinding(
                message=(
                    f"{len(files):,} file(s) with extension {extension or '(none)'} "
                    "are not supported yet and were skipped"
                ),
                category=self.category,
                severity=Severity.INFO,
                check=self.name,
                evidence={
                    "extension": extension,
                    "files": len(files),
                    "size_bytes": sum(file.size for file in files),
                    "examples": [file.path.name for file in files[:3]],
                },
            )
            for extension, files in sorted(grouped.items())
        ]
