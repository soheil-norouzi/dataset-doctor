"""
Thresholds: every number that turns a measurement into a finding.

They live in one place on purpose. A threshold is a judgement call, and a tool
that reports measurements should be able to explain - and change - the lines it
draws, instead of hiding 10% in one analyzer and 20% in another. Checks never
hardcode their own limits.

Percentages are 0-100 and are compared with ``>=`` against what the analyzers
measured.
"""

from dataclasses import dataclass


@dataclass(frozen=True)
class QualityThresholds:
    """
    Tunable limits used by the quality checks.

    Frozen on purpose: a check must not be able to change shared configuration
    halfway through a run and make two files in one report disagree.
    """

    # -- missing data --------------------------------------------------------
    #: Share of a column/field that is empty before it is worth mentioning.
    missing_pct_warning: float = 10.0
    #: Share of a column/field that is empty before the data is questionable.
    missing_pct_critical: float = 50.0
    #: How many columns/fields are named individually before the findings are
    #: summarised, so a wide table cannot flood the report.
    max_missing_columns: int = 5

    # -- duplicate records ---------------------------------------------------
    duplicate_pct_warning: float = 5.0
    duplicate_pct_critical: float = 20.0

    # -- images --------------------------------------------------------------
    #: Images smaller than this in either dimension are more likely to be icons
    #: or thumbnails than data points.
    min_image_pixels: int = 16
    #: Share of images that has to agree on one size before a dataset counts as
    #: dimensionally consistent.
    image_dominant_share: float = 0.9

    # -- documentation and metadata ------------------------------------------
    #: Datasets below this many files are not nagged about documentation: a
    #: three-file scratch folder is not expected to carry a README.
    documentation_min_files: int = 10

    # -- coverage ------------------------------------------------------------
    #: Share of files that has to be analyzable before coverage counts as low.
    min_analyzable_share: float = 0.5
    #: Same idea as documentation: small datasets legitimately hold leftovers.
    coverage_min_files: int = 10

    # -- report limits -------------------------------------------------------
    #: How many files one finding names before the rest are summarised.
    max_named_files: int = 10

    def __post_init__(self) -> None:
        """Fail loudly on an inverted threshold instead of reporting nonsense."""
        for warning, critical in (
            (self.missing_pct_warning, self.missing_pct_critical),
            (self.duplicate_pct_warning, self.duplicate_pct_critical),
        ):
            if warning > critical:
                raise ValueError(
                    f"warning threshold ({warning}) must not exceed critical ({critical})"
                )
        for name, share in (
            ("min_analyzable_share", self.min_analyzable_share),
            ("image_dominant_share", self.image_dominant_share),
        ):
            if not 0 < share <= 1:
                raise ValueError(f"{name} must be a share between 0 and 1, got {share}")


#: The thresholds Dataset Doctor uses unless a caller supplies its own.
DEFAULT_THRESHOLDS = QualityThresholds()
