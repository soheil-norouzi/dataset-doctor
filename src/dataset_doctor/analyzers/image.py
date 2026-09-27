"""
Analyzer for raster images ``.png``, ``.jpg``, ``.tiff``, ``.bmp``, ``.webp``.
"""

from pathlib import Path
from typing import Any

import numpy as np
from PIL import Image, UnidentifiedImageError

from dataset_doctor.analyzers._helpers import error_result, native
from dataset_doctor.models.analysis import AnalysisResult

FILE_TYPE = "Image"

#: Images smaller than this in either dimension are worth flagging.
SMALL_IMAGE_PIXELS = 16

#: PIL modes that describe single channel (intensity) data.
GRAYSCALE_MODES = {"1", "L", "LA", "I", "I;16", "I;16B", "I;16L", "F"}

#: Rec. 601 luminance weights, used for the brightness summary of colour images.
LUMINANCE_WEIGHTS = (0.299, 0.587, 0.114)

OPEN_ERRORS = (
    OSError,
    UnidentifiedImageError,
    ValueError,
    Image.DecompressionBombError,
)


def analyze_image(path: Path) -> AnalysisResult:
    """
    Analyze an image: geometry, mode and per-channel pixel statistics.

    Statistics are computed from the *native* pixel array, so 16-bit or float
    scientific images are described with their real value range instead of
    being silently clipped to 8-bit by a conversion to RGB.

    Has no ``sample_size`` parameter: pixels are not rows, and sampling would
    make the reported brightness range depend on which pixels were picked.
    """
    try:
        # The file handle is closed as soon as metadata and pixels have been
        # read; everything below works on the in-memory array only.
        with Image.open(path) as image:
            width, height = image.size
            mode = image.mode
            image_format = image.format  # None for images without a container format
            array = np.asarray(image)
    except OPEN_ERRORS as error:
        return error_result(FILE_TYPE, error)

    # Channels are named from the array layout rather than from the PIL mode, so
    # a 16-bit "I;16" image is reported as one intensity channel, not as RGB.
    channels = _channels(array)
    alpha = _alpha(array)

    warnings: list[str] = []
    if width < SMALL_IMAGE_PIXELS or height < SMALL_IMAGE_PIXELS:
        warnings.append(f"unusually small image ({width}x{height} pixels)")
    if width == 0 or height == 0:
        warnings.append("image contains no pixels")
    if alpha is not None and alpha["max"] == 0:
        warnings.append("image is fully transparent")

    return AnalysisResult(
        file_type=FILE_TYPE,
        details={
            "width": int(width),
            "height": int(height),
            "pixels": int(width) * int(height),
            "megapixels": round(width * height / 1_000_000, 2),
            "aspect_ratio": round(width / height, 3) if height else None,
            "mode": mode,
            "format": image_format,
            "has_alpha": alpha is not None,
            # Mode based on purpose: comparing every pixel of every channel would
            # cost time proportional to image size for the same answer.
            "is_grayscale": mode in GRAYSCALE_MODES,
            "channels": {name: _stats(values) for name, values in channels.items()},
            "luminance": _stats(_luminance(channels, array)),
            "alpha": alpha,
            "histograms": {
                name: native(np.histogram(values, bins=16)[0].tolist())
                for name, values in channels.items()
            },
        },
        warnings=warnings,
    )


def _channels(array: np.ndarray) -> dict[str, np.ndarray]:
    """Split an image array into the channels that get reported."""
    if array.ndim == 2:
        return {"L": array}
    if array.shape[2] in (2, 4):
        return {"R": array[:, :, 0], "G": array[:, :, 1], "B": array[:, :, 2]}
    if array.shape[2] >= 3:
        return {"R": array[:, :, 0], "G": array[:, :, 1], "B": array[:, :, 2]}
    return {"L": array[:, :, 0]}


def _alpha(array: np.ndarray) -> dict[str, Any] | None:
    """Describe the alpha channel, when the image has one."""
    if array.ndim != 3 or array.shape[2] not in (2, 4):
        return None

    alpha = array[:, :, -1]
    total = int(alpha.size)
    # "Transparent" means "at the lowest value of this image's own alpha range",
    # which stays correct for 16-bit or float images where 255 is not the max.
    lowest = alpha.min()
    highest = alpha.max()
    transparent = int((alpha == lowest).sum())

    return {
        "min": native(lowest),
        "max": native(highest),
        "mean": round(float(alpha.mean()), 2),
        "transparent_pixels": transparent,
        "transparent_pct": round(transparent / total * 100, 2) if total else 0.0,
        "opaque_pixels": int((alpha == highest).sum()),
    }


def _luminance(channels: dict[str, np.ndarray], array: np.ndarray) -> np.ndarray:
    """Per-pixel brightness: Rec. 601 for colour, the data itself otherwise."""
    if {"R", "G", "B"} <= channels.keys():
        # Cast to float first: weighted sums over uint8 would wrap around.
        red, green, blue = (channels[name] for name in ("R", "G", "B"))
        return (
            LUMINANCE_WEIGHTS[0] * red.astype(np.float64)
            + LUMINANCE_WEIGHTS[1] * green.astype(np.float64)
            + LUMINANCE_WEIGHTS[2] * blue.astype(np.float64)
        )
    return array.astype(np.float64)


def _stats(values: np.ndarray) -> dict[str, Any]:
    """Min/max/mean/std/median of one channel, in the channel's own dtype."""
    return {
        "min": native(values.min()),
        "max": native(values.max()),
        "mean": round(float(values.mean()), 2),
        "std": round(float(values.std()), 2),
        "median": round(float(np.median(values)), 2),
    }
