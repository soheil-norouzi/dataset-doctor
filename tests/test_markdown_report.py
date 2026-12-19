"""
The Markdown dataset card: what a dataset ships with.

These tests check the promises the document makes - it describes only what was
measured, it says how much of the folder it covers, it keeps long inventories
readable, and it never lets a dataset value break the table it sits in.
"""

import numpy as np

from dataset_doctor.analyzers import analyze_file
from dataset_doctor.quality import DEFAULT_THRESHOLDS, QualityThresholds, evaluate
from dataset_doctor.reports.builder import build_report
from dataset_doctor.reports.markdown import render_markdown_report
from dataset_doctor.scanner.filesystem import scan_dataset


def report_for(
    path,
    *,
    label_column=None,
    sample_size=1000,
    thresholds=None,
    thresholds_source=None,
    profile=None,
    exclude=None,
):
    """A report built the way the command layer builds one."""
    dataset = scan_dataset(path, exclude=exclude or [])
    results = [(file, analyze_file(file.path, sample_size=sample_size)) for file in dataset.files]
    return build_report(
        dataset,
        results,
        evaluate(dataset, results, thresholds, label_column=label_column),
        thresholds=thresholds or DEFAULT_THRESHOLDS,
        thresholds_source=thresholds_source,
        profile=profile,
    )


def test_markdown_card_states_the_dataset_and_how_much_was_analyzed(sample_dataset):
    card = render_markdown_report(report_for(sample_dataset))

    assert card.startswith("# dataset\n")
    assert "| Files | 5 (3 analyzed, 1 failed, 1 unsupported) |" in card
    assert "**Coverage:** 3 of 5 files could be analyzed (60.0%)." in card
    assert "1 file could not be read" in card
    assert "1 file had a type no analyzer supports" in card


def test_markdown_card_documents_tables_and_records(mouse_csv, mouse_jsonl):
    card = render_markdown_report(report_for(mouse_csv.parent))

    assert "## Variables" in card
    assert "### `data.csv`" in card
    assert "3 rows, 3 columns." in card
    assert "| age | float64 | 2 | 1 (33.33%) | 2 | 20.0 – 25.0 |" in card
    assert "| name | str | 3 | 0 (0.0%) | 3 | mouse1, mouse2, mouse3 |" in card
    assert "### `data.jsonl`" in card
    assert "5 records, 4 fields." in card
    assert "| city | str | 5 | 0 (0.0%) | 4 | New York, Los Angeles, Chicago |" in card


def test_markdown_card_documents_arrays_and_images(sample_dataset, make_npy):
    make_npy(np.arange(4), name="dataset/array.npy")

    card = render_markdown_report(report_for(sample_dataset))

    assert "## Arrays" in card
    assert "### `array.npy`" in card
    assert "| array | (4,) | int64 | 4 | 0 – 3 | 1.5 |" in card
    assert "## Images" in card
    assert "| `images/red.png` | 8 x 4 | RGB | PNG |" in card


def test_markdown_card_says_when_measurements_describe_a_sample(mouse_csv):
    card = render_markdown_report(report_for(mouse_csv.parent, sample_size=2))

    assert "2 rows, 3 columns." in card
    assert "Only a sample was analyzed" in card


def test_markdown_card_quotes_findings_with_their_evidence(tmp_path):
    rows = "\n".join(f"s{index},control" for index in range(9)) + "\ns10,disease"
    (tmp_path / "labels.csv").write_text(f"subject,label\n{rows}\n", encoding="utf-8")

    card = render_markdown_report(report_for(tmp_path, label_column="label"))

    assert "| warning | `class_balance` |" in card
    assert "label column 'label' holds 2 classes among 10 labels" in card
    assert "`labels.csv`" in card


def test_markdown_card_states_the_rule_based_next_steps(tmp_path):
    rows = "\n".join("control" for _ in range(9)) + "\ndisease"
    (tmp_path / "labels.csv").write_text(f"label\n{rows}\n", encoding="utf-8")

    card = render_markdown_report(report_for(tmp_path, label_column="label"))

    assert "## Next steps" in card
    assert (
        "**Check whether the class split matches the intended prevalence** "
        "(`class_balance`)" in card
    )
    assert "Affects 1 finding; for example `labels.csv`." in card


