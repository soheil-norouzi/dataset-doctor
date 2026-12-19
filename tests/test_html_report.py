"""
The HTML report: one self-contained file a person can read, share and archive.

These tests check the promises the format makes - it stands alone, it escapes
what came from the dataset, it shows every finding with its evidence, and it
says the same things the JSON document says. They deliberately do not test CSS.
"""

from html import escape

from dataset_doctor.analyzers import analyze_file
from dataset_doctor.quality import QualityThresholds, evaluate
from dataset_doctor.reports.builder import build_report
from dataset_doctor.reports.html import render_html_report
from dataset_doctor.reports.json import build_document
from dataset_doctor.scanner.filesystem import scan_dataset


def report_for(path):
    """A report built the way the command layer builds one."""
    dataset = scan_dataset(path)
    results = [(file, analyze_file(file.path)) for file in dataset.files]
    return build_report(dataset, results, evaluate(dataset, results))


def report_for_excluded(path, patterns):
    """A report for a directory scanned with ``--exclude`` patterns."""
    dataset = scan_dataset(path, exclude=patterns)
    results = [(file, analyze_file(file.path)) for file in dataset.files]
    return build_report(dataset, results, evaluate(dataset, results))


def test_html_report_states_the_exclusion(tmp_path):
    """The page must not describe 5 of 86 files as if it were the whole folder."""
    (tmp_path / "keep.csv").write_text("a\n1\n", encoding="utf-8")
    (tmp_path / "junk.tmp").write_text("x", encoding="utf-8")

    page = render_html_report(report_for_excluded(tmp_path, ["*.tmp"]))

    assert "Excluded by pattern" in page
    assert "Files on disk" in page
    assert "*.tmp" in page
    assert "junk.tmp" in page


def test_html_report_calls_out_a_pattern_that_matched_nothing(tmp_path):
    (tmp_path / "keep.csv").write_text("a\n1\n", encoding="utf-8")

    page = render_html_report(report_for_excluded(tmp_path, ["raw/*"]))

    assert "Pattern(s) matching no files" in page
    assert "raw/*" in page
    assert "Excluded by pattern" not in page


def test_html_report_is_a_complete_document(sample_dataset):
    page = render_html_report(report_for(sample_dataset))

    assert page.startswith("<!doctype html>")
    assert page.rstrip().endswith("</html>")
    assert '<meta charset="utf-8">' in page
    assert "<title>" in page


def test_html_report_is_self_contained(sample_dataset):
    """No stylesheet, no script, no network: the file has to stand on its own."""
    page = render_html_report(report_for(sample_dataset))

    assert "<style>" in page
    assert "<script" not in page
    assert "http://" not in page
    assert "https://" not in page
    assert "src=" not in page


def test_html_report_names_the_dataset_and_the_run(sample_dataset):
    dataset = scan_dataset(sample_dataset)
    page = render_html_report(report_for(sample_dataset))

    assert "Dataset Doctor audit report" in page
    assert dataset.path.name in page
    assert str(dataset.path) in page
    assert "Report version" in page


def test_html_report_has_the_five_sections(sample_dataset):
    page = render_html_report(report_for(sample_dataset))

    for heading in (
        "1. Executive summary",
        "2. Dataset composition",
        "3. Quality findings",
        "4. File details",
        "5. Recommendations",
    ):
        assert heading in page


def test_html_report_escapes_dangerous_dataset_content(tmp_path):
    """File names and findings come from data, so they must never become markup."""
    hostile = tmp_path / "hostile"
    hostile.mkdir()
    # No "/" in the name: that would create a directory rather than a file.
    (hostile / "<script>alert(1)<>.csv").write_text("a,b\n1,2\n", encoding="utf-8")

    page = render_html_report(report_for(hostile))

    assert "<script>alert(1)<>" not in page
    assert escape("<script>alert(1)<>.csv") in page


def test_html_report_lists_every_finding_with_its_evidence(sample_dataset):
    report = report_for(sample_dataset)

    page = render_html_report(report_for(sample_dataset))

    for finding in report.findings:
        # Escaped, not verbatim: the page shows the text, escaped for HTML.
        assert escape(finding.message) in page
        # Evidence is shown next to the claim, so a reader never has to trust it.
        assert str(list(finding.evidence)[0]) in page


