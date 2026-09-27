from PIL import Image

from dataset_doctor.analyzers import (
    ANALYZERS,
    analyze_file,
    get_analyzer,
    is_supported,
    supported_extensions,
)
from dataset_doctor.analyzers.csv import analyze_csv


def test_known_extensions_are_supported():
    for extension in (".csv", ".tsv", ".json", ".jsonl", ".png", ".jpg", ".tiff", ".npy", ".npz"):
        assert is_supported(extension)


def test_extension_lookup_ignores_case_and_a_missing_dot():
    assert get_analyzer(".CSV") is analyze_csv
    assert get_analyzer("csv") is analyze_csv
    assert is_supported("PNG")


def test_unknown_extension_is_not_supported():
    assert get_analyzer(".xyz") is None
    assert not is_supported(".xyz")


def test_supported_extensions_are_sorted():
    assert supported_extensions() == sorted(ANALYZERS)


def test_analyze_file_returns_none_for_unsupported_files(tmp_path):
    path = tmp_path / "notes.txt"
    path.write_text("hello", encoding="utf-8")

    assert analyze_file(path) is None


def test_analyzers_without_sample_size_are_called_without_one(tmp_path):
    """Images have no rows: the dispatcher must not pass ``sample_size``."""
    path = tmp_path / "image.png"
    Image.new("RGB", (32, 32), (10, 20, 30)).save(path)

    result = analyze_file(path, sample_size=5)

    assert result is not None
    assert result.ok
    assert result.details["width"] == 32


def test_sample_size_is_forwarded_to_analyzers_that_support_it(tmp_path):
    path = tmp_path / "data.csv"
    rows = "\n".join(str(index) for index in range(50))
    path.write_text(f"value\n{rows}\n", encoding="utf-8")

    result = analyze_file(path, sample_size=5)

    assert result.details["rows"] == 5
    assert result.details["truncated"] is True


def test_dispatcher_turns_analyzer_crashes_into_error_results(tmp_path, monkeypatch):
    def exploding_analyzer(path, sample_size=1000):
        raise RuntimeError("boom")

    monkeypatch.setitem(ANALYZERS, ".csv", exploding_analyzer)

    result = analyze_file(tmp_path / "data.csv")

    assert result is not None
    assert not result.ok
    assert result.error == "RuntimeError: boom"


def test_missing_file_is_reported_as_an_error_not_an_exception(tmp_path):
    result = analyze_file(tmp_path / "nope.csv")

    assert result is not None
    assert not result.ok
    assert "FileNotFoundError" in result.error
