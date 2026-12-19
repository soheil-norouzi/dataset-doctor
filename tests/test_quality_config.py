"""
Thresholds files: which overrides are accepted, and which mistakes are refused.

A configuration file that is silently half-applied is worse than no
configuration file, so most of these tests are about rejection: unknown keys,
misspelled sections, wrong types, and values outside the range they claim.
"""

from dataclasses import fields

import pytest

from dataset_doctor.quality.config import (
    _COUNT_FIELDS,
    _PERCENT_FIELDS,
    _SHARE_FIELDS,
    DEFAULT_THRESHOLDS,
    ConfigError,
    QualityThresholds,
    load_thresholds,
    thresholds_from_mapping,
)


def write(tmp_path, text, name="thresholds.toml"):
    path = tmp_path / name
    path.write_text(text, encoding="utf-8")
    return path


def test_every_threshold_field_declares_a_unit():
    """A new field must be classified, or the loader would not know how to check it."""
    declared = {field.name for field in fields(QualityThresholds)}

    assert declared == _COUNT_FIELDS | _PERCENT_FIELDS | _SHARE_FIELDS


def test_defaults_are_valid():
    assert DEFAULT_THRESHOLDS.missing_pct_warning == 10.0


def test_a_file_may_override_only_the_keys_it_cares_about(tmp_path):
    path = write(tmp_path, "[thresholds]\nmissing_pct_warning = 2.5\n")

    thresholds = load_thresholds(path)

    assert thresholds.missing_pct_warning == 2.5
    assert thresholds.missing_pct_critical == DEFAULT_THRESHOLDS.missing_pct_critical


def test_a_file_may_override_every_key(tmp_path):
    path = write(
        tmp_path,
        """[thresholds]
missing_pct_warning = 1
missing_pct_critical = 2
max_missing_columns = 3
duplicate_pct_warning = 4
duplicate_pct_critical = 5
class_balance_pct_warning = 6
class_balance_pct_critical = 7
min_image_pixels = 6
image_dominant_share = 0.7
documentation_min_files = 8
min_analyzable_share = 0.9
coverage_min_files = 10
max_named_files = 11
""",
    )

    assert load_thresholds(path) == QualityThresholds(
        missing_pct_warning=1,
        missing_pct_critical=2,
        max_missing_columns=3,
        duplicate_pct_warning=4,
        duplicate_pct_critical=5,
        class_balance_pct_warning=6,
        class_balance_pct_critical=7,
        min_image_pixels=6,
        image_dominant_share=0.7,
        documentation_min_files=8,
        min_analyzable_share=0.9,
        coverage_min_files=10,
        max_named_files=11,
    )


def test_an_integer_is_accepted_for_a_percentage(tmp_path):
    path = write(tmp_path, "[thresholds]\nmissing_pct_warning = 5\n")

    assert isinstance(load_thresholds(path).missing_pct_warning, float)


def test_unknown_key_is_rejected_with_the_list_of_valid_keys():
    with pytest.raises(ConfigError) as error:
        thresholds_from_mapping({"thresholds": {"missing_warning": 5}}, source="thresholds.toml")

    message = str(error.value)
    assert "missing_warning" in message
    assert "missing_pct_warning" in message


def test_missing_section_is_an_error_not_silent_defaults():
    with pytest.raises(ConfigError, match="no \\[thresholds\\] table"):
        thresholds_from_mapping({}, source="thresholds.toml")


def test_misspelled_section_is_rejected():
    with pytest.raises(ConfigError, match="unknown section"):
        thresholds_from_mapping({"threshold": {"missing_pct_warning": 5}}, source="t.toml")


def test_section_must_be_a_table():
    with pytest.raises(ConfigError, match="must be a table"):
        thresholds_from_mapping({"thresholds": 5}, source="t.toml")


def test_invalid_toml_names_the_file(tmp_path):
    path = write(tmp_path, "[thresholds\nmissing_pct_warning = 5\n")

    with pytest.raises(ConfigError, match="not valid TOML") as error:
        load_thresholds(path)

    assert str(path) in str(error.value)


def test_missing_file_names_the_path(tmp_path):
    with pytest.raises(ConfigError, match="could not read"):
        load_thresholds(tmp_path / "absent.toml")


@pytest.mark.parametrize(
    ("key", "value"),
    [
        ("max_named_files", 1.5),
        ("max_named_files", "5"),
        ("max_named_files", True),
        ("missing_pct_warning", "ten"),
        ("missing_pct_warning", False),
    ],
)
def test_values_must_have_the_declared_type(key, value):
    with pytest.raises(ConfigError, match=key):
        thresholds_from_mapping({"thresholds": {key: value}}, source="t.toml")


@pytest.mark.parametrize(
    ("key", "value"),
    [
        ("missing_pct_warning", -1),
        ("missing_pct_critical", 101),
        ("class_balance_pct_warning", -1),
        ("class_balance_pct_critical", 101),
        ("min_analyzable_share", 0.0),
        ("image_dominant_share", 2.0),
        ("max_named_files", -1),
    ],
)
def test_values_outside_their_range_are_rejected(key, value):
    with pytest.raises(ConfigError, match=key):
        thresholds_from_mapping({"thresholds": {key: value}}, source="t.toml")


def test_inverted_warning_and_critical_are_rejected():
    with pytest.raises(ConfigError, match="must not exceed critical"):
        thresholds_from_mapping(
            {"thresholds": {"duplicate_pct_warning": 30, "duplicate_pct_critical": 10}},
            source="t.toml",
        )


def test_inverted_class_balance_thresholds_are_rejected():
    with pytest.raises(ConfigError, match="must not exceed critical"):
        thresholds_from_mapping(
            {"thresholds": {"class_balance_pct_warning": 99, "class_balance_pct_critical": 90}},
            source="t.toml",
        )


def test_a_config_overrides_a_base_threshold_set():
    """Profiles pass their values as the base; unmentioned keys must survive."""
    base = QualityThresholds(missing_pct_warning=5.0, missing_pct_critical=25.0)

    thresholds = thresholds_from_mapping(
        {"thresholds": {"missing_pct_warning": 10}},
        source="t.toml",
        base=base,
    )

    assert thresholds.missing_pct_warning == 10.0
    assert thresholds.missing_pct_critical == 25.0
    assert thresholds.duplicate_pct_warning == DEFAULT_THRESHOLDS.duplicate_pct_warning
