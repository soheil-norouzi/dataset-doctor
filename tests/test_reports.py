import json

from rich.console import Console

from dataset_doctor.analyzers import analyze_file
from dataset_doctor.reports.console import (
    format_rows,
    print_analysis_report,
    print_dataset_summary,
    print_observations,
)
from dataset_doctor.reports.json import build_report, render_json_report
from dataset_doctor.scanner.filesystem import scan_dataset


def analyze_all(dataset):
    """Scan results in the same shape the command layer builds them."""
    return [(file, analyze_file(file.path)) for file in dataset.files]


def test_json_report_describes_dataset_and_files(sample_dataset):
    dataset = scan_dataset(sample_dataset)

    document = build_report(dataset, analyze_all(dataset))

    assert document["tool"] == "dataset-doctor"
    assert document["report_version"] == 1
    assert document["dataset"]["files"] == dataset.total_files
    assert document["dataset"]["size_bytes"] == dataset.total_size
    assert document["dataset"]["extensions"][".csv"] == {"files": 1, "size_bytes": 8}
    assert len(document["files"]) == dataset.total_files


def test_json_report_is_serializable_and_records_failures(sample_dataset):
    dataset = scan_dataset(sample_dataset)

    document = json.loads(render_json_report(dataset, analyze_all(dataset)))

    (broken,) = [entry for entry in document["files"] if entry["name"] == "broken.png"]
    assert broken["analysis"]["ok"] is False
    assert "UnidentifiedImageError" in broken["analysis"]["error"]


def test_json_report_marks_unsupported_files_as_null(sample_dataset):
    dataset = scan_dataset(sample_dataset)

    document = build_report(dataset, analyze_all(dataset))

    (notes,) = [entry for entry in document["files"] if entry["name"] == "notes.txt"]
    assert notes["analysis"] is None
    assert notes["extension"] == ".txt"


def test_json_report_keeps_analysis_details_plain(sample_dataset):
    dataset = scan_dataset(sample_dataset)

    (row,) = [
        entry
        for entry in build_report(dataset, analyze_all(dataset))["files"]
        if entry["name"] == "data.csv"
    ]

    assert row["analysis"]["details"]["column_count"] == 2
    assert isinstance(row["analysis"]["details"]["missing_pct"], float)


def test_console_report_renders_every_file(sample_dataset):
    console = Console(width=100, record=True)
    dataset = scan_dataset(sample_dataset)
    results = analyze_all(dataset)

    print_dataset_summary(console, dataset, results)
    for file, result in results:
        if result is not None:
            print_analysis_report(console, file, result)
    print_observations(console, results)

    output = console.export_text()
    assert "Dataset Doctor" in output
    assert "Composition" in output
    assert "data.csv (CSV)" in output
    assert "records.jsonl (JSON)" in output
    assert "Observations" in output


def test_format_rows_sorts_by_file_count(sample_dataset):
    dataset = scan_dataset(sample_dataset)

    rows = format_rows(dataset)

    assert rows[0][1] == max(count for _, count, _ in rows)
    assert {row[0] for row in rows} == {".csv", ".jsonl", ".png", ".txt"}


def test_observations_section_is_skipped_when_there_is_nothing_to_say(tmp_path, mouse_csv):
    clean = tmp_path / "clean"
    clean.mkdir()
    (clean / "data.csv").write_text(mouse_csv.read_text(encoding="utf-8"), encoding="utf-8")
    dataset = scan_dataset(clean)

    console = Console(width=100, record=True)
    print_observations(console, analyze_all(dataset))

    assert console.export_text() == ""
