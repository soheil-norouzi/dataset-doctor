import json

from typer.testing import CliRunner

from dataset_doctor.cli import app

runner = CliRunner()


def test_version_command_reports_the_package_version():
    result = runner.invoke(app, ["version"])

    assert result.exit_code == 0
    assert "Dataset Doctor v" in result.stdout


def test_help_lists_every_command():
    result = runner.invoke(app, ["--help"])

    assert result.exit_code == 0
    assert "analyze" in result.stdout
    assert "document" in result.stdout
    assert "version" in result.stdout


def test_analyze_reports_the_dataset_and_every_file(sample_dataset):
    result = runner.invoke(app, ["analyze", str(sample_dataset)])

    assert result.exit_code == 0
    assert "Dataset Doctor" in result.stdout
    assert "data.csv (CSV)" in result.stdout
    assert "Columns" in result.stdout
    assert "Quality status" in result.stdout
    assert "Important findings" in result.stdout


def test_analyze_missing_path_exits_with_an_error(sample_dataset):
    result = runner.invoke(app, ["analyze", str(sample_dataset / "nope")])

    assert result.exit_code == 1
    assert "dataset path does not exist" in result.stdout


def test_analyze_can_print_json(sample_dataset):
    result = runner.invoke(app, ["analyze", str(sample_dataset), "--format", "json"])

    assert result.exit_code == 0

    document = json.loads(result.stdout)
    assert document["dataset"]["files"] == 5
    assert document["quality"]["highest_severity"] == "critical"
    assert document["quality"]["counts"]["critical"] == 1


def test_analyze_can_write_json_to_a_file(sample_dataset, tmp_path):
    report = tmp_path / "report.json"

    result = runner.invoke(
        app,
        ["analyze", str(sample_dataset), "--format", "json", "--output", str(report)],
    )

    assert result.exit_code == 0
    assert "Report written to" in result.stdout

    document = json.loads(report.read_text(encoding="utf-8"))
    assert document["dataset"]["path"] == str(sample_dataset)


def test_analyze_can_write_a_pdf_report(sample_dataset, tmp_path):
    report = tmp_path / "report.pdf"

    result = runner.invoke(
        app,
        ["analyze", str(sample_dataset), "--format", "pdf", "--output", str(report)],
    )

    assert result.exit_code == 0
    assert "Report written to" in result.stdout

    pdf = report.read_bytes()
    assert pdf.startswith(b"%PDF-1.4")
    assert pdf.rstrip().endswith(b"%%EOF")


def test_analyze_pdf_requires_an_output_file(sample_dataset):
    result = runner.invoke(app, ["analyze", str(sample_dataset), "--format", "pdf"])

    assert result.exit_code == 1
    assert "--output" in result.stdout


def test_analyze_rejects_an_unknown_format(sample_dataset):
    result = runner.invoke(app, ["analyze", str(sample_dataset), "--format", "xml"])

    assert result.exit_code != 0


def test_fail_on_critical_exits_non_zero(sample_dataset):
    result = runner.invoke(app, ["analyze", str(sample_dataset), "--fail-on", "critical"])

    assert result.exit_code == 1


def test_fail_on_defaults_to_never_failing(sample_dataset):
    """A dataset with findings still exits 0 unless the user asks for a gate."""
    result = runner.invoke(app, ["analyze", str(sample_dataset)])

    assert result.exit_code == 0


def test_fail_on_ignores_findings_below_the_threshold(tmp_path):
    """Info findings (missing documentation) must not fail a critical gate."""
    dataset = tmp_path / "documented"
    dataset.mkdir()
    (dataset / "data.csv").write_text("a,b\n1,2\n2,3\n", encoding="utf-8")
    (dataset / "README.md").write_text("documented", encoding="utf-8")
    (dataset / "metadata.json").write_text('{"name": "tiny"}', encoding="utf-8")
    (dataset / "LICENSE").write_text("MIT", encoding="utf-8")

    result = runner.invoke(app, ["analyze", str(dataset), "--fail-on", "warning"])

    assert result.exit_code == 0
    assert "0 critical / 0 warning" in result.stdout


def test_fail_on_rejects_an_unknown_severity(sample_dataset):
    result = runner.invoke(app, ["analyze", str(sample_dataset), "--fail-on", "nope"])

    assert result.exit_code != 0


def test_analyze_marks_sampled_counts(tmp_path):
    rows = "\n".join(str(index) for index in range(50))
    (tmp_path / "long.csv").write_text(f"value\n{rows}\n", encoding="utf-8")

    result = runner.invoke(app, ["analyze", str(tmp_path), "--sample-size", "5"])

    assert result.exit_code == 0
    assert "sampled" in result.stdout


