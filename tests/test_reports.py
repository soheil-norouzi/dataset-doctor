import json
from dataclasses import fields
from datetime import datetime

from rich.console import Console

from dataset_doctor.analyzers import analyze_file
from dataset_doctor.quality import DEFAULT_THRESHOLDS, QualityThresholds, evaluate
from dataset_doctor.reports.builder import build_report
from dataset_doctor.reports.console import (
    print_dataset_summary,
    print_file_report,
    print_important_findings,
    print_report,
    print_summary_footer,
)
from dataset_doctor.reports.json import build_document, render_json_report
from dataset_doctor.scanner.filesystem import scan_dataset


def analyze_all(dataset):
    """Scan results in the same shape the command layer builds them."""
    return [(file, analyze_file(file.path)) for file in dataset.files]


def report_for(path):
    """The report model for a dataset directory, quality findings included."""
    dataset = scan_dataset(path)
    results = analyze_all(dataset)
    return build_report(dataset, results, evaluate(dataset, results))


def build(path):
    """The JSON document for a dataset, quality findings included."""
    return build_document(report_for(path))


def render(path):
    """The rendered JSON report for a dataset."""
    return render_json_report(report_for(path))


def test_json_report_describes_dataset_and_files(sample_dataset):
    dataset = scan_dataset(sample_dataset)
    document = build(sample_dataset)

    assert document["tool"] == "dataset-doctor"
    assert document["report_version"] == 1
    assert document["dataset"]["files"] == dataset.total_files
    assert document["dataset"]["size_bytes"] == dataset.total_size
    assert document["dataset"]["extensions"][".csv"] == {"files": 1, "size_bytes": 8}
    assert len(document["files"]) == dataset.total_files


def test_json_report_is_serializable_and_records_failures(sample_dataset):
    document = json.loads(render(sample_dataset))

    (broken,) = [entry for entry in document["files"] if entry["name"] == "broken.png"]
    assert broken["analysis"]["ok"] is False
    assert "UnidentifiedImageError" in broken["analysis"]["error"]


def test_json_report_marks_unsupported_files_as_null(sample_dataset):
    document = build(sample_dataset)

    (notes,) = [entry for entry in document["files"] if entry["name"] == "notes.txt"]
    assert notes["analysis"] is None
    assert notes["extension"] == ".txt"


def test_json_report_keeps_analysis_details_plain(sample_dataset):
    (row,) = [entry for entry in build(sample_dataset)["files"] if entry["name"] == "data.csv"]

    assert row["analysis"]["details"]["column_count"] == 2
    assert isinstance(row["analysis"]["details"]["missing_pct"], float)


def test_json_report_carries_the_quality_block(sample_dataset):
    quality = build(sample_dataset)["quality"]

    # 1 critical (broken image), 1 warning (8x4 image), 4 info (unsupported file
    # plus the three documentation findings)
    assert quality["counts"] == {"critical": 1, "warning": 1, "info": 4}
    assert quality["highest_severity"] == "critical"
    assert any("README" in finding["message"] for finding in quality["findings"])
    assert any(finding["path"] is None for finding in quality["findings"])
    assert any(finding["path"] is not None for finding in quality["findings"])


def test_json_per_file_findings_are_a_subset_of_the_quality_list(sample_dataset):
    document = build(sample_dataset)
    listed = {finding["message"] for finding in document["quality"]["findings"]}

    per_file = 0
    for entry in document["files"]:
        for finding in entry["findings"]:
            assert finding["message"] in listed
            assert finding["path"] == entry["path"]
            per_file += 1

    assert per_file == len(document["quality"]["findings"]) - sum(
        1 for finding in document["quality"]["findings"] if finding["path"] is None
    )


def report_for_excluded(path, patterns):
    """A report for a directory scanned with ``--exclude`` patterns."""
    dataset = scan_dataset(path, exclude=patterns)
    results = analyze_all(dataset)
    return build_report(dataset, results, evaluate(dataset, results))


def test_json_document_states_the_exclusions(tmp_path):
    """A machine consumer must be able to tell the dataset from the folder."""
    (tmp_path / "keep.csv").write_text("a\n1\n", encoding="utf-8")
    (tmp_path / "junk.tmp").write_text("x", encoding="utf-8")

    document = build_document(report_for_excluded(tmp_path, ["*.tmp"]))

    dataset = document["dataset"]
    assert dataset["files"] == 1
    assert dataset["excluded"] == 1
    assert dataset["files_on_disk"] == 2
    assert dataset["exclude_patterns"] == ["*.tmp"]
    assert dataset["excluded_examples"][0]["pattern"] == "*.tmp"
    assert dataset["excluded_examples"][0]["path"].endswith("junk.tmp")


