"""
Documentation and metadata: the context a dataset needs to be reusable.

Dataset Doctor cannot read the research intent behind a dataset, but it can see
whether the folder carries the files that usually hold it. The README finding
scales with dataset size on purpose: a three-file scratch folder is not
expected to document itself, while a thousand-file release is.
"""

from dataset_doctor.models.analysis import ScanResults
from dataset_doctor.models.dataset import DatasetInfo
from dataset_doctor.models.quality import Category, QualityFinding, Severity
from dataset_doctor.quality.base import QualityCheck
from dataset_doctor.quality.checks._helpers import (
    DOCUMENTATION_NAMES,
    LICENSE_NAMES,
    METADATA_NAMES,
)


class MetadataCheck(QualityCheck):
    """Report missing documentation, metadata and licence files."""

    name = "metadata"
    category = Category.METADATA

    def run(self, dataset: DatasetInfo, analyses: ScanResults) -> list[QualityFinding]:
        if dataset.total_files == 0:
            # Nothing to document yet; the coverage check already reports the
            # empty dataset, and three more findings would only add noise.
            return []

        names = {file.path.name.lower() for file in dataset.files}

        # Size dependent severity: the same absence means different things in a
        # scratch folder and in a published dataset.
        severity = (
            Severity.WARNING
            if dataset.total_files >= self.thresholds.documentation_min_files
            else Severity.INFO
        )

        findings: list[QualityFinding] = []

        if not names & DOCUMENTATION_NAMES:
            findings.append(
                self._missing(
                    "no README file found, so the dataset carries no written description",
                    severity,
                    ["README.md", "README.rst"],
                    dataset,
                )
            )
        if not names & METADATA_NAMES:
            findings.append(
                self._missing(
                    "no machine readable metadata file found (metadata.json or similar)",
                    severity,
                    ["metadata.json", "datapackage.json"],
                    dataset,
                )
            )
        if not names & LICENSE_NAMES:
            findings.append(
                self._missing(
                    "no LICENSE file found, so the terms for reusing this dataset are unclear",
                    Severity.INFO,
                    ["LICENSE"],
                    dataset,
                )
            )

        findings.extend(self._empty_metadata_files(analyses))
        return findings

    def _missing(
        self, message: str, severity: Severity, examples: list[str], dataset: DatasetInfo
    ) -> QualityFinding:
        """A dataset level finding: it describes the folder, not one file."""
        return QualityFinding(
            message=message,
            category=self.category,
            severity=severity,
            check=self.name,
            evidence={
                "files": dataset.total_files,
                "checked_names": examples,
                "warning_from_files": self.thresholds.documentation_min_files,
            },
        )

    def _empty_metadata_files(self, analyses: ScanResults) -> list[QualityFinding]:
        """A metadata file that declares nothing is worse than none: it looks done."""
        findings: list[QualityFinding] = []

        for file, result in analyses:
            if result is None or not result.ok:
                continue
            if not file.path.name.lower().startswith("metadata"):
                continue

            records = result.details.get("records")
            fields = result.details.get("field_count")
            if records == 0 or fields == 0:
                findings.append(
                    QualityFinding(
                        message="metadata file is empty (it declares no fields)",
                        category=self.category,
                        severity=Severity.WARNING,
                        check=self.name,
                        path=file.path,
                        evidence={"records": records, "fields": fields},
                    )
                )

        return findings