def test_analyze_can_exclude_files(sample_dataset):
    result = runner.invoke(
        app,
        ["analyze", str(sample_dataset), "--exclude", "*.txt", "--format", "json"],
    )

    assert result.exit_code == 0

    dataset = json.loads(result.stdout)["dataset"]
    assert dataset["files"] == 4
    assert dataset["excluded"] == 1
    assert dataset["files_on_disk"] == 5
    assert dataset["exclude_patterns"] == ["*.txt"]
    assert dataset["unmatched_patterns"] == []
    assert dataset["excluded_examples"][0]["pattern"] == "*.txt"


def test_exclude_can_be_repeated(sample_dataset):
    result = runner.invoke(
        app,
        ["analyze", str(sample_dataset), "-x", "*.txt", "-x", "*.png", "--format", "json"],
    )

    assert result.exit_code == 0

    dataset = json.loads(result.stdout)["dataset"]
    assert dataset["files"] == 2
    assert dataset["excluded"] == 3
    assert dataset["exclude_patterns"] == ["*.txt", "*.png"]


def test_exclude_is_reported_in_the_console(sample_dataset):
    """An exclusion the reader cannot see would silently narrow the report."""
    result = runner.invoke(app, ["analyze", str(sample_dataset), "-x", "*.txt"])

    assert result.exit_code == 0
    assert "Excluded" in result.stdout
    assert "excluded by --exclude: *.txt" in result.stdout


def test_excluding_every_file_still_produces_a_report(tmp_path):
    (tmp_path / "a.csv").write_text("x\n1\n", encoding="utf-8")
    (tmp_path / "b.csv").write_text("x\n1\n", encoding="utf-8")

    result = runner.invoke(app, ["analyze", str(tmp_path), "-x", "*"])

    assert result.exit_code == 0
    assert "excluded by --exclude: *" in result.stdout
    assert "0 of 0 file(s)" in result.stdout


def test_exclusions_are_respected_by_the_fail_on_gate(sample_dataset):
    """Excluding known junk must be able to take a CI gate from red to green."""
    before = runner.invoke(app, ["analyze", str(sample_dataset), "--fail-on", "critical"])
    after = runner.invoke(
        app,
        ["analyze", str(sample_dataset), "-x", "broken.png", "--fail-on", "critical"],
    )

    assert before.exit_code == 1
    assert after.exit_code == 0


def write_thresholds(tmp_path, text):
    path = tmp_path / "thresholds.toml"
    path.write_text(text, encoding="utf-8")
    return path


def test_config_overrides_which_findings_are_reported(tmp_path):
    dataset = tmp_path / "data"
    dataset.mkdir()
    # Column "a" is 33% empty: a warning under the default 10% threshold.
    (dataset / "data.csv").write_text("a,b\n1,2\n,2\n1,2\n", encoding="utf-8")
    config = write_thresholds(tmp_path, "[thresholds]\nmissing_pct_warning = 40\n")

    default_run = runner.invoke(app, ["analyze", str(dataset), "--format", "json"])
    configured_run = runner.invoke(
        app, ["analyze", str(dataset), "--config", str(config), "--format", "json"]
    )

    default_counts = json.loads(default_run.stdout)["quality"]["counts"]
    configured_counts = json.loads(configured_run.stdout)["quality"]["counts"]
    assert default_counts["warning"] == 1
    assert configured_counts["warning"] == 0


def test_config_is_recorded_in_the_report(tmp_path, sample_dataset):
    config = write_thresholds(tmp_path, "[thresholds]\nmax_named_files = 1\n")

    result = runner.invoke(
        app, ["analyze", str(sample_dataset), "--config", str(config), "--format", "json"]
    )

    thresholds = json.loads(result.stdout)["thresholds"]
    assert thresholds["source"] == str(config)
    assert thresholds["values"]["max_named_files"] == 1
    # Values that were not overridden are still recorded, so the report stands alone.
    assert thresholds["values"]["missing_pct_warning"] == 10.0


def test_console_says_which_thresholds_produced_the_report(sample_dataset, tmp_path):
    config = write_thresholds(tmp_path, "[thresholds]\nmissing_pct_warning = 40\n")

    default_run = runner.invoke(app, ["analyze", str(sample_dataset)])
    configured_run = runner.invoke(app, ["analyze", str(sample_dataset), "-c", str(config)])

    assert "thresholds: defaults" in default_run.stdout
    # The line is wrapped at the terminal width, so assert on the file name;
    # test_reports.py checks the full provenance line at a fixed width.
    assert "thresholds: " in configured_run.stdout
    assert config.name in configured_run.stdout