def test_console_summary_names_the_exclusions(tmp_path):
    (tmp_path / "keep.csv").write_text("a\n1\n", encoding="utf-8")
    (tmp_path / "junk.tmp").write_text("x", encoding="utf-8")
    console = Console(width=100, record=True)

    print_dataset_summary(console, report_for_excluded(tmp_path, ["*.tmp"]))

    output = console.export_text()
    assert "by --exclude" in output
    assert "excluded by --exclude: *.tmp" in output
    assert "junk.tmp" in output


def test_console_warns_about_a_pattern_that_matched_nothing(tmp_path):
    (tmp_path / "keep.csv").write_text("a\n1\n", encoding="utf-8")
    console = Console(width=100, record=True)

    print_dataset_summary(console, report_for_excluded(tmp_path, ["raw/*"]))

    output = console.export_text()
    assert "matched no files: raw/*" in output
    assert "excluded by --exclude" not in output


def test_console_report_renders_the_whole_audit(sample_dataset):
    console = Console(width=100, record=True)

    print_report(console, report_for(sample_dataset))

    output = console.export_text()
    assert "Dataset Doctor" in output
    assert "Quality status" in output
    assert "Composition" in output
    assert "Important findings" in output
    assert "Recommendations" in output
    assert "data.csv (CSV)" in output
    assert "records.jsonl (JSON)" in output
    assert "1 file(s) failed" in output


def test_console_names_the_dataset_and_when_it_was_produced(sample_dataset):
    dataset = scan_dataset(sample_dataset)
    console = Console(width=100, record=True)

    print_report(console, report_for(sample_dataset))

    output = console.export_text()
    assert dataset.path.name in output
    assert "generated" in output
    assert "report version" in output


def test_console_composition_shows_every_file_type(sample_dataset):
    console = Console(width=100, record=True)

    print_dataset_summary(console, report_for(sample_dataset))

    output = console.export_text()
    # Rich frames tables with box drawing, so a row begins with a bar, not the value.
    rows = [line.replace("│", " ").strip() for line in output.splitlines()]
    for extension in (".csv", ".jsonl", ".png", ".txt"):
        assert any(row.startswith(extension) for row in rows)


def test_console_prints_a_per_file_finding_next_to_its_file(mouse_csv):
    report = report_for(mouse_csv.parent)
    console = Console(width=100, record=True)

    (entry,) = report.files
    print_file_report(console, entry)

    assert "warning column 'age' is 33.33% missing (1 of 3 cells)" in console.export_text()


def test_console_marks_files_no_analyzer_understands(sample_dataset):
    report = report_for(sample_dataset)
    console = Console(width=100, record=True)

    (notes,) = [entry for entry in report.files if entry.name == "notes.txt"]
    print_file_report(console, notes)

    assert "no analyzer for this file type" in console.export_text()


def test_console_finding_section_is_skipped_when_there_is_nothing_to_say(documented_dataset):
    report = report_for(documented_dataset)

    console = Console(width=100, record=True)
    print_important_findings(console, report)

    assert report.dataset_findings == ()
    assert console.export_text() == ""


def test_console_footer_always_reports_the_counts(documented_dataset):
    """A clean dataset still gets a footer: "0 critical" is worth stating."""
    console = Console(width=100, record=True)
    print_summary_footer(console, report_for(documented_dataset))

    output = console.export_text()
    assert "0 file(s) failed" in output
    assert "0 critical / 0 warning / 0 info observation(s)" in output


def test_console_and_json_report_the_same_findings(sample_dataset):
    """Two formats, one truth - the parity rule the reporting layer rests on."""
    report = report_for(sample_dataset)

    # A wide console so no cell has to be folded across lines: then every finding
    # must appear verbatim, exactly as the JSON document states it.
    console = Console(width=200, record=True)
    print_report(console, report)
    # Rich frames tables with bars; the bars are layout, so they are removed
    # before comparing against the document.
    printed = " ".join(console.export_text().replace("│", " ").split())

    findings = build_document(report)["quality"]["findings"]
    assert findings
    for finding in findings:
        assert " ".join(finding["message"].split()) in printed


