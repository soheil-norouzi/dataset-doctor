"""
The dataset quality engine.

The analyzers measure what is inside each file; the checks here decide which of
those measurements deserve attention; the reports present the findings. Nothing
in this package opens a file or recomputes a statistic an analyzer already
produced.

A finding is an observation with evidence, never a verdict, and never a quality
score: "what makes a dataset good" depends on the research question, which this
tool cannot see.
"""

from dataset_doctor.models.analysis import ScanResults
from dataset_doctor.models.dataset import DatasetInfo
from dataset_doctor.models.quality import (
    SEVERITY_ORDER,
    Category,
    QualityFinding,
    QualityReport,
    Severity,
)
from dataset_doctor.quality.base import QualityCheck
from dataset_doctor.quality.checks import default_checks
from dataset_doctor.quality.config import (
    DEFAULT_THRESHOLDS,
    ConfigError,
    QualityThresholds,
    load_thresholds,
)
from dataset_doctor.quality.engine import QualityEngine
from dataset_doctor.quality.profiles import (
    DEFAULT_PROFILE_NAME,
    PROFILES,
    Profile,
    get_profile,
    resolve_thresholds,
)


def evaluate(
    dataset: DatasetInfo,
    analyses: ScanResults,
    thresholds: QualityThresholds | None = None,
    label_column: str | None = None,
) -> QualityReport:
    """Run the default checks over one dataset and return their report."""
    return QualityEngine(thresholds=thresholds, label_column=label_column).evaluate(
        dataset, analyses
    )


__all__ = [
    "DEFAULT_PROFILE_NAME",
    "DEFAULT_THRESHOLDS",
    "PROFILES",
    "SEVERITY_ORDER",
    "Category",
    "ConfigError",
    "Profile",
    "QualityCheck",
    "QualityEngine",
    "QualityFinding",
    "QualityReport",
    "QualityThresholds",
    "ScanResults",
    "Severity",
    "default_checks",
    "evaluate",
    "get_profile",
    "load_thresholds",
    "resolve_thresholds",
]
