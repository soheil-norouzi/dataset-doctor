from dataset_doctor.models.quality import Category, Severity
from dataset_doctor.quality.checks.metadata import MetadataCheck
from dataset_doctor.quality.config import QualityThresholds


def check(thresholds=None):
    return MetadataCheck(thresholds or QualityThresholds())


def skipped_files(analysis, count, extension="txt"):
    """Files the analyzers left alone, which is all the metadata check needs."""
    return [analysis.unsupported(f"file{index}.{extension}") for index in range(count)]


def test_an_empty_dataset_is_left_to_the_coverage_check(analysis):
    assert check().run(analysis.dataset(), []) == []


def test_a_small_undocumented_dataset_is_only_informed(analysis):
    pairs = skipped_files(analysis, 3)

    findings = check().run(analysis.dataset(*pairs), pairs)

    assert [finding.severity for finding in findings] == [Severity.INFO] * 3
    assert all(finding.path is None for finding in findings)
    assert all(finding.category is Category.METADATA for finding in findings)


def test_a_larger_undocumented_dataset_is_warned_about(analysis):
    pairs = skipped_files(analysis, 10)

    findings = check().run(analysis.dataset(*pairs), pairs)

    # Missing documentation warns, a missing licence stays informational.
    assert [finding.severity for finding in findings] == [
        Severity.WARNING,
        Severity.WARNING,
        Severity.INFO,
    ]


def test_the_size_threshold_is_configurable(analysis):
    pairs = skipped_files(analysis, 3)

    findings = check(QualityThresholds(documentation_min_files=1)).run(
        analysis.dataset(*pairs), pairs
    )

    assert findings[0].severity is Severity.WARNING


def test_present_documentation_removes_the_findings(analysis):
    pairs = [
        analysis.unsupported("README.md"),
        analysis.unsupported("metadata.json"),
        analysis.unsupported("LICENSE"),
    ]

    assert check().run(analysis.dataset(*pairs), pairs) == []


def test_the_readme_finding_states_what_was_looked_for(analysis):
    pairs = skipped_files(analysis, 1)

    findings = check().run(analysis.dataset(*pairs), pairs)
    readme = next(finding for finding in findings if "README" in finding.message)

    assert readme.message == ("no README file found, so the dataset carries no written description")
    assert readme.evidence == {
        "files": 1,
        "checked_names": ["README.md", "README.rst"],
        "warning_from_files": 10,
    }


def test_a_metadata_file_that_declares_nothing_is_reported(analysis):
    pairs = [
        analysis.pair("metadata.json", file_type="JSON", details={"records": 1, "field_count": 0})
    ]

    findings = [
        finding
        for finding in check().run(analysis.dataset(*pairs), pairs)
        if finding.path is not None
    ]

    (finding,) = findings
    assert finding.message == "metadata file is empty (it declares no fields)"
    assert finding.severity is Severity.WARNING
    assert finding.evidence == {"records": 1, "fields": 0}


def test_a_metadata_file_with_content_is_accepted(analysis):
    pairs = [
        analysis.pair("metadata.json", file_type="JSON", details={"records": 1, "field_count": 3}),
        analysis.unsupported("README.md"),
        analysis.unsupported("LICENSE"),
    ]

    assert check().run(analysis.dataset(*pairs), pairs) == []


def test_a_file_that_is_not_named_metadata_is_not_checked(analysis):
    pairs = [
        analysis.pair("data.json", file_type="JSON", details={"records": 0, "field_count": 0}),
        analysis.unsupported("README.md"),
        analysis.unsupported("metadata.json"),
        analysis.unsupported("LICENSE"),
    ]

    assert check().run(analysis.dataset(*pairs), pairs) == []
