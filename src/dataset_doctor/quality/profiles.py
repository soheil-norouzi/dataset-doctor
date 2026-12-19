"""
Domain profiles: starting threshold presets for a field.

A profile changes no measurements and adds no checks. It is a named, documented
set of threshold overrides for the existing checks - a starting point that
reflects what commonly matters in a kind of dataset, so a user does not have to
write a TOML file before seeing sensible observations.

Profiles are deliberately small and optional. The general profile applies the
tool defaults; a ``--config`` file is applied on top of whichever profile was
chosen, so explicit settings always win. Nothing here claims one set of limits
is right for every study: the report records the profile and every effective
threshold, and a user can override any value.

Precedence::

    defaults  <  profile  <  --config file
"""

from dataclasses import dataclass, fields
from pathlib import Path

from dataset_doctor.quality.config import (
    ConfigError,
    QualityThresholds,
    load_thresholds,
)

#: Name used when no profile was chosen.
DEFAULT_PROFILE_NAME = "general"


@dataclass(frozen=True)
class Profile:
    """One named threshold preset, with the reason it differs from defaults."""

    name: str
    summary: str
    overrides: tuple[tuple[str, float | int], ...] = ()

    def thresholds(self) -> QualityThresholds:
        """The effective thresholds of this profile on top of the defaults."""
        return QualityThresholds(**dict(self.overrides))


def _profile(name: str, summary: str, overrides: dict[str, float | int]) -> Profile:
    """Build a validated built-in profile; a bad preset fails at import time."""
    known = {field.name for field in fields(QualityThresholds)}
    unknown = sorted(set(overrides) - known)
    if unknown:
        raise ValueError(f"profile {name!r} names unknown threshold(s): {', '.join(unknown)}")

    profile = Profile(name=name, summary=summary, overrides=tuple(overrides.items()))
    profile.thresholds()  # range and ordering validation
    return profile


#: The built-in presets, in the order the CLI and README list them.
PROFILES: dict[str, Profile] = {
    profile.name: profile
    for profile in (
        _profile(
            "general",
            "Balanced defaults for a dataset of any kind; no threshold overridden.",
            {},
        ),
        _profile(
            "vision",
            "Image collections where tiny images, mixed sizes and unreadable files "
            "are likely preprocessing problems.",
            {
                # 32px is a common floor for model-ready image data; smaller
                # images are more likely icons or thumbnails than samples.
                "min_image_pixels": 32,
                # A vision set usually needs one consistent geometry, so expect
                # a clearer majority before calling differences incidental.
                "image_dominant_share": 0.95,
                # A substantial share of unreadable images is more disruptive
                # in an image pipeline than in a mixed research folder.
                "min_analyzable_share": 0.8,
            },
        ),
        _profile(
            "tabular",
            "CSV/JSON tables where missing cells, repeated rows and unreadable files "
            "matter sooner.",
            {
                "missing_pct_warning": 5.0,
                "missing_pct_critical": 30.0,
                "duplicate_pct_warning": 1.0,
                "duplicate_pct_critical": 5.0,
                "min_analyzable_share": 0.8,
            },
        ),
        _profile(
            "neuroscience",
            "Research studies where structured documentation is expected earlier and "
            "missing or repeated records deserve a closer look.",
            {
                "missing_pct_warning": 5.0,
                "missing_pct_critical": 25.0,
                "duplicate_pct_warning": 1.0,
                "duplicate_pct_critical": 5.0,
                # Expect README and machine-readable metadata even in small
                # studies, and check coverage once a study has a few files.
                "documentation_min_files": 3,
                "coverage_min_files": 3,
                "min_analyzable_share": 0.8,
            },
        ),
    )
}


def get_profile(name: str | None) -> Profile:
    """
    Resolve a profile name to its preset, or raise :class:`ConfigError`.

    ``None`` means the general defaults. Unknown names are rejected with the
    list of available profiles, in the same one-line style as a bad config key.
    """
    if name is None:
        return PROFILES[DEFAULT_PROFILE_NAME]
    profile = PROFILES.get(name)
    if profile is None:
        available = ", ".join(PROFILES)
        raise ConfigError(f"unknown profile {name!r}. Available profiles: {available}")
    return profile


def resolve_thresholds(
    *,
    profile: str | None = None,
    config: Path | None = None,
) -> tuple[QualityThresholds, str | None, str | None]:
    """
    Build effective thresholds and the provenance that explains them.

    Returns ``(thresholds, profile_name, thresholds_source)``. ``profile_name``
    is ``None`` when no profile was requested, so a report can distinguish the
    implicit default from an explicit ``--profile general``. A config file is
    applied over the profile, and its validation failures mention the file.
    """
    selected = get_profile(profile)
    thresholds = selected.thresholds()
    if config is not None:
        thresholds = load_thresholds(config, base=thresholds)
    return (
        thresholds,
        selected.name if profile is not None else None,
        str(config) if config is not None else None,
    )


__all__ = [
    "DEFAULT_PROFILE_NAME",
    "PROFILES",
    "Profile",
    "get_profile",
    "resolve_thresholds",
]