def test_html_report_shows_the_same_findings_as_the_json_document(sample_dataset):
    """The parity rule, again - now between HTML and JSON."""
    report = report_for(sample_dataset)

    page = render_html_report(report_for(sample_dataset))

    for finding in build_document(report)["quality"]["findings"]:
        assert escape(finding["message"]) in page


def test_html_report_makes_each_file_collapsible_without_javascript(sample_dataset):
    report = report_for(sample_dataset)

    page = render_html_report(report)

    assert page.count("<details") == len(report.files)
    assert page.count("<details") == page.count("</details>")
    for entry in report.files:
        assert entry.name in page


def test_html_report_explains_files_it_could_not_read(sample_dataset):
    report = report_for(sample_dataset)

    page = render_html_report(report)

    assert "No analyzer supports this file type" in page
    assert "UnidentifiedImageError" in page


def test_html_report_shows_measurements_as_tables(mouse_csv):
    page = render_html_report(report_for(mouse_csv.parent))

    assert "<table>" in page
    assert "rows" in page
    assert "column_stats" in page


def test_html_report_renders_class_distributions_readably(tmp_path):
    """Evidence is for a reader: a distribution must not print as a dict repr."""
    (tmp_path / "labels.csv").write_text(
        "subject,label\ns1,control\ns2,control\ns3,disease\n", encoding="utf-8"
    )
    dataset = scan_dataset(tmp_path)
    results = [(file, analyze_file(file.path)) for file in dataset.files]
    quality = evaluate(dataset, results, label_column="label")

    page = render_html_report(build_report(dataset, results, quality))

    assert "majority=control (2, 66.67%)" in page
    assert "distribution=control (2), disease (1)" in page
    assert "{&#x27;value&#x27;" not in page


def test_html_report_caps_long_lists_and_says_how_many_were_omitted(tmp_path):
    rows = "\n".join(f"s{index},value{index}" for index in range(1, 11))
    (tmp_path / "wide.csv").write_text(f"subject,value\n{rows}\n", encoding="utf-8")

    page = render_html_report(report_for(tmp_path))

    assert "... (+2 more)" in page


def test_html_report_states_the_rule_based_recommendations(sample_dataset):
    report = report_for(sample_dataset)

    page = render_html_report(report)

    for recommendation in report.recommendations:
        assert recommendation.action in page
        assert recommendation.check in page
    assert "not by a model" in page


def test_html_report_stays_complete_for_an_empty_dataset(tmp_path):
    """No files is a finding, and it still produces a readable document."""
    empty = tmp_path / "empty"
    empty.mkdir()

    page = render_html_report(report_for(empty))

    assert "The dataset holds no files." in page
    assert "Check the dataset path and contents" in page
    assert page.rstrip().endswith("</html>")


def test_html_report_says_so_when_nothing_needs_action(documented_dataset):
    """A clean dataset says so in words, rather than leaving empty sections."""
    page = render_html_report(report_for(documented_dataset))

    assert "No findings" in page
    assert "No recommendations were derived" in page


def test_html_report_prints_a_printable_stylesheet(sample_dataset):
    page = render_html_report(report_for(sample_dataset))

    assert "@media print" in page
    assert "@page" not in page  # margins stay with the browser, not with us


def report_with_thresholds(path, thresholds, source, *, profile=None):
    """A report built with an explicit threshold set and provenance."""
    dataset = scan_dataset(path)
    results = [(file, analyze_file(file.path)) for file in dataset.files]
    return build_report(
        dataset,
        results,
        evaluate(dataset, results, thresholds),
        thresholds=thresholds,
        thresholds_source=source,
        profile=profile,
    )


def test_html_report_states_the_default_thresholds(sample_dataset):
    page = render_html_report(report_for(sample_dataset))

    assert "Thresholds" in page
    assert "defaults" in page


def test_html_report_states_the_config_file(sample_dataset):
    report = report_with_thresholds(
        sample_dataset, QualityThresholds(max_named_files=3), "configs/thresholds.toml"
    )

    page = render_html_report(report)

    assert "configs/thresholds.toml" in page


def test_html_report_states_a_profile_and_config_file(sample_dataset):
    report = report_with_thresholds(
        sample_dataset,
        QualityThresholds(min_image_pixels=32, max_named_files=3),
        "configs/thresholds.toml",
        profile="vision",
    )

    page = render_html_report(report)

    assert "profile vision + configs/thresholds.toml" in page
