"""
Recommendations: what a reader can do about what was found.

A recommendation here is a **lookup, never an opinion**. Every line this module
produces is triggered by a finding the quality engine already reported, and it
carries that finding's ``check`` name so a reader can trace the suggestion back
to the measurement behind it.

Matching is done on structured evidence, not on prose. Each finding carries an
``evidence`` dictionary - ``{"size_bytes": 0}``, ``{"checked_names": [...]}``,
``{"kind": "column"}`` - which is part of the JSON contract, so a rule can
recognise a finding without parsing a sentence a future release might reword.

These rules do not add analysis, do not interpret the research question and do
not touch data: they restate a finding as the smallest useful next step. A
dataset with nothing worth acting on produces no recommendations at all, and
that is a valid, honest outcome.
"""

from dataclasses import dataclass

from dataset_doctor.models.quality import (
    SEVERITY_ORDER,
    Category,
    QualityFinding,
    QualityReport,
    Severity,
)
from dataset_doctor.reports.model import Recommendation

#: How many affected paths a recommendation quotes before it stops listing them.
MAX_EXAMPLES = 3


@dataclass(frozen=True)
class Rule:
    """
    One trigger for one next step.

    ``evidence``/``without``/``contains`` select which findings the rule
    answers; the first rule that matches a finding wins, so the list below is
    ordered from the most specific trigger to the most general.
    """

    action: str
    rationale: str
    check: str | None = None  #: limit to one check, ``None`` = any
    category: Category | None = None  #: limit to one theme
    evidence: tuple[str, ...] = ()  #: keys every matching finding must carry
    without: tuple[str, ...] = ()  #: keys no matching finding may carry
    contains: tuple[tuple[str, str], ...] = ()  #: (key, substring) the evidence must hold
    minimum: Severity = Severity.INFO

    def matches(self, finding: QualityFinding) -> bool:
        """Whether this rule answers that finding."""
        if SEVERITY_ORDER[finding.severity] > SEVERITY_ORDER[self.minimum]:
            return False
        if self.check is not None and finding.check != self.check:
            return False
        if self.category is not None and finding.category != self.category:
            return False
        if any(key not in finding.evidence for key in self.evidence):
            return False
        if any(key in finding.evidence for key in self.without):
            return False
        return all(
            substring in str(finding.evidence.get(key, "")) for key, substring in self.contains
        )


