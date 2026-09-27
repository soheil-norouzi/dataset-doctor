import pytest

from dataset_doctor.scanner.filesystem import scan_dataset


def test_scans_every_file_recursively(tmp_path):
    (tmp_path / "nested").mkdir()
    (tmp_path / "a.csv").write_text("x\n1\n", encoding="utf-8")
    (tmp_path / "nested" / "b.json").write_text("{}", encoding="utf-8")

    dataset = scan_dataset(tmp_path)

    assert dataset.total_files == 2
    assert {file.path.name for file in dataset.files} == {"a.csv", "b.json"}


def test_records_extension_and_size(tmp_path):
    (tmp_path / "a.CSV").write_text("x\n1\n", encoding="utf-8")

    (file,) = scan_dataset(tmp_path).files

    assert file.extension == ".csv"
    assert file.size == 4
    assert file.path == tmp_path / "a.CSV"


def test_files_are_returned_in_a_stable_order(tmp_path):
    for name in ("c.csv", "a.csv", "b.csv"):
        (tmp_path / name).write_text("x\n", encoding="utf-8")

    first = [file.path.name for file in scan_dataset(tmp_path).files]
    second = [file.path.name for file in scan_dataset(tmp_path).files]

    assert first == sorted(first)
    assert first == second


def test_empty_directory_is_not_an_error(tmp_path):
    dataset = scan_dataset(tmp_path)

    assert dataset.total_files == 0
    assert dataset.total_size == 0
    assert dataset.format_breakdown == {}


def test_missing_path_raises_file_not_found(tmp_path):
    with pytest.raises(FileNotFoundError, match="does not exist"):
        scan_dataset(tmp_path / "missing")


def test_file_instead_of_directory_raises(tmp_path):
    path = tmp_path / "a.csv"
    path.write_text("x\n", encoding="utf-8")

    with pytest.raises(NotADirectoryError, match="not a directory"):
        scan_dataset(path)


def test_accepts_a_string_path(tmp_path):
    (tmp_path / "a.csv").write_text("x\n", encoding="utf-8")

    assert scan_dataset(str(tmp_path)).total_files == 1
