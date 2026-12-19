"""
The builder: one run in, one report out.

Every aggregate in a report is decided here, so these tests cover the numbers
that four different renderers will all quote - how files are counted, how the
composition is ordered, which statistics appear, and that the same input always
produces the same report. A disagreement between two output formats always
starts as a disagreement between two aggregates.

The builder reads models only, so no test needs a file on disk.
"""

from dataclasses import fields
from datetime import datetime, timezone
from pathlib import Path

from dataset_doctor.models.analysis import AnalysisResult
from dataset_doctor.models.dataset import DatasetInfo, ExcludedFile
from dataset_doctor.models.file import FileInfo
from dataset_doctor.models.quality import Category, QualityFinding, QualityReport, Severity
from dataset_doctor.quality.config import DEFAULT_THRESHOLDS, QualityThresholds
from dataset_doctor.reports.builder import ReportBuilder, build_report
from dataset_doctor.reports.model import REPORT_VERSION, Recommendation

FIXED = datetime(2026, 9, 29, 12, 0, tzinfo=timezone.utc)


def make_file(name, size=10):
    path = Path(name)
    return FileInfo(path=path, extension=path.suffix.lower(), size=size)


def csv_analysis(**details):
    return AnalysisResult(file_type="CSV", details={"rows": 3, **details})


def broken_analysis(error="UnidentifiedImageError"):
    return AnalysisResult(file_type="Image", error=error)


def dataset_of(*files, path="dataset"):
    return DatasetInfo(path=Path(path), files=list(files))


def build(dataset, analyses, quality=None):
    """Build a report with a frozen clock and version, for reproducibility."""
    return ReportBuilder(generated_at=FIXED, tool_version="9.9.9").build(
        dataset, list(analyses), quality or QualityReport()
    )


def test_builder_names_the_dataset_after_its_folder():
    report = build(dataset_of(make_file("data.csv"), path="mouse_dataset"), [])

    assert report.name == "mouse_dataset"


def test_builder_names_a_path_that_has_no_folder_of_its_own():
    """``analyze .`` has no folder name to show, so it resolves the real one."""
    report = build(dataset_of(path="."), [])

    assert report.name == Path(".").resolve().name


def test_builder_counts_analyzed_failed_and_unsupported_files():
    good = make_file("data.csv")
    broken = make_file("broken.png")
    notes = make_file("notes.txt")

    report = build(
        dataset_of(good, broken, notes),
        [(good, csv_analysis()), (broken, broken_analysis()), (notes, None)],
    )

    assert report.summary.files == 3
    assert report.summary.analyzed == 1
    assert report.summary.failed == 1
    assert report.summary.unsupported == 1
    assert report.summary.usable == 1


def test_builder_sums_the_size_of_every_file():
    files = (make_file("a.csv", size=100), make_file("b.csv", size=250))

    report = build(dataset_of(*files), [])

    assert report.summary.size_bytes == 350


def test_builder_keeps_the_order_the_scan_found_the_files_in():
    """A reader comparing the report with a listing should meet the same order."""
    files = (make_file("z.csv"), make_file("a.csv"), make_file("m.csv"))

    report = build(dataset_of(*files), [])

    assert [entry.name for entry in report.files] == ["z.csv", "a.csv", "m.csv"]


def test_builder_joins_each_file_with_the_findings_about_it():
    target = make_file("data.csv")
    quality = QualityReport(
        (
            QualityFinding(
                message="no README file found",
                category=Category.METADATA,
                severity=Severity.INFO,
                check="metadata",
            ),
            QualityFinding(
                message="file is empty (0 bytes)",
                category=Category.INTEGRITY,
                severity=Severity.CRITICAL,
                check="file_integrity",
                path=target.path,
            ),
        )
    )

    report = build(dataset_of(target), [(target, csv_analysis())], quality)

    entry = report.file_for(target.path)
    assert entry is not None
    assert [item.message for item in entry.findings] == ["file is empty (0 bytes)"]


def test_builder_orders_the_composition_by_file_count():
    files = (
        make_file("one.png"),
        make_file("two.csv"),
        make_file("three.csv"),
        make_file("four.csv"),
    )

    report = build(dataset_of(*files), [])

    assert [row.extension for row in report.composition] == [".csv", ".png"]
    assert report.composition[0].files == 3


def test_builder_groups_files_without_an_extension_under_none():
    files = (make_file("LICENSE"), make_file("data.csv"))

    report = build(dataset_of(*files), [])

    assert {row.extension for row in report.composition} == {"(none)", ".csv"}
    assert next(row for row in report.composition if row.extension == "(none)").files == 1