def test_markdown_card_records_its_scope(tmp_path):
    (tmp_path / "keep.csv").write_text("a\n1\n", encoding="utf-8")
    (tmp_path / "junk.tmp").write_text("x", encoding="utf-8")

    card = render_markdown_report(report_for(tmp_path, exclude=["*.tmp", "*.log"]))

    assert "## Scope and provenance" in card
    assert "- **Excluded:** 1 file matched `*.tmp`. Examples: `junk.tmp`." in card
    assert "- **Unmatched patterns:** `*.log` matched no file." in card
    assert "- **Quality profile:** default (`general`)." in card
    assert "- **Quality thresholds:** the tool defaults." in card


def test_markdown_card_records_a_threshold_file_and_its_values(tmp_path):
    (tmp_path / "data.csv").write_text("a\n1\n", encoding="utf-8")
    thresholds = QualityThresholds(class_balance_pct_warning=95.0)

    card = render_markdown_report(
        report_for(tmp_path, thresholds=thresholds, thresholds_source="thresholds.toml")
    )

    assert "- **Quality thresholds:** `thresholds.toml` (recorded below)." in card
    assert "### Effective thresholds" in card
    assert "| class_balance_pct_warning | 95.0 |" in card


def test_markdown_card_records_a_profile_and_its_effective_thresholds(tmp_path):
    (tmp_path / "data.csv").write_text("a\n1\n", encoding="utf-8")
    thresholds = QualityThresholds(
        missing_pct_warning=5.0,
        missing_pct_critical=30.0,
        duplicate_pct_warning=1.0,
        duplicate_pct_critical=5.0,
        min_analyzable_share=0.8,
    )

    card = render_markdown_report(report_for(tmp_path, thresholds=thresholds, profile="tabular"))

    assert "- **Quality profile:** `tabular`." in card
    assert "- **Quality thresholds:** the `tabular` profile (recorded below)." in card
    assert "### Effective thresholds" in card
    assert "| missing_pct_warning | 5.0 |" in card


def test_markdown_card_records_config_applied_over_a_profile(tmp_path):
    (tmp_path / "data.csv").write_text("a\n1\n", encoding="utf-8")

    card = render_markdown_report(
        report_for(
            tmp_path,
            thresholds=QualityThresholds(missing_pct_warning=5.0),
            thresholds_source="thresholds.toml",
            profile="tabular",
        )
    )

    assert (
        "- **Quality thresholds:** `thresholds.toml` on top of the `tabular` profile "
        "(recorded below)." in card
    )


def test_markdown_card_survives_an_empty_dataset(tmp_path):
    card = render_markdown_report(report_for(tmp_path))

    assert "The dataset contains no files, so there is nothing to describe." in card
    assert "## Files" not in card
    assert "## Variables" not in card
    assert "## Data quality" in card


def test_markdown_card_keeps_pipes_inside_table_cells(tmp_path):
    (tmp_path / "data.csv").write_text("a|b,c\n1,2\n", encoding="utf-8")

    card = render_markdown_report(report_for(tmp_path))

    assert "| a\\|b |" in card


def test_markdown_card_caps_a_long_file_inventory(tmp_path):
    for index in range(55):
        (tmp_path / f"data{index:02d}.csv").write_text("a\n1\n", encoding="utf-8")

    card = render_markdown_report(report_for(tmp_path))

    assert "5 further files are not listed." in card


def test_markdown_card_caps_wide_tables(tmp_path):
    columns = ",".join(f"column{index}" for index in range(30))
    (tmp_path / "wide.csv").write_text(f"{columns}\n" + ",".join("1" for _ in range(30)) + "\n")

    card = render_markdown_report(report_for(tmp_path))

    assert "5 further columns are not listed." in card


def test_markdown_card_uses_the_requested_title(tmp_path):
    (tmp_path / "data.csv").write_text("a\n1\n", encoding="utf-8")

    card = render_markdown_report(report_for(tmp_path), title="Mouse imaging study")

    assert card.startswith("# Mouse imaging study\n")


def test_markdown_card_reports_singular_counts_in_prose(tmp_path):
    (tmp_path / "record.jsonl").write_text('{"a": 1, "b": 2}\n', encoding="utf-8")

    card = render_markdown_report(report_for(tmp_path))

    assert "1 record, 2 fields." in card