def test_an_unknown_threshold_key_is_a_clear_error(tmp_path, sample_dataset):
    config = write_thresholds(tmp_path, "[thresholds]\nmissing_warning = 5\n")

    result = runner.invoke(app, ["analyze", str(sample_dataset), "--config", str(config)])

    assert result.exit_code == 1
    assert "unknown threshold" in result.stdout
    assert "missing_pct_warning" in result.stdout


def test_a_missing_config_file_is_a_clear_error(tmp_path, sample_dataset):
    result = runner.invoke(
        app, ["analyze", str(sample_dataset), "--config", str(tmp_path / "absent.toml")]
    )

    assert result.exit_code == 1
    assert "could not read" in result.stdout


def test_profile_changes_the_thresholds_used_for_findings(tmp_path):
    dataset = tmp_path / "table"
    dataset.mkdir()
    # 4 of 10 values in column b are empty: 40% missing. That is a warning
    # under the defaults (50% critical) but critical under the tabular preset.
    rows = ["a,b"] + [f"{index}," if index <= 4 else f"{index},x" for index in range(1, 11)]
    (dataset / "data.csv").write_text("\n".join(rows) + "\n", encoding="utf-8")

    default_run = runner.invoke(app, ["analyze", str(dataset), "--format", "json"])
    profile_run = runner.invoke(
        app, ["analyze", str(dataset), "--profile", "tabular", "--format", "json"]
    )

    def column_severity(result):
        findings = json.loads(result.stdout)["quality"]["findings"]
        (finding,) = [
            item
            for item in findings
            if item["check"] == "missing_values" and item["evidence"].get("name") == "b"
        ]
        return finding["severity"]

    assert default_run.exit_code == 0
    assert profile_run.exit_code == 0
    assert column_severity(default_run) == "warning"
    assert column_severity(profile_run) == "critical"


def test_profile_is_recorded_in_json_and_the_console(sample_dataset):
    result = runner.invoke(
        app, ["analyze", str(sample_dataset), "--profile", "vision", "--format", "json"]
    )

    assert result.exit_code == 0
    thresholds = json.loads(result.stdout)["thresholds"]
    assert thresholds["profile"] == "vision"
    assert thresholds["source"] is None
    assert thresholds["values"]["min_image_pixels"] == 32
    assert thresholds["values"]["image_dominant_share"] == 0.95

    console = runner.invoke(app, ["analyze", str(sample_dataset), "--profile", "vision"])
    assert console.exit_code == 0
    assert "thresholds: profile vision" in console.stdout


def test_config_overrides_profile_and_keeps_its_other_values(tmp_path, sample_dataset):
    config = write_thresholds(tmp_path, "[thresholds]\nmax_named_files = 1\n")

    result = runner.invoke(
        app,
        [
            "analyze",
            str(sample_dataset),
            "--profile",
            "vision",
            "--config",
            str(config),
            "--format",
            "json",
        ],
    )

    assert result.exit_code == 0
    thresholds = json.loads(result.stdout)["thresholds"]
    assert thresholds["profile"] == "vision"
    assert thresholds["source"] == str(config)
    assert thresholds["values"]["max_named_files"] == 1
    assert thresholds["values"]["min_image_pixels"] == 32


def test_an_unknown_profile_is_a_clear_error_before_scanning(tmp_path):
    result = runner.invoke(
        app,
        ["analyze", str(tmp_path / "missing"), "--profile", "neuro"],
    )

    assert result.exit_code == 1
    assert "unknown profile 'neuro'" in result.stdout
    assert "neuroscience" in result.stdout
    assert "does not exist" not in result.stdout


def test_document_uses_the_profile_and_config_precedence(tmp_path):
    dataset = labeled_dataset(tmp_path, ["control"] * 9 + ["disease"])
    config = write_thresholds(tmp_path, "[thresholds]\nmax_named_files = 1\n")

    result = runner.invoke(
        app,
        [
            "document",
            str(dataset),
            "--profile",
            "tabular",
            "--config",
            str(config),
        ],
    )

    assert result.exit_code == 0
    assert "- **Quality profile:** `tabular`." in result.stdout
    assert (
        f"- **Quality thresholds:** `{config}` on top of the `tabular` profile "
        "(recorded below)." in result.stdout
    )
    assert "| missing_pct_warning | 5.0 |" in result.stdout
    assert "| max_named_files | 1 |" in result.stdout


def test_document_rejects_an_unknown_profile(sample_dataset):
    result = runner.invoke(app, ["document", str(sample_dataset), "--profile", "bogus"])

    assert result.exit_code == 1
    assert "unknown profile" in result.stdout


def labeled_dataset(tmp_path, rows):
    """A tiny dataset whose label column has the distribution the test needs."""
    dataset = tmp_path / "labeled"
    dataset.mkdir()
    body = "\n".join(f"subject{index},{label}" for index, label in enumerate(rows))
    (dataset / "labels.csv").write_text(f"subject,label\n{body}\n", encoding="utf-8")
    return dataset


