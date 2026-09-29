import numpy as np
from PIL import Image

from dataset_doctor.analyzers.image import analyze_image


def test_rgb_image_geometry_and_channels(make_png):
    path = make_png(np.full((4, 8, 3), 200, dtype=np.uint8), name="rgb.png")

    result = analyze_image(path)

    assert result.ok
    assert result.details["width"] == 8
    assert result.details["height"] == 4
    assert result.details["pixels"] == 32
    assert result.details["aspect_ratio"] == 2.0
    assert result.details["mode"] == "RGB"
    assert result.details["format"] == "PNG"
    assert set(result.details["channels"]) == {"R", "G", "B"}
    assert result.details["is_grayscale"] is False
    assert result.details["has_alpha"] is False


def test_channel_statistics_match_the_pixels(make_png):
    array = np.zeros((2, 2, 3), dtype=np.uint8)
    array[:, :, 0] = 255
    array[:, :, 1] = 128
    array[:, :, 2] = 64

    details = analyze_image(make_png(array, name="colored.png")).details

    assert details["channels"]["R"]["min"] == 255
    assert details["channels"]["R"]["max"] == 255
    assert details["channels"]["G"]["mean"] == 128.0
    assert details["channels"]["B"]["median"] == 64.0


def test_grayscale_image_is_recognised(make_png):
    path = make_png(np.full((5, 5), 42, dtype=np.uint8), name="gray.png")

    details = analyze_image(path).details

    assert details["is_grayscale"] is True
    assert set(details["channels"]) == {"L"}
    assert details["channels"]["L"]["mean"] == 42.0


def test_alpha_channel_is_described(make_png):
    array = np.zeros((2, 2, 4), dtype=np.uint8)
    array[0, 0, 3] = 255

    details = analyze_image(make_png(array, name="alpha.png")).details

    assert details["has_alpha"] is True
    assert details["alpha"]["min"] == 0
    assert details["alpha"]["max"] == 255
    assert details["alpha"]["transparent_pixels"] == 3
    assert details["alpha"]["opaque_pixels"] == 1


def test_wide_intensity_range_is_preserved(tmp_path):
    """A 16/32-bit intensity image must not be reported as an 8-bit one."""
    array = np.array([[0, 1000], [2000, 3000]], dtype=np.int32)
    path = tmp_path / "intensity.tiff"
    Image.fromarray(array).save(path, format="TIFF")

    details = analyze_image(path).details

    assert details["mode"] == "I"
    assert details["is_grayscale"] is True
    assert details["channels"]["L"]["min"] == 0
    assert details["channels"]["L"]["max"] == 3000


def test_luminance_follows_rec601_for_colour_images(make_png):
    details = analyze_image(make_png(np.full((2, 2, 3), 100, dtype=np.uint8))).details

    assert details["luminance"]["mean"] == 100.0


def test_histograms_cover_every_channel(make_png):
    details = analyze_image(make_png(np.zeros((2, 2, 3), dtype=np.uint8))).details

    assert set(details["histograms"]) == {"R", "G", "B"}
    assert sum(details["histograms"]["R"]) == 4


def test_tiny_image_is_measured_but_not_judged(make_png):
    """The size threshold lives in the quality layer, not in the analyzer."""
    result = analyze_image(make_png(np.zeros((4, 4, 3), dtype=np.uint8), name="tiny.png"))

    assert result.details["width"] == 4
    assert result.details["height"] == 4
    assert result.warnings == []


def test_normal_image_has_no_warnings(make_png):
    result = analyze_image(make_png(np.zeros((32, 32, 3), dtype=np.uint8), name="ok.png"))

    assert result.warnings == []


def test_broken_image_fails_without_raising(tmp_path):
    path = tmp_path / "broken.png"
    path.write_bytes(b"this is not a png")

    result = analyze_image(path)

    assert not result.ok
    assert "UnidentifiedImageError" in result.error
