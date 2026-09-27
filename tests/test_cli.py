import json

from typer.testing import CliRunner

from dataset_doctor.cli import app

runner = CliRunner()


def test_version_command_reports_the_package_version():
    result = runner.invoke(app, ["version"])

    assert result.exit_code == 0
    assert "Dataset Doctor v" in result.stdout


def test_help_lists_both_commands():
    result = runner.invoke(app, ["--help"])

    assert result.exit_code == 0
    assert "analyze" in result.stdout
    assert "version" in result.stdout


def test_analyze_reports_the_dataset_and_every_file(sample_dataset):
    result = runner.invoke(app, ["analyze", str(sample_dataset)])

    assert result.exit_code == 0
    assert "Dataset Doctor" in result.stdout
    assert "data.csv (CSV)" in result.stdout
    assert "Columns" in result.stdout
    assert "Observations" in result.stdout


def test_analyze_missing_path_exits_with_an_error(sample_dataset):
    result = runner.invoke(app, ["analyze", str(sample_dataset / "nope")])

    assert result.exit_code == 1
    assert "dataset path does not exist" in result.stdout


def test_analyze_can_print_json(sample_dataset):
    result = runner.invoke(app, ["analyze", str(sample_dataset), "--format", "json"])

    assert result.exit_code == 0

    document = json.loads(result.stdout)
    assert document["dataset"]["files"] == 5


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


def test_analyze_rejects_an_unknown_format(sample_dataset):
    result = runner.invoke(app, ["analyze", str(sample_dataset), "--format", "xml"])

    assert result.exit_code != 0


def test_analyze_marks_sampled_counts(tmp_path):
    rows = "\n".join(str(index) for index in range(50))
    (tmp_path / "long.csv").write_text(f"value\n{rows}\n", encoding="utf-8")

    result = runner.invoke(app, ["analyze", str(tmp_path), "--sample-size", "5"])

    assert result.exit_code == 0
    assert "sampled" in result.stdout
