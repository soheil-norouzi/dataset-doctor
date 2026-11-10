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


def test_excludes_matching_files_and_records_the_pattern(tmp_path):
    (tmp_path / "keep.csv").write_text("x\n", encoding="utf-8")
    (tmp_path / ".DS_Store").write_text("junk", encoding="utf-8")

    dataset = scan_dataset(tmp_path, exclude=[".DS_Store"])

    assert [file.path.name for file in dataset.files] == ["keep.csv"]
    assert [item.path.name for item in dataset.excluded] == [".DS_Store"]
    assert dataset.excluded[0].pattern == ".DS_Store"


def test_excluding_a_folder_removes_everything_below_it(tmp_path):
    (tmp_path / "logs" / "deep").mkdir(parents=True)
    (tmp_path / "logs" / "run.txt").write_text("x\n", encoding="utf-8")
    (tmp_path / "logs" / "deep" / "old.txt").write_text("x\n", encoding="utf-8")
    (tmp_path / "data.csv").write_text("x\n", encoding="utf-8")

    dataset = scan_dataset(tmp_path, exclude=["logs"])

    assert [file.path.name for file in dataset.files] == ["data.csv"]
    assert dataset.excluded_count == 2


def test_excluded_and_included_files_add_up_to_the_folder(tmp_path):
    (tmp_path / "a.csv").write_text("x\n", encoding="utf-8")
    (tmp_path / "b.tmp").write_text("x\n", encoding="utf-8")

    dataset = scan_dataset(tmp_path, exclude=["*.tmp"])

    assert dataset.total_files == 1
    assert dataset.excluded_count == 1
    assert dataset.files_on_disk == 2


def test_exclude_patterns_are_normalised_and_kept_on_the_dataset(tmp_path):
    (tmp_path / "a.csv").write_text("x\n", encoding="utf-8")

    dataset = scan_dataset(tmp_path, exclude=["  ./logs/  ", "logs"])

    assert dataset.exclude_patterns == ("logs",)


def test_excluding_everything_is_an_empty_dataset_not_an_error(tmp_path):
    (tmp_path / "a.csv").write_text("x\n", encoding="utf-8")
    (tmp_path / "b.csv").write_text("x\n", encoding="utf-8")

    dataset = scan_dataset(tmp_path, exclude=["*"])

    assert dataset.total_files == 0
    assert dataset.total_size == 0
    assert dataset.excluded_count == 2
    assert dataset.files_on_disk == 2


def test_without_patterns_nothing_is_excluded(tmp_path):
    (tmp_path / "a.csv").write_text("x\n", encoding="utf-8")

    dataset = scan_dataset(tmp_path)

    assert dataset.excluded == []
    assert dataset.exclude_patterns == ()
    assert dataset.files_on_disk == dataset.total_files


def test_patterns_that_match_nothing_are_reported(tmp_path):
    """A too-narrow pattern is a silent no-op unless the dataset says so."""
    (tmp_path / "a.csv").write_text("x\n", encoding="utf-8")

    dataset = scan_dataset(tmp_path, exclude=["*.tmp", "raw/*"])

    assert dataset.excluded_count == 0
    assert dataset.unmatched_patterns == ("*.tmp", "raw/*")


def test_only_the_patterns_that_matched_are_marked_as_unmatched(tmp_path):
    (tmp_path / "a.csv").write_text("x\n", encoding="utf-8")
    (tmp_path / "b.tmp").write_text("x\n", encoding="utf-8")

    dataset = scan_dataset(tmp_path, exclude=["*.tmp", "*.bak"])

    assert dataset.excluded_count == 1
    assert dataset.unmatched_patterns == ("*.bak",)