def test_builder_reports_the_share_of_files_it_could_analyze():
    good = (make_file("a.csv"), make_file("b.csv"), make_file("c.csv"))
    notes = make_file("notes.txt")

    report = build(
        dataset_of(*good, notes),
        [(file, csv_analysis()) for file in good] + [(notes, None)],
    )

    assert report.statistics.analyzed_share_pct == 75.0


def test_builder_survives_an_empty_dataset():
    """No files means no division by zero, and an empty composition."""
    report = build(dataset_of(path="empty"), [])

    assert report.summary.files == 0
    assert report.summary.analyzed == 0
    assert report.composition == ()
    assert report.statistics.analyzed_share_pct == 0.0
    assert report.statistics.largest_files == ()


def test_builder_lists_the_largest_files_first_and_caps_the_list():
    files = tuple(make_file(f"file{index}.csv", size=index * 100) for index in range(1, 8))

    report = build(dataset_of(*files), [])

    largest = report.statistics.largest_files
    assert len(largest) == 5
    assert [size for _, size in largest] == [700, 600, 500, 400, 300]


def test_builder_counts_findings_per_category():
    quality = QualityReport(
        (
            QualityFinding(
                message="a",
                category=Category.METADATA,
                severity=Severity.INFO,
                check="metadata",
            ),
            QualityFinding(
                message="b",
                category=Category.METADATA,
                severity=Severity.WARNING,
                check="metadata",
            ),
            QualityFinding(
                message="c",
                category=Category.INTEGRITY,
                severity=Severity.CRITICAL,
                check="file_integrity",
            ),
        )
    )

    counts = build(dataset_of(), [], quality).statistics.category_counts

    assert counts["metadata"] == 2
    assert counts["integrity"] == 1
    # Every theme is present, so a consumer never has to test for missing keys.
    assert counts["duplicates"] == 0
    assert len(counts) == len(Category)


def test_builder_derives_recommendations_from_the_findings():
    quality = QualityReport(
        (
            QualityFinding(
                message="no README file found, so the dataset carries no written description",
                category=Category.METADATA,
                severity=Severity.INFO,
                check="metadata",
                evidence={"checked_names": ["README.md", "README.rst"]},
            ),
        )
    )

    report = build(dataset_of(), [], quality)

    assert [item.action for item in report.recommendations] == [
        "Add a README that describes the dataset"
    ]
    assert report.recommendations[0].check == "metadata"


def test_builder_recommends_a_look_at_an_imbalanced_label_column():
    quality = QualityReport(
        (
            QualityFinding(
                message="label column 'diagnosis' holds 2 classes among 10 labels",
                category=Category.CLASS_BALANCE,
                severity=Severity.WARNING,
                check="class_balance",
                evidence={"majority": {"value": "healthy", "count": 9, "pct": 90.0}},
            ),
        )
    )

    report = build(dataset_of(), [], quality)

    assert [item.action for item in report.recommendations] == [
        "Check whether the class split matches the intended prevalence"
    ]
    assert report.recommendations[0].check == "class_balance"


def test_builder_does_not_recommend_anything_for_a_balanced_label_column():
    """Context is not a call to action: an INFO distribution stays quiet."""
    quality = QualityReport(
        (
            QualityFinding(
                message="label column 'diagnosis' holds 2 classes among 10 labels",
                category=Category.CLASS_BALANCE,
                severity=Severity.INFO,
                check="class_balance",
                evidence={"majority": {"value": "healthy", "count": 5, "pct": 50.0}},
            ),
        )
    )

    report = build(dataset_of(), [], quality)

    assert report.recommendations == ()


def test_builder_accepts_injected_recommendations():
    """The rules are data, so a caller can replace them without touching the builder."""
    canned = (
        Recommendation(
            action="Do the thing",
            rationale="because the rule said so",
            severity=Severity.WARNING,
            check="custom",
        ),
    )
    dataset = dataset_of()

    report = ReportBuilder(
        generated_at=FIXED, tool_version="9.9.9", recommender=lambda quality: canned
    ).build(dataset, [], QualityReport())

    assert report.recommendations == canned


def test_builder_stamps_the_injected_time_and_version():
    report = build(dataset_of(), [])

    assert report.generated_at == FIXED
    assert report.tool_version == "9.9.9"
    assert report.report_version == REPORT_VERSION


def test_building_the_same_run_twice_produces_the_same_report():
    """A report that changed between two identical runs would be a bug."""
    files = (make_file("a.csv", size=10), make_file("b.csv", size=20))
    dataset = dataset_of(*files)
    analyses = [(files[0], csv_analysis()), (files[1], None)]
    quality = QualityReport(
        (
            QualityFinding(
                message="no LICENSE file found, so the terms for reusing this dataset are unclear",
                category=Category.METADATA,
                severity=Severity.INFO,
                check="metadata",
                evidence={"checked_names": ["LICENSE"]},
            ),
        )
    )

    first = build(dataset, analyses, quality)
    second = build(dataset, analyses, quality)

    assert first == second