#: The rules, most specific first. Kept as data rather than code so the whole
#: policy can be read - and reviewed - in one place.
RULES: tuple[Rule, ...] = (
    # -- files that cannot contribute ----------------------------------------
    Rule(
        action="Repair or exclude the files that could not be read",
        rationale=(
            "an analyzer opened these files and failed, so nothing is known about "
            "their contents from this report"
        ),
        check="file_integrity",
        evidence=("error", "file_type"),
    ),
    Rule(
        action="Remove or replace the empty files",
        rationale="a 0-byte file can never contribute data and breaks most loading code",
        check="file_integrity",
        evidence=("size_bytes",),
        without=("extension",),
    ),
    Rule(
        action="Convert the unsupported file types, or confirm they are not data",
        rationale=(
            "Dataset Doctor has no analyzer for these extensions, so they are listed "
            "but not inspected"
        ),
        check="file_integrity",
        evidence=("extension",),
    ),
    # -- coverage -------------------------------------------------------------
    Rule(
        action="Check the dataset path and contents",
        rationale="the folder holds no files at all, so there is nothing to report on",
        check="coverage",
        evidence=("path",),
        minimum=Severity.WARNING,
    ),
    Rule(
        action="Reduce the share of files that cannot be analyzed",
        rationale=(
            "this report describes only part of the dataset, so conclusions drawn from "
            "it may not hold for the files that were skipped"
        ),
        check="coverage",
        evidence=("share_pct",),
        minimum=Severity.WARNING,
    ),
    # -- documentation --------------------------------------------------------
    Rule(
        action="Add a README that describes the dataset",
        rationale=(
            "the folder carries no written description, so a reader has to infer what "
            "the files mean"
        ),
        check="metadata",
        contains=(("checked_names", "README"),),
    ),
    Rule(
        action="Add a machine readable metadata file (metadata.json or datapackage.json)",
        rationale=(
            "without it, field names, units and provenance live only in the authors' memory"
        ),
        check="metadata",
        contains=(("checked_names", "metadata.json"),),
    ),
    Rule(
        action="Add a LICENSE file stating the terms for reuse",
        rationale=(
            "without a licence, a downstream user cannot tell whether the data may be reused"
        ),
        check="metadata",
        contains=(("checked_names", "LICENSE"),),
    ),
    Rule(
        action="Fill in the metadata file or remove it",
        rationale="an empty metadata file looks like documentation while carrying none",
        check="metadata",
        evidence=("records", "fields"),
        minimum=Severity.WARNING,
    ),
    # -- measurements that deserve a decision ---------------------------------
    Rule(
        action="Investigate the NaN values before using the arrays",
        rationale=(
            "NaN silently propagates through most numeric pipelines, so it has to be "
            "handled rather than noted"
        ),
        check="missing_values",
        contains=(("kind", "array"),),
    ),
    Rule(
        action="Decide how to handle the columns and fields that are largely empty",
        rationale=(
            "imputing, excluding or documenting the gaps are all valid - but each one "
            "changes what the dataset means, so it stays a research decision"
        ),
        check="missing_values",
        evidence=("kind",),
    ),
    Rule(
        action="Confirm whether the duplicate rows are intentional, and remove them if not",
        rationale="exact duplicates inflate counts and bias any statistic computed over rows",
        check="duplicates",
        evidence=("duplicate_rows",),
    ),
    Rule(
        action="Check whether the class split matches the intended prevalence",
        rationale=(
            "a dominant class can make aggregate metrics look good while the smaller "
            "classes are under-represented; stratified splits, weighting or resampling "
            "are research decisions this report cannot make for you"
        ),
        check="class_balance",
        evidence=("majority",),
        minimum=Severity.WARNING,
    ),
    Rule(
        action="Exclude or replace the images that are too small to be data points",
        rationale="images below the size threshold behave like icons, not samples",
        check="image_consistency",
        evidence=("min_pixels",),
        minimum=Severity.WARNING,
    ),
    Rule(
        action="Harmonise image dimensions before preprocessing",
        rationale="mixed sizes are a common cause of silent reshaping bugs in loading code",
        check="image_consistency",
        evidence=("distinct_sizes",),
        minimum=Severity.WARNING,
    ),
    Rule(
        action="Check the mixed colour modes and convert to a single one",
        rationale=(
            "mixed modes change the channel count between images, which most models do not expect"
        ),
        check="image_consistency",
        evidence=("modes",),
        minimum=Severity.WARNING,
    ),
    # -- the tool admitting a fault -------------------------------------------
    Rule(
        action="Report this run: one of the checks inside Dataset Doctor failed",
        rationale=(
            "a failing check is a bug in the tool, and the findings it would have "
            "produced are missing from this report"
        ),
        category=Category.INTERNAL,
        evidence=("error",),
        minimum=Severity.CRITICAL,
    ),
)


def recommendations_for(quality: QualityReport) -> tuple[Recommendation, ...]:
    """
    Turn findings into the shortest list of next steps that covers them.

    Findings that share a rule are merged into one recommendation carrying the
    count and a few example paths, so five thousand unreadable files produce one
    line instead of five thousand - the same policy the checks follow when they
    bound their own output.
    """
    merged: dict[str, Recommendation] = {}

    for finding in quality.findings:
        rule = rule_for(finding)
        if rule is None:
            continue  # a confirmation, or a finding with no defensible action

        key = f"{rule.action}|{finding.check}"
        paths = _examples(finding)
        previous = merged.get(key)

        if previous is None:
            merged[key] = Recommendation(
                action=rule.action,
                rationale=rule.rationale,
                severity=finding.severity,
                check=finding.check,
                affected=1,
                examples=paths,
            )
            continue

        merged[key] = Recommendation(
            action=previous.action,
            rationale=previous.rationale,
            severity=min((previous.severity, finding.severity), key=SEVERITY_ORDER.__getitem__),
            check=previous.check,
            affected=previous.affected + 1,
            examples=_merge_examples(previous.examples, paths),
        )

    return tuple(
        sorted(
            merged.values(),
            key=lambda item: (SEVERITY_ORDER[item.severity], item.action, item.check),
        )
    )


def rule_for(finding: QualityFinding) -> Rule | None:
    """The first rule that answers this finding, if any."""
    for rule in RULES:
        if rule.matches(finding):
            return rule
    return None


def _examples(finding: QualityFinding) -> tuple:
    """The path a finding points at, when it points at one."""
    return (finding.path,) if finding.path is not None else ()


def _merge_examples(first: tuple, second: tuple) -> tuple:
    """Keep a few example paths, in order, without duplicates."""
    merged = list(first)
    for path in second:
        if path not in merged:
            merged.append(path)
    return tuple(merged[:MAX_EXAMPLES])
