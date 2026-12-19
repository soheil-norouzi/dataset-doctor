"""
Thresholds: every number that turns a measurement into a finding.

They live in one place on purpose. A threshold is a judgement call, and a tool
that reports measurements should be able to explain - and change - the lines it
draws, instead of hiding 10% in one analyzer and 20% in another. Checks never
hardcode their own limits.

Percentages are 0-100 and are compared with ``>=`` against what the analyzers
measured. Shares (``min_analyzable_share``, ``image_dominant_share``) are in
``(0, 1]``. The unit is visible in each field name; the configuration file uses
the field names unchanged, so there is nothing to translate and nothing to
guess.

A ``--config`` file is TOML with one ``[thresholds]`` table::

    [thresholds]
    missing_pct_warning = 5
    missing_pct_critical = 40

Keys that do not exist are rejected rather than ignored: a typo must not
silently leave a threshold at its default while the reader believes otherwise.
A domain profile (see :mod:`dataset_doctor.quality.profiles`) supplies a base
other than the defaults; explicit config keys override it and the rest survive.
"""

import tomllib
from dataclasses import dataclass, fields
from pathlib import Path
from typing import Any, Mapping

#: The only table a thresholds file may contain.
CONFIG_SECTION = "thresholds"

#: Fields measured in percentages (0-100).
_PERCENT_FIELDS = frozenset(
    {
        "missing_pct_warning",
        "missing_pct_critical",
        "duplicate_pct_warning",
        "duplicate_pct_critical",
        "class_balance_pct_warning",
        "class_balance_pct_critical",
    }
)

#: Fields measured in whole numbers.
_COUNT_FIELDS = frozenset(
    {
        "max_missing_columns",
        "min_image_pixels",
        "documentation_min_files",
        "coverage_min_files",
        "max_named_files",
    }
)

#: Fields measured as a share (0-1, exclusive of 0).
_SHARE_FIELDS = frozenset({"image_dominant_share", "min_analyzable_share"})


class ConfigError(ValueError):
    """
    A thresholds file that cannot be used.

    The message names the file and the offending key, because the caller turns
    it into a one-line CLI error: a configuration mistake should be as easy to
    fix as a misspelled option.
    """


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

    # -- label balance -------------------------------------------------------
    #: Share of the labels held by the largest class before the split is worth
    #: mentioning. The metric is "majority share", so balanced binary data is
    #: 50% and a 4:1 split is 80%.
    class_balance_pct_warning: float = 80.0
    class_balance_pct_critical: float = 95.0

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
        """Fail loudly on nonsense instead of reporting it as a finding."""
        for warning, critical in (
            (self.missing_pct_warning, self.missing_pct_critical),
            (self.duplicate_pct_warning, self.duplicate_pct_critical),
            (self.class_balance_pct_warning, self.class_balance_pct_critical),
        ):
            if warning > critical:
                raise ValueError(
                    f"warning threshold ({warning}) must not exceed critical ({critical})"
                )

        for name in sorted(_PERCENT_FIELDS):
            value = getattr(self, name)
            if not 0 <= value <= 100:
                raise ValueError(f"{name} must be a percentage between 0 and 100, got {value}")

        for name in sorted(_SHARE_FIELDS):
            value = getattr(self, name)
            if not 0 < value <= 1:
                raise ValueError(f"{name} must be a share between 0 and 1, got {value}")

        for name in sorted(_COUNT_FIELDS):
            value = getattr(self, name)
            if value < 0:
                raise ValueError(f"{name} must not be negative, got {value}")


#: The thresholds Dataset Doctor uses unless a caller supplies its own.
DEFAULT_THRESHOLDS = QualityThresholds()


def load_thresholds(
    path: Path, *, base: QualityThresholds = DEFAULT_THRESHOLDS
) -> QualityThresholds:
    """
    Read a TOML thresholds file and return the result.

    The file *overrides* ``base`` (the defaults, or a domain profile's values);
    it does not have to list every key. Absence of a key means "keep the base",
    which keeps small config files small. The file, however, must exist, be
    valid TOML, and define ``[thresholds]``: an empty or misspelled file is a
    mistake, not "use defaults".
    """
    try:
        with Path(path).open("rb") as handle:
            data = tomllib.load(handle)
    except OSError as error:
        raise ConfigError(f"could not read thresholds file {path}: {error}") from error
    except tomllib.TOMLDecodeError as error:
        raise ConfigError(f"{path} is not valid TOML: {error}") from error

    return thresholds_from_mapping(data, source=str(path), base=base)


def thresholds_from_mapping(
    data: Mapping[str, Any],
    *,
    source: str,
    base: QualityThresholds = DEFAULT_THRESHOLDS,
) -> QualityThresholds:
    """Validate one parsed document and build the thresholds it describes."""
    unknown_sections = sorted(set(data) - {CONFIG_SECTION})
    if unknown_sections:
        listed = ", ".join(unknown_sections)
        raise ConfigError(
            f"{source}: unknown section(s) {listed}; the only supported section is "
            f"[{CONFIG_SECTION}]"
        )

    if CONFIG_SECTION not in data:
        raise ConfigError(f"{source}: no [{CONFIG_SECTION}] table found")

    values = data[CONFIG_SECTION]
    if not isinstance(values, dict):
        raise ConfigError(f"{source}: [{CONFIG_SECTION}] must be a table")

    known = {field.name for field in fields(QualityThresholds)}
    unknown_keys = sorted(set(values) - known)
    if unknown_keys:
        listed = ", ".join(unknown_keys)
        valid = ", ".join(sorted(known))
        raise ConfigError(f"{source}: unknown threshold(s) {listed}. Valid keys: {valid}")

    merged = {field.name: getattr(base, field.name) for field in fields(QualityThresholds)}
    for name, value in values.items():
        # bool is an int subclass, and `max_named_files = true` is a typo, not 1.
        if isinstance(value, bool):
            raise ConfigError(f"{source}: {name} must be a number, got {value!r}")
        if name in _COUNT_FIELDS:
            if not isinstance(value, int):
                raise ConfigError(f"{source}: {name} must be an integer, got {value!r}")
            merged[name] = value
        else:
            if not isinstance(value, (int, float)):
                raise ConfigError(f"{source}: {name} must be a number, got {value!r}")
            merged[name] = float(value)

    try:
        return QualityThresholds(**merged)
    except ValueError as error:
        raise ConfigError(f"{source}: {error}") from error