def test_json_report_records_when_it_was_generated(sample_dataset):
    """The document is meant to be archived, so it has to say when it was made."""
    document = build(sample_dataset)

    generated_at = datetime.fromisoformat(document["generated_at"])
    assert generated_at.tzinfo is not None


def test_json_report_counts_add_up_to_the_file_count(sample_dataset):
    """Analyzed + failed + unsupported == files is what makes coverage checkable."""
    dataset_block = build(sample_dataset)["dataset"]

    assert (
        dataset_block["analyzed"] + dataset_block["failed"] + dataset_block["unsupported"]
        == dataset_block["files"]
    )


def test_json_report_carries_the_summary_statistics(sample_dataset):
    dataset = scan_dataset(sample_dataset)

    statistics = build(sample_dataset)["statistics"]

    assert statistics["analyzed_share_pct"] == round(3 / dataset.total_files * 100, 2)
    assert statistics["category_counts"]["integrity"] == 2

    largest = statistics["largest_files"]
    assert len(largest) == min(5, dataset.total_files)
    # The report claims to list the biggest files first, so check the claim.
    assert [item["size_bytes"] for item in largest] == sorted(
        (item["size_bytes"] for item in largest), reverse=True
    )


def test_json_report_lists_rule_based_recommendations(sample_dataset):
    document = build(sample_dataset)

    actions = [item["action"] for item in document["recommendations"]]
    checks = {item["check"] for item in document["recommendations"]}

    assert any("README" in action for action in actions)
    assert "metadata" in checks
    assert all(
        item["severity"] in {"info", "warning", "critical"} for item in document["recommendations"]
    )


def report_with_thresholds(path, thresholds, source, *, profile=None):
    """A report built with an explicit threshold set and provenance."""
    dataset = scan_dataset(path)
    results = analyze_all(dataset)
    return build_report(
        dataset,
        results,
        evaluate(dataset, results, thresholds),
        thresholds=thresholds,
        thresholds_source=source,
        profile=profile,
    )


def test_json_report_records_the_effective_thresholds(sample_dataset):
    """The document quotes the values, not only the file name they came from."""
    thresholds = build(sample_dataset)["thresholds"]

    assert thresholds["profile"] is None
    assert thresholds["source"] is None
    assert thresholds["values"] == {
        field.name: getattr(DEFAULT_THRESHOLDS, field.name) for field in fields(QualityThresholds)
    }


def test_json_report_records_a_config_file_and_its_overrides(sample_dataset):
    report = report_with_thresholds(
        sample_dataset,
        QualityThresholds(missing_pct_warning=2.5),
        "configs/thresholds.toml",
    )

    thresholds = build_document(report)["thresholds"]
    assert thresholds["source"] == "configs/thresholds.toml"
    assert thresholds["values"]["missing_pct_warning"] == 2.5
    assert thresholds["values"]["missing_pct_critical"] == DEFAULT_THRESHOLDS.missing_pct_critical


def test_console_header_names_the_default_thresholds(sample_dataset):
    console = Console(width=200, record=True)

    print_report(console, report_for(sample_dataset))

    assert "thresholds: defaults" in console.export_text()


def test_console_header_names_the_config_file(sample_dataset):
    report = report_with_thresholds(
        sample_dataset, QualityThresholds(max_named_files=3), "configs/thresholds.toml"
    )
    console = Console(width=200, record=True)

    print_report(console, report)

    assert "thresholds: configs/thresholds.toml" in console.export_text()


def test_json_report_records_a_profile_and_its_values(sample_dataset):
    report = report_with_thresholds(
        sample_dataset,
        QualityThresholds(min_image_pixels=32),
        None,
        profile="vision",
    )

    thresholds = build_document(report)["thresholds"]
    assert thresholds["profile"] == "vision"
    assert thresholds["source"] is None
    assert thresholds["values"]["min_image_pixels"] == 32


def test_console_header_names_a_profile_and_a_config_file(sample_dataset):
    report = report_with_thresholds(
        sample_dataset,
        QualityThresholds(min_image_pixels=32, max_named_files=3),
        "configs/thresholds.toml",
        profile="vision",
    )
    console = Console(width=200, record=True)

    print_report(console, report)

    assert "thresholds: profile vision + configs/thresholds.toml" in console.export_text()
