"""The ``--exclude`` pattern language, tested rule by rule.

These tests are the specification: the README documents the same rules, and the
scanner and report tests only check that the matcher is wired in correctly.
"""

import pytest

from dataset_doctor.scanner.excludes import match_exclude, normalize_patterns


@pytest.mark.parametrize(
    ("path", "patterns", "expected"),
    [
        # A pattern without "/" is tried against every path component.
        ("notes.tmp", ["*.tmp"], "*.tmp"),
        ("deep/nested/notes.tmp", ["*.tmp"], "*.tmp"),
        ("src/pkg/__pycache__/mod.pyc", ["__pycache__"], "__pycache__"),
        ("deep/.DS_Store", [".DS_Store"], ".DS_Store"),
        # "*" stays inside one folder name ...
        ("raw/a.csv", ["raw/*.csv"], "raw/*.csv"),
        ("raw/2024/a.csv", ["raw/*.csv"], None),
        ("root/raw/a.csv", ["raw/*.csv"], None),
        # ... while "**" crosses folders.
        ("raw/2024/a.csv", ["raw/**"], "raw/**"),
        ("raw/a.csv", ["raw/**"], "raw/**"),
        ("a/b/c.bak", ["**/*.bak"], "**/*.bak"),
        ("c.bak", ["**/*.bak"], "**/*.bak"),
        # A path pattern that names a folder excludes everything below it.
        ("logs/run.txt", ["logs"], "logs"),
        ("logs/deep/run.txt", ["logs"], "logs"),
        # Character classes behave as in the shell.
        ("run-1.log", ["run-[0-9].log"], "run-[0-9].log"),
        ("run-x.log", ["run-[0-9].log"], None),
        # Unrelated files stay in.
        ("data.csv", ["*.tmp"], None),
        ("README.md", ["raw/**"], None),
    ],
)
def test_match_exclude(path, patterns, expected):
    assert match_exclude(path, patterns) == expected


def test_first_matching_pattern_is_reported():
    """The report names the rule that actually hid the file, not just any rule."""
    assert match_exclude("logs/run.txt", ["*.txt", "logs"]) == "*.txt"


def test_matching_is_case_sensitive_on_every_platform():
    assert match_exclude("DATA.CSV", ["*.csv"]) is None
    assert match_exclude("DATA.CSV", ["*.CSV"]) == "*.CSV"


def test_no_patterns_never_excludes():
    assert match_exclude("anything/at/all.csv", ()) is None


def test_normalize_strips_whitespace_slashes_and_duplicates():
    assert normalize_patterns(["  ./logs/  ", "logs", "logs/"]) == ("logs",)


def test_normalize_accepts_windows_separators():
    assert normalize_patterns(["raw\\2024\\*.csv"]) == ("raw/2024/*.csv",)


def test_normalize_collapses_repeated_separators():
    assert normalize_patterns(["raw//2024///*.csv"]) == ("raw/2024/*.csv",)


def test_normalize_drops_empty_patterns():
    """``--exclude ""`` is a typo, not a rule that excludes the whole dataset."""
    assert normalize_patterns(["", "   ", "/"]) == ()
