import json
from pathlib import Path

from dataset_doctor.models import AnalysisResult, DatasetInfo, FileInfo


def make_file(name: str, size: int) -> FileInfo:
    """A FileInfo without touching the filesystem."""
    path = Path(name)
    return FileInfo(path=path, extension=path.suffix.lower(), size=size)


def test_total_files_counts_the_file_list():
    dataset = DatasetInfo(path=Path("d"), files=[make_file("a.csv", 10), make_file("b.png", 20)])
    assert dataset.total_files == 2


def test_total_size_sums_file_sizes():
    dataset = DatasetInfo(path=Path("d"), files=[make_file("a.csv", 10), make_file("b.png", 20)])
    assert dataset.total_size == 30


def test_empty_dataset_has_zero_totals():
    dataset = DatasetInfo(path=Path("d"), files=[])
    assert dataset.total_files == 0
    assert dataset.total_size == 0


def test_format_breakdown_groups_by_extension():
    dataset = DatasetInfo(
        path=Path("d"),
        files=[make_file("a.csv", 10), make_file("b.csv", 5), make_file("c.png", 7)],
    )
    assert dataset.format_breakdown == {".csv": (2, 15), ".png": (1, 7)}


def test_format_breakdown_keeps_extensionless_files_under_an_empty_key():
    dataset = DatasetInfo(path=Path("d"), files=[make_file("README", 3)])
    assert dataset.format_breakdown == {"": (1, 3)}


def test_analysis_result_is_ok_when_there_is_no_error():
    result = AnalysisResult(file_type="CSV", details={"rows": 3})
    assert result.ok is True
    assert result.warnings == []
    assert result.details == {"rows": 3}


def test_analysis_result_is_not_ok_when_it_carries_an_error():
    result = AnalysisResult(file_type="CSV", error="file is empty")
    assert result.ok is False


def test_analysis_result_to_dict_is_json_serializable():
    result = AnalysisResult(
        file_type="CSV",
        details={"rows": 3, "column_stats": {"age": {"mean": 22.5}}},
        warnings=["only the first 3 rows were analyzed"],
    )

    document = json.loads(json.dumps(result.to_dict()))

    assert document["file_type"] == "CSV"
    assert document["ok"] is True
    assert document["error"] is None
    assert document["warnings"] == ["only the first 3 rows were analyzed"]
    assert document["details"]["column_stats"]["age"]["mean"] == 22.5
