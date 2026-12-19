"""
Domain profiles: named threshold presets, validation and config precedence.

Profiles are judgements, not measurements, so these tests pin three things:
which values each preset changes, that unknown names are rejected clearly, and
that an explicit ``--config`` always wins over the preset without discarding
the preset values it does not mention.
"""

from dataclasses import fields

import pytest

from dataset_doctor.quality import (
    DEFAULT_PROFILE_NAME,
    DEFAULT_THRESHOLDS,
    PROFILES,
    ConfigError,
    QualityThresholds,
    get_profile,
    resolve_thresholds,
)


def test_built_in_profiles_are_the_documented_set():
    assert DEFAULT_PROFILE_NAME == "general"
    assert list(PROFILES) == ["general", "vision", "tabular", "neuroscience"]
    assert all(profile.summary for profile in PROFILES.values())


def test_every_profile_override_names_a_real_threshold():
    known = {field.name for field in fields(QualityThresholds)}

    for profile in PROFILES.values():
        names = {name for name, _ in profile.overrides}
        assert names <= known
        assert profile.thresholds() == QualityThresholds(**dict(profile.overrides))


def test_general_profile_is_exactly_the_tool_defaults():
    assert PROFILES["general"].overrides == ()
    assert get_profile(None) is PROFILES["general"]
    assert get_profile("general").thresholds() == DEFAULT_THRESHOLDS


def test_profiles_override_only_their_documented_values():
    assert dict(PROFILES["vision"].overrides) == {
        "min_image_pixels": 32,
        "image_dominant_share": 0.95,
        "min_analyzable_share": 0.8,
    }
    assert dict(PROFILES["tabular"].overrides) == {
        "missing_pct_warning": 5.0,
        "missing_pct_critical": 30.0,
        "duplicate_pct_warning": 1.0,
        "duplicate_pct_critical": 5.0,
        "min_analyzable_share": 0.8,
    }
    assert dict(PROFILES["neuroscience"].overrides) == {
        "missing_pct_warning": 5.0,
        "missing_pct_critical": 25.0,
        "duplicate_pct_warning": 1.0,
        "duplicate_pct_critical": 5.0,
        "documentation_min_files": 3,
        "coverage_min_files": 3,
        "min_analyzable_share": 0.8,
    }


def test_a_profile_keeps_defaults_it_does_not_name():
    vision = get_profile("vision").thresholds()

    assert vision.min_image_pixels == 32
    assert vision.missing_pct_warning == DEFAULT_THRESHOLDS.missing_pct_warning
    assert vision.duplicate_pct_warning == DEFAULT_THRESHOLDS.duplicate_pct_warning


@pytest.mark.parametrize("name", ["neuro", "Vision", ""])
def test_unknown_profile_is_rejected_and_lists_the_available_ones(name):
    with pytest.raises(ConfigError) as error:
        get_profile(name)

    message = str(error.value)
    assert "unknown profile" in message
    assert "general" in message
    assert "neuroscience" in message
    assert "tabular" in message
    assert "vision" in message


def test_resolve_defaults_without_profile_or_config():
    thresholds, profile, source = resolve_thresholds()

    assert thresholds == DEFAULT_THRESHOLDS
    assert profile is None
    assert source is None


def test_resolve_records_an_explicit_profile():
    thresholds, profile, source = resolve_thresholds(profile="vision")

    assert thresholds == get_profile("vision").thresholds()
    assert profile == "vision"
    assert source is None


def test_resolve_records_an_explicit_general_profile():
    """Choosing ``general`` is provenance even though the values are defaults."""
    thresholds, profile, source = resolve_thresholds(profile="general")

    assert thresholds == DEFAULT_THRESHOLDS
    assert profile == "general"
    assert source is None


def test_config_overrides_a_profile_and_keeps_its_other_values(tmp_path):
    config = tmp_path / "thresholds.toml"
    config.write_text(
        "[thresholds]\nduplicate_pct_warning = 10\nduplicate_pct_critical = 20\n",
        encoding="utf-8",
    )

    thresholds, profile, source = resolve_thresholds(profile="tabular", config=config)

    assert profile == "tabular"
    assert source == str(config)
    assert thresholds.duplicate_pct_warning == 10.0
    assert thresholds.duplicate_pct_critical == 20.0
    # Values the config did not mention still come from the profile.
    assert thresholds.missing_pct_warning == 5.0
    assert thresholds.min_analyzable_share == 0.8


def test_config_validation_uses_the_profile_as_its_base(tmp_path):
    """The profile supplies missing_pct_critical=25, so 40 as a warning is invalid."""
    config = tmp_path / "thresholds.toml"
    config.write_text("[thresholds]\nmissing_pct_warning = 40\n", encoding="utf-8")

    with pytest.raises(ConfigError, match="must not exceed critical") as error:
        resolve_thresholds(profile="neuroscience", config=config)

    assert str(config) in str(error.value)


def test_a_bad_profile_name_is_reported_before_the_config_file_is_read(tmp_path):
    with pytest.raises(ConfigError, match="unknown profile"):
        resolve_thresholds(profile="bogus", config=tmp_path / "missing.toml")
