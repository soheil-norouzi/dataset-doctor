from dataset_doctor.models.quality import Category, Severity
from dataset_doctor.quality.checks.files import FileIntegrityCheck
from dataset_doctor.quality.config import QualityThresholds


def check(thresholds=None):
    return FileIntegrityCheck(thresholds or QualityThresholds())


def messages(findings):
    return [finding.message for finding in findings]


def test_a_healthy_dataset_produces_nothing(analysis):
    pairs = [analysis.pair("data.csv", details={"rows": 2})]

    assert check().run(analysis.dataset(*pairs), pairs) == []


def test_an_empty_file_is_critical(analysis):
    pairs = [analysis.pair("data.csv", size=0, details={"rows": 0})]

    (finding,) = check().run(analysis.dataset(*pairs), pairs)

    assert finding.severity is Severity.CRITICAL
    assert finding.category is Category.INTEGRITY
    assert finding.check == "file_integrity"
    assert finding.message == "file is empty (0 bytes)"
    assert finding.path == pairs[0][0].path
    assert finding.evidence == {"size_bytes": 0}


def test_empty_files_are_capped_and_summarised(analysis):
    pairs = [analysis.pair(f"empty{index}.csv", size=0) for index in range(5)]

    findings = check(QualityThresholds(max_named_files=3)).run(analysis.dataset(*pairs), pairs)

    assert len(findings) == 4
    assert messages(findings)[-1] == "2 further empty file(s) are not listed individually"
    assert findings[-1].evidence == {"empty_files": 5, "listed": 3}
    assert findings[-1].path is None


def test_a_failed_analysis_is_critical_and_repeats_the_reason(analysis):
    pairs = [analysis.failed("broken.png", error="UnidentifiedImageError: nope")]

    (finding,) = check().run(analysis.dataset(*pairs), pairs)

    assert finding.severity is Severity.CRITICAL
    assert finding.message == "could not be analyzed: UnidentifiedImageError: nope"
    assert finding.evidence["error"] == "UnidentifiedImageError: nope"
    assert finding.evidence["file_type"] == "Image"


def test_failed_analyses_are_capped(analysis):
    pairs = [analysis.failed(f"broken{index}.png") for index in range(4)]

    findings = check(QualityThresholds(max_named_files=2)).run(analysis.dataset(*pairs), pairs)

    assert messages(findings) == [
        "could not be analyzed: boom",
        "could not be analyzed: boom",
        "2 further file(s) could not be analyzed",
    ]


def test_an_empty_file_is_reported_as_empty_and_not_twice(analysis):
    """A 0-byte file also fails to parse; the report says so once."""
    pairs = [analysis.failed("empty.csv", file_type="CSV", error="file is empty", size=0)]

    findings = check().run(analysis.dataset(*pairs), pairs)

    assert messages(findings) == ["file is empty (0 bytes)"]


def test_unsupported_files_are_grouped_by_extension(analysis):
    pairs = [
        analysis.unsupported("notes.txt", size=5),
        analysis.unsupported("a.zip", size=100),
        analysis.unsupported("b.zip", size=200),
        analysis.pair("data.csv", details={"rows": 1}),
    ]

    findings = check().run(analysis.dataset(*pairs), pairs)

    assert len(findings) == 2
    zipped = next(finding for finding in findings if ".zip" in finding.message)
    assert zipped.severity is Severity.INFO
    assert zipped.path is None
    assert zipped.message == (
        "2 file(s) with extension .zip are not supported yet and were skipped"
    )
    assert zipped.evidence == {
        "extension": ".zip",
        "files": 2,
        "size_bytes": 300,
        "examples": ["a.zip", "b.zip"],
    }


def test_a_file_without_an_extension_is_labelled(analysis):
    pairs = [analysis.unsupported("raw")]

    (finding,) = check().run(analysis.dataset(*pairs), pairs)

    assert finding.evidence["extension"] == ""
    assert finding.message.startswith("1 file(s) with extension (none)")


def test_documentation_files_are_not_reported_as_skipped_data(analysis):
    """Skipping a README is expected; announcing it would be noise."""
    pairs = [
        analysis.unsupported("README.md"),
        analysis.unsupported("LICENSE", size=1),
        analysis.unsupported("metadata.json"),
        analysis.unsupported("dataset_card.md"),
    ]

    assert check().run(analysis.dataset(*pairs), pairs) == []
