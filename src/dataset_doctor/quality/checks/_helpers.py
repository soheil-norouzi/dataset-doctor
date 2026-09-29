"""Small helpers shared by more than one check."""

from typing import Sequence, TypeVar

from dataset_doctor.models.analysis import AnalysisResult
from dataset_doctor.models.file import FileInfo

T = TypeVar("T")

#: File names (lowercase) that count as written documentation.
DOCUMENTATION_NAMES = frozenset({"readme.md", "readme.rst", "readme.txt", "readme"})

#: File names that count as machine readable metadata.
METADATA_NAMES = frozenset(
    {
        "metadata.json",
        "metadata.yml",
        "metadata.yaml",
        "metadata.toml",
        "datapackage.json",
        "dataset_card.md",
        "dataset-card.md",
    }
)

#: File names that state the terms of reuse.
LICENSE_NAMES = frozenset(
    {"license", "licence", "license.md", "license.txt", "licence.md", "copying"}
)

#: Everything above: files that describe a dataset rather than hold data.
DOCUMENTATION_AND_METADATA_NAMES = DOCUMENTATION_NAMES | METADATA_NAMES | LICENSE_NAMES


def capped(entries: Sequence[T], limit: int) -> tuple[list[T], int]:
    """
    Split a sequence into "named individually" and "counted but summarised".

    A findings list has to stay readable at any dataset size, so a check that
    could produce one finding per file names at most ``limit`` of them and
    reports how many were left out.
    """
    if limit <= 0:
        return [], len(entries)
    return list(entries[:limit]), max(0, len(entries) - limit)


def share_pct(part: int, whole: int) -> float:
    """
    Percentage of ``part`` inside ``whole``, rounded like the analyzers do.

    Deliberately local arithmetic rather than an import from
    ``analyzers._helpers``: the quality layer should not reach into another
    layer's private module for four lines of maths.
    """
    if whole <= 0:
        return 0.0
    return round(part / whole * 100, 2)


def is_documentation(file: FileInfo) -> bool:
    """
    Whether a file is documentation or metadata rather than data.

    ``.md``, ``.txt`` and extension-less files are not analyzable, so without
    this the report would announce every README as "an unsupported data file
    that was skipped", which is both noisy and misleading.
    """
    return file.path.name.lower() in DOCUMENTATION_AND_METADATA_NAMES


def tabular_stats(result: AnalysisResult) -> tuple[str, str, dict] | None:
    """
    The per-column/per-field statistics of a tabular analysis.

    CSV keeps them under ``column_stats`` and JSON under ``field_stats``; both
    are produced by the same analyzer helper, so checks can treat them
    identically while still using the noun the user sees. Returns
    ``(noun, unit, stats)``, or ``None`` when the file holds no tabular data.
    """
    columns = result.details.get("column_stats")
    if columns:
        return "column", "cells", columns
    fields = result.details.get("field_stats")
    if fields:
        return "field", "records", fields
    return None