def test_build_report_helper_matches_the_builder():
    files = (make_file("a.csv"),)

    helper = build_report(
        dataset_of(*files),
        [(files[0], csv_analysis())],
        QualityReport(),
        generated_at=FIXED,
        tool_version="9.9.9",
    )

    assert helper == build(dataset_of(*files), [(files[0], csv_analysis())])


def test_builder_reports_excluded_files_outside_the_dataset_count():
    """`files` describes the dataset; `files + excluded` describes the folder."""
    included = make_file("a.csv")
    dataset = DatasetInfo(
        path=Path("dataset"),
        files=[included],
        excluded=[
            ExcludedFile(Path("dataset/.DS_Store"), ".DS_Store"),
            ExcludedFile(Path("dataset/logs/run.txt"), "logs"),
        ],
        exclude_patterns=(".DS_Store", "logs"),
    )

    report = build(dataset, [(included, csv_analysis())])

    assert report.summary.files == 1
    assert report.summary.excluded == 2
    assert report.summary.files_on_disk == 3
    assert report.exclude_patterns == (".DS_Store", "logs")
    assert report.unmatched_patterns == ()


def test_builder_reports_patterns_that_removed_nothing():
    included = make_file("a.csv")
    dataset = DatasetInfo(
        path=Path("dataset"),
        files=[included],
        exclude_patterns=("raw/*",),
    )

    report = build(dataset, [(included, csv_analysis())])

    assert report.summary.excluded == 0
    assert report.unmatched_patterns == ("raw/*",)


def test_builder_caps_the_excluded_examples_but_not_the_count():
    included = make_file("a.csv")
    excluded = [ExcludedFile(Path(f"dataset/junk{index}.tmp"), "*.tmp") for index in range(7)]
    dataset = DatasetInfo(
        path=Path("dataset"),
        files=[included],
        excluded=excluded,
        exclude_patterns=("*.tmp",),
    )

    report = build(dataset, [(included, csv_analysis())])

    assert report.summary.excluded == 7
    assert len(report.excluded_examples) == 5
    assert [item.path.name for item in report.excluded_examples] == [
        "junk0.tmp",
        "junk1.tmp",
        "junk2.tmp",
        "junk3.tmp",
        "junk4.tmp",
    ]


def test_builder_records_the_default_thresholds():
    """A report must be interpretable without the config file it came from."""
    files = (make_file("a.csv"),)

    report = build(dataset_of(*files), [(files[0], csv_analysis())])

    assert report.thresholds_source is None
    assert report.profile is None
    assert report.thresholds_provenance == "defaults"
    assert dict(report.thresholds) == {
        field.name: getattr(DEFAULT_THRESHOLDS, field.name) for field in fields(QualityThresholds)
    }


def test_builder_records_the_profile_and_config_provenance():
    files = (make_file("a.csv"),)
    thresholds = QualityThresholds(min_image_pixels=32, max_named_files=3)

    report = ReportBuilder(
        generated_at=FIXED,
        tool_version="9.9.9",
        thresholds=thresholds,
        thresholds_source="configs/thresholds.toml",
        profile="vision",
    ).build(dataset_of(*files), [(files[0], csv_analysis())], QualityReport())

    assert report.profile == "vision"
    assert report.thresholds_provenance == "profile vision + configs/thresholds.toml"
    values = dict(report.thresholds)
    assert values["min_image_pixels"] == 32
    assert values["max_named_files"] == 3


def test_builder_keeps_thresholds_in_declaration_order():
    """Stable order makes two reports comparable line by line."""
    files = (make_file("a.csv"),)

    report = build(dataset_of(*files), [(files[0], csv_analysis())])

    assert [name for name, _ in report.thresholds] == [
        field.name for field in fields(QualityThresholds)
    ]


def test_builder_records_overridden_thresholds_and_their_source():
    files = (make_file("a.csv"),)
    thresholds = QualityThresholds(missing_pct_warning=2.5, max_named_files=3)

    report = ReportBuilder(
        generated_at=FIXED,
        tool_version="9.9.9",
        thresholds=thresholds,
        thresholds_source="configs/thresholds.toml",
    ).build(dataset_of(*files), [(files[0], csv_analysis())], QualityReport())

    values = dict(report.thresholds)
    assert report.thresholds_source == "configs/thresholds.toml"
    assert values["missing_pct_warning"] == 2.5
    assert values["max_named_files"] == 3
    # Keys the file did not mention still carry their effective default.
    assert values["duplicate_pct_warning"] == DEFAULT_THRESHOLDS.duplicate_pct_warning
