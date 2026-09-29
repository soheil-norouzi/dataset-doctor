import json

from dataset_doctor.analyzers.csv import analyze_csv


def test_reports_rows_columns_and_missing_values(mouse_csv):
    result = analyze_csv(mouse_csv)

    assert result.ok
    assert result.details["rows"] == 3
    assert result.details["column_count"] == 3
    assert result.details["missing_values"] == 1
    assert result.details["missing_pct"] == 11.11


def test_column_count_is_not_overwritten_by_the_column_details(mouse_csv):
    """Regression: the count used to be stored under the same key as the stats."""
    details = analyze_csv(mouse_csv).details

    assert details["column_count"] == 3
    assert isinstance(details["column_stats"], dict)
    assert set(details["column_stats"]) == {"name", "age", "score"}


def test_details_hold_plain_python_values(mouse_csv):
    result = analyze_csv(mouse_csv)
    stats = result.details["column_stats"]

    assert isinstance(stats["age"]["mean"], float)
    assert isinstance(stats["age"]["missing"], int)
    assert isinstance(stats["name"]["unique"], int)
    # np.float64 would make this raise
    json.dumps(result.to_dict())


def test_numeric_columns_carry_spread_statistics(mouse_csv):
    age = analyze_csv(mouse_csv).details["column_stats"]["age"]

    assert age["min"] == 20.0
    assert age["max"] == 25.0
    assert age["mean"] == 22.5
    assert age["median"] == 22.5


def test_text_columns_carry_lengths_and_sample_values(mouse_csv):
    name = analyze_csv(mouse_csv).details["column_stats"]["name"]

    assert name["avg_length"] == 6.0
    assert name["sample_values"] == ["mouse1", "mouse2", "mouse3"]


def test_duplicate_rows_are_counted(tmp_path):
    """The count is a fact; deciding it matters is the quality layer's job."""
    path = tmp_path / "dupes.csv"
    path.write_text("a,b\n1,2\n1,2\n3,4\n", encoding="utf-8")

    result = analyze_csv(path)

    assert result.details["duplicate_rows"] == 1
    assert result.details["duplicate_pct"] == 33.33


def test_sample_size_truncates_and_says_so(tmp_path):
    path = tmp_path / "long.csv"
    path.write_text(_csv_with_rows(100), encoding="utf-8")

    result = analyze_csv(path, sample_size=10)

    assert result.details["rows"] == 10
    assert result.details["truncated"] is True
    assert result.details["sample_size"] == 10
    assert any("first 10 rows" in warning for warning in result.warnings)


def test_complete_file_is_not_marked_as_truncated(mouse_csv):
    result = analyze_csv(mouse_csv, sample_size=10)

    assert result.details["truncated"] is False
    assert result.details["sample_size"] is None
    assert result.warnings == []


def test_tsv_files_use_a_tab_separator(tmp_path):
    path = tmp_path / "data.tsv"
    path.write_text("a\tb\n1\t2\n", encoding="utf-8")

    result = analyze_csv(path)

    assert result.details["column_count"] == 2
    assert not any("separator" in warning for warning in result.warnings)


def test_single_column_file_warns_about_the_separator(tmp_path):
    path = tmp_path / "semicolons.csv"
    path.write_text("a;b\n1;2\n", encoding="utf-8")

    result = analyze_csv(path)

    assert result.details["column_count"] == 1
    assert any("separator" in warning for warning in result.warnings)


def test_header_only_file_is_reported_with_a_warning(tmp_path):
    path = tmp_path / "header.csv"
    path.write_text("a,b\n", encoding="utf-8")

    result = analyze_csv(path)

    assert result.ok
    assert result.details["rows"] == 0
    assert any("no data rows" in warning for warning in result.warnings)


def test_high_missing_rate_is_measured(tmp_path):
    path = tmp_path / "missing.csv"
    path.write_text("a,b\n1,\n,\n,\n,\n,\n", encoding="utf-8")

    result = analyze_csv(path)

    # 9 of the 10 cells are empty, and the analyzer reports exactly that
    assert result.details["missing_pct"] == 90.0
    assert result.details["missing_values"] == 9
    assert result.warnings == []


def test_fully_empty_column_is_visible_in_the_column_stats(tmp_path):
    path = tmp_path / "empty_column.csv"
    path.write_text("a,b\n1,\n2,\n", encoding="utf-8")

    stats = analyze_csv(path).details["column_stats"]["b"]

    assert stats["values"] == 0
    assert stats["missing"] == 2
    assert stats["missing_pct"] == 100.0


def test_threshold_judgements_are_left_to_the_quality_layer(tmp_path):
    """No analyzer warning may depend on a threshold; checks own those."""
    path = tmp_path / "missing.csv"
    path.write_text("a,b\n1,\n,\n,\n,\n,\n", encoding="utf-8")

    assert analyze_csv(path).warnings == []


def test_wide_tables_cap_the_column_details(tmp_path):
    columns = [f"c{index}" for index in range(60)]
    header = ",".join(columns)
    values = ",".join("1" for _ in columns)
    path = tmp_path / "wide.csv"
    path.write_text(f"{header}\n{values}\n", encoding="utf-8")

    result = analyze_csv(path)

    assert result.details["column_count"] == 60
    assert len(result.details["column_stats"]) == 50
    assert any("omitted" in warning for warning in result.warnings)


def test_empty_file_fails_without_raising(tmp_path):
    path = tmp_path / "empty.csv"
    path.write_text("", encoding="utf-8")

    result = analyze_csv(path)

    assert not result.ok
    assert result.error == "file is empty"


def test_missing_file_fails_without_raising(tmp_path):
    result = analyze_csv(tmp_path / "nope.csv")

    assert not result.ok
    assert "FileNotFoundError" in result.error


def test_memory_usage_is_reported(mouse_csv):
    assert analyze_csv(mouse_csv).details["memory_bytes"] > 0


def _csv_with_rows(count: int) -> str:
    """A one-column CSV with ``count`` numeric rows."""
    rows = "\n".join(str(index) for index in range(count))
    return f"value\n{rows}\n"