def test_label_column_reports_the_class_distribution(tmp_path):
    dataset = labeled_dataset(tmp_path, ["control"] * 9 + ["disease"])

    result = runner.invoke(
        app, ["analyze", str(dataset), "--label-column", "label", "--format", "json"]
    )

    assert result.exit_code == 0
    findings = [
        finding
        for finding in json.loads(result.stdout)["quality"]["findings"]
        if finding["check"] == "class_balance"
    ]
    (finding,) = findings
    assert finding["severity"] == "warning"
    assert finding["evidence"]["label_column"] == "label"
    assert finding["evidence"]["majority"] == {"value": "control", "count": 9, "pct": 90.0}


def test_without_label_column_no_balance_finding_is_produced(tmp_path):
    dataset = labeled_dataset(tmp_path, ["control"] * 9 + ["disease"])

    result = runner.invoke(app, ["analyze", str(dataset), "--format", "json"])

    findings = json.loads(result.stdout)["quality"]["findings"]
    assert not [finding for finding in findings if finding["check"] == "class_balance"]


def test_a_misspelled_label_column_is_reported_not_ignored(tmp_path):
    dataset = labeled_dataset(tmp_path, ["control", "disease"])

    result = runner.invoke(
        app, ["analyze", str(dataset), "--label-column", "diagnosis", "--format", "json"]
    )

    assert result.exit_code == 0
    findings = [
        finding
        for finding in json.loads(result.stdout)["quality"]["findings"]
        if finding["check"] == "class_balance"
    ]
    (finding,) = findings
    assert finding["severity"] == "warning"
    assert "was not found in any analyzed tabular file" in finding["message"]


def test_label_balance_thresholds_come_from_the_config_file(tmp_path):
    dataset = labeled_dataset(tmp_path, ["control"] * 9 + ["disease"])
    config = write_thresholds(tmp_path, "[thresholds]\nclass_balance_pct_warning = 95\n")

    result = runner.invoke(
        app,
        [
            "analyze",
            str(dataset),
            "--label-column",
            "label",
            "--config",
            str(config),
            "--format",
            "json",
        ],
    )

    findings = [
        finding
        for finding in json.loads(result.stdout)["quality"]["findings"]
        if finding["check"] == "class_balance"
    ]
    (finding,) = findings
    assert finding["severity"] == "info"
    assert finding["evidence"]["threshold_pct"] == 95.0


def test_document_prints_a_dataset_card(sample_dataset):
    result = runner.invoke(app, ["document", str(sample_dataset)])

    assert result.exit_code == 0
    assert result.stdout.startswith("# dataset")
    assert "## Overview" in result.stdout
    assert "## Data quality" in result.stdout
    assert "## Scope and provenance" in result.stdout


def test_document_writes_a_markdown_file(sample_dataset, tmp_path):
    card = tmp_path / "DATASET_CARD.md"

    result = runner.invoke(app, ["document", str(sample_dataset), "--output", str(card)])

    assert result.exit_code == 0
    assert "Dataset card written to" in result.stdout
    assert str(card) in result.stdout
    content = card.read_text(encoding="utf-8")
    assert content.startswith("# dataset")
    assert content.endswith("\n")
    assert not content.endswith("\n\n")


def test_document_refuses_to_overwrite_a_hand_written_file(sample_dataset, tmp_path):
    card = tmp_path / "README.md"
    card.write_text("hand written\n", encoding="utf-8")

    refused = runner.invoke(app, ["document", str(sample_dataset), "--output", str(card)])

    assert refused.exit_code == 1
    assert "already exists" in refused.stdout
    assert card.read_text(encoding="utf-8") == "hand written\n"

    forced = runner.invoke(app, ["document", str(sample_dataset), "--output", str(card), "--force"])

    assert forced.exit_code == 0
    assert card.read_text(encoding="utf-8").startswith("# dataset")


def test_document_uses_the_label_column_and_config(tmp_path):
    dataset = labeled_dataset(tmp_path, ["control"] * 9 + ["disease"])
    config = write_thresholds(tmp_path, "[thresholds]\nclass_balance_pct_warning = 85\n")

    result = runner.invoke(
        app,
        [
            "document",
            str(dataset),
            "--label-column",
            "label",
            "--config",
            str(config),
        ],
    )

    assert result.exit_code == 0
    assert "label column 'label' holds 2 classes" in result.stdout
    assert "| class_balance_pct_warning | 85.0 |" in result.stdout


def test_document_missing_path_exits_with_an_error(sample_dataset):
    result = runner.invoke(app, ["document", str(sample_dataset / "nope")])

    assert result.exit_code == 1
    assert "dataset path does not exist" in result.stdout
