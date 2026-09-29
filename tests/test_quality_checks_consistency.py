from dataset_doctor.models.quality import Category, Severity
from dataset_doctor.quality.checks.consistency import ImageConsistencyCheck
from dataset_doctor.quality.config import QualityThresholds


def check(thresholds=None):
    return ImageConsistencyCheck(thresholds or QualityThresholds())


def image(analysis, name, width=32, height=32, mode="RGB"):
    return analysis.pair(
        name, file_type="Image", details={"width": width, "height": height, "mode": mode}
    )


def test_a_dataset_without_images_produces_nothing(analysis):
    pairs = [analysis.pair("data.csv", details={"rows": 1})]

    assert check().run(analysis.dataset(*pairs), pairs) == []


def test_a_single_small_image_is_reported(analysis):
    pairs = [image(analysis, "icon.png", width=8, height=8)]

    (finding,) = check().run(analysis.dataset(*pairs), pairs)

    assert finding.severity is Severity.WARNING
    assert finding.category is Category.CONSISTENCY
    assert finding.check == "image_consistency"
    assert finding.message == "image is smaller than 16px in one dimension (8x8 pixels)"
    assert finding.evidence == {"width": 8, "height": 8, "min_pixels": 16}


def test_a_single_normal_image_is_not_judged_for_consistency(analysis):
    """One image cannot disagree with anything, so nothing is reported."""
    pairs = [image(analysis, "only.png")]

    assert check().run(analysis.dataset(*pairs), pairs) == []


def test_uniform_dimensions_are_confirmed(analysis):
    pairs = [image(analysis, f"image{index}.png") for index in range(3)]

    (finding,) = check().run(analysis.dataset(*pairs), pairs)

    assert finding.severity is Severity.INFO
    assert finding.message == "all 3 images share the same dimensions (32x32)"
    assert finding.evidence == {"dimensions": "32x32", "images": 3}


def test_a_dominant_size_with_an_outlier_is_a_warning(analysis):
    pairs = [image(analysis, f"image{index}.png") for index in range(9)]
    pairs.append(image(analysis, "odd.png", width=500, height=500))

    (finding,) = check().run(analysis.dataset(*pairs), pairs)

    assert finding.severity is Severity.WARNING
    assert finding.message == (
        "image dimensions are inconsistent: 9 of 10 images are 32x32, 1 uses another size"
    )
    assert finding.evidence["distinct_sizes"] == 2
    assert finding.evidence["dominant"] == {"dimensions": "32x32", "images": 9}
    assert finding.evidence["sizes"] == {"32x32": 9, "500x500": 1}


def test_a_single_outlier_among_many_is_reported_as_an_outlier(analysis):
    pairs = [image(analysis, f"image{index}.png") for index in range(4)]
    pairs.append(image(analysis, "odd.png", width=500, height=500))

    (finding,) = check().run(analysis.dataset(*pairs), pairs)

    assert finding.message == (
        "image dimensions vary widely: 5 images use 2 different sizes, "
        "and no size accounts for more than 4 of them"
    )
    assert finding.evidence["dominant"] is None


def test_widely_varying_sizes_are_reported_as_varying(analysis):
    pairs = [
        image(analysis, "a.png", width=32, height=32),
        image(analysis, "b.png", width=64, height=64),
        image(analysis, "c.png", width=128, height=128),
    ]

    (finding,) = check().run(analysis.dataset(*pairs), pairs)

    assert finding.message == (
        "image dimensions vary widely: 3 images use 3 different sizes, "
        "and no size accounts for more than 1 of them"
    )


def test_the_dominant_share_threshold_is_configurable(analysis):
    pairs = [image(analysis, f"image{index}.png") for index in range(4)]
    pairs.append(image(analysis, "odd.png", width=500, height=500))

    (finding,) = check(QualityThresholds(image_dominant_share=1.0)).run(
        analysis.dataset(*pairs), pairs
    )

    assert finding.message.startswith("image dimensions vary widely")


def test_mixed_colour_modes_are_reported(analysis):
    pairs = [
        image(analysis, "a.png", mode="RGB"),
        image(analysis, "b.png", mode="RGB"),
        image(analysis, "c.png", mode="L"),
    ]

    findings = check().run(analysis.dataset(*pairs), pairs)
    modes = next(finding for finding in findings if "colour modes" in finding.message)

    assert modes.severity is Severity.WARNING
    assert modes.message == "images use mixed colour modes (RGB: 2, L: 1)"
    assert modes.evidence == {"modes": {"RGB": 2, "L": 1}, "images": 3}


def test_consistent_colour_modes_are_not_reported(analysis):
    pairs = [image(analysis, f"image{index}.png") for index in range(2)]

    findings = check().run(analysis.dataset(*pairs), pairs)

    assert not any("colour modes" in finding.message for finding in findings)


def test_failed_images_are_ignored(analysis):
    pairs = [analysis.failed("broken.png", error="UnidentifiedImageError: nope")]

    assert check().run(analysis.dataset(*pairs), pairs) == []


def test_many_small_images_are_capped_and_summarised(analysis):
    pairs = [image(analysis, f"icon{index}.png", width=4, height=4) for index in range(5)]

    findings = check(QualityThresholds(max_named_files=2)).run(analysis.dataset(*pairs), pairs)
    summary = next(f for f in findings if "further image(s)" in f.message)

    assert len([f for f in findings if f.path is not None]) == 2
    assert summary.message == "3 further image(s) are smaller than 16px in one dimension"
    assert summary.evidence == {"small_images": 5, "listed": 2}
