import json

from dataset_doctor.analyzers.json import analyze_json


def test_jsonl_reports_records_fields_and_missing_values(mouse_jsonl):
    result = analyze_json(mouse_jsonl)

    assert result.ok
    assert result.details["format"] == "JSONL"
    assert result.details["records"] == 5
    assert result.details["field_count"] == 4
    assert result.details["missing_values"] == 2
    assert result.details["missing_pct"] == 10.0


def test_field_count_is_not_overwritten_by_the_field_details(mouse_jsonl):
    """Regression: the count used to be stored under the same key as the stats."""
    details = analyze_json(mouse_jsonl).details

    assert details["field_count"] == 4
    assert set(details["field_stats"]) == {"name", "age", "city", "salary"}


def test_array_document_is_detected_as_json(tmp_path):
    path = tmp_path / "array.json"
    path.write_text(json.dumps([{"a": 1}, {"a": 2}]), encoding="utf-8")

    result = analyze_json(path)

    assert result.details["format"] == "JSON"
    assert result.details["records"] == 2


def test_pretty_printed_document_is_not_mistaken_for_jsonl(tmp_path):
    path = tmp_path / "pretty.json"
    path.write_text('{\n  "experiment": "mouse01",\n  "n": 3\n}\n', encoding="utf-8")

    result = analyze_json(path)

    assert result.details["format"] == "JSON"
    assert result.details["records"] == 1
    assert result.details["field_count"] == 2


def test_single_object_document_is_one_record(tmp_path):
    path = tmp_path / "metadata.json"
    path.write_text('{"experiment": "mouse01"}', encoding="utf-8")

    result = analyze_json(path)

    assert result.ok
    assert result.details["records"] == 1
    assert result.details["field_count"] == 1


def test_nested_objects_are_flattened(tmp_path):
    path = tmp_path / "nested.json"
    path.write_text('{"id": 1, "meta": {"subject": "m1"}}', encoding="utf-8")

    details = analyze_json(path).details

    assert details["nested_fields"] == 1
    assert details["max_nesting_depth"] == 1
    assert "meta.subject" in details["field_stats"]


def test_scalar_records_are_wrapped_into_a_field(tmp_path):
    path = tmp_path / "numbers.jsonl"
    path.write_text("1\n2\n3\n", encoding="utf-8")

    details = analyze_json(path).details

    assert details["records"] == 3
    assert list(details["field_stats"]) == ["value"]


def test_malformed_lines_are_skipped_with_a_warning(tmp_path):
    path = tmp_path / "broken.jsonl"
    path.write_text('{"a": 1}\nnot json\n{"a": 2}\n', encoding="utf-8")

    result = analyze_json(path)

    assert result.ok
    assert result.details["records"] == 2
    assert any("not valid JSON" in warning for warning in result.warnings)


def test_sample_size_truncates_records_and_says_so(mouse_jsonl):
    result = analyze_json(mouse_jsonl, sample_size=2)

    assert result.details["records"] == 2
    assert result.details["truncated"] is True
    assert any("first 2 records" in warning for warning in result.warnings)


def test_empty_array_is_a_result_not_a_failure(tmp_path):
    path = tmp_path / "empty.json"
    path.write_text("[]", encoding="utf-8")

    result = analyze_json(path)

    assert result.ok
    assert result.details["records"] == 0
    assert result.warnings == ["no records found"]


def test_nested_lists_do_not_crash_the_field_statistics(tmp_path):
    path = tmp_path / "lists.jsonl"
    path.write_text('{"tags": ["a", "b"]}\n{"tags": ["a"]}\n', encoding="utf-8")

    result = analyze_json(path)

    assert result.ok
    assert result.details["field_stats"]["tags"]["unique"] == 2


def test_empty_file_fails_without_raising(tmp_path):
    path = tmp_path / "empty.jsonl"
    path.write_text("", encoding="utf-8")

    result = analyze_json(path)

    assert not result.ok
    assert result.error == "file is empty"


def test_invalid_json_fails_without_raising(tmp_path):
    path = tmp_path / "broken.json"
    path.write_text("{not json", encoding="utf-8")

    result = analyze_json(path)

    assert not result.ok
    assert "JSONDecodeError" in result.error
