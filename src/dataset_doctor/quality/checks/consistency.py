"""
Image geometry, per image and across images.

Two questions: is this image plausible data rather than a thumbnail, and do the
images agree with each other? Mixed sizes and mixed colour modes are a classic
cause of silent preprocessing bugs, so they are worth seeing before the data
reaches a training loop.
"""

from dataset_doctor.models.analysis import AnalysisResult, ScanResults
from dataset_doctor.models.dataset import DatasetInfo
from dataset_doctor.models.file import FileInfo
from dataset_doctor.models.quality import Category, QualityFinding, Severity
from dataset_doctor.quality.base import QualityCheck
from dataset_doctor.quality.checks._helpers import capped

#: How many distinct sizes are quoted in the evidence before it is truncated.
MAX_LISTED_SIZES = 10


class ImageConsistencyCheck(QualityCheck):
    """
    Report images that are implausibly small and sets that do not agree.

    Per-image size and cross-image consistency live together because they are
    the same concern measured at two scales.
    """

    name = "image_consistency"
    category = Category.CONSISTENCY

    def run(self, dataset: DatasetInfo, analyses: ScanResults) -> list[QualityFinding]:
        images = [
            (file, result)
            for file, result in analyses
            if result is not None and result.ok and result.file_type == "Image"
        ]
        if not images:
            return []

        findings = self._small_images(images)
        if len(images) < 2:
            # A single image cannot disagree with anything, but it can be tiny.
            return findings

        findings.extend(self._dimensions(images))
        findings.extend(self._modes(images))
        return findings

    def _small_images(self, images: list[tuple[FileInfo, AnalysisResult]]) -> list[QualityFinding]:
        minimum = self.thresholds.min_image_pixels
        small = [
            (file, result)
            for file, result in images
            if (result.details.get("width") or 0) < minimum
            or (result.details.get("height") or 0) < minimum
        ]
        named, omitted = capped(small, self.thresholds.max_named_files)

        findings = [
            QualityFinding(
                message=(
                    f"image is smaller than {minimum}px in one dimension "
                    f"({result.details['width']}x{result.details['height']} pixels)"
                ),
                category=self.category,
                severity=Severity.WARNING,
                check=self.name,
                path=file.path,
                evidence={
                    "width": result.details["width"],
                    "height": result.details["height"],
                    "min_pixels": minimum,
                },
            )
            for file, result in named
        ]

        if omitted:
            findings.append(
                QualityFinding(
                    message=(
                        f"{omitted:,} further image(s) are smaller than {minimum}px "
                        "in one dimension"
                    ),
                    category=self.category,
                    severity=Severity.WARNING,
                    check=self.name,
                    evidence={"small_images": len(small), "listed": len(named)},
                )
            )
        return findings

    def _dimensions(self, images: list[tuple[FileInfo, AnalysisResult]]) -> list[QualityFinding]:
        sizes: dict[str, int] = {}
        for _, result in images:
            key = f"{result.details['width']}x{result.details['height']}"
            sizes[key] = sizes.get(key, 0) + 1

        total = sum(sizes.values())

        if len(sizes) == 1:
            size, count = next(iter(sizes.items()))
            return [
                QualityFinding(
                    message=f"all {count:,} images share the same dimensions ({size})",
                    category=self.category,
                    severity=Severity.INFO,
                    check=self.name,
                    evidence={"dimensions": size, "images": count},
                )
            ]

        ranked = sorted(sizes.items(), key=lambda item: (-item[1], item[0]))
        dominant_size, dominant_count = ranked[0]
        differences = total - dominant_count
        is_dominant = dominant_count / total >= self.thresholds.image_dominant_share

        if is_dominant:
            verb = "uses" if differences == 1 else "use"
            message = (
                f"image dimensions are inconsistent: {dominant_count:,} of {total:,} "
                f"images are {dominant_size}, {differences:,} {verb} another size"
            )
        else:
            # With no clear majority, naming a "most common" size would be an
            # arbitrary pick between ties; say so instead.
            message = (
                f"image dimensions vary widely: {total:,} images use {len(sizes)} "
                f"different sizes, and no size accounts for more than "
                f"{dominant_count:,} of them"
            )

        return [
            QualityFinding(
                message=message,
                category=self.category,
                severity=Severity.WARNING,
                check=self.name,
                evidence={
                    "images": total,
                    "distinct_sizes": len(sizes),
                    "sizes": dict(ranked[:MAX_LISTED_SIZES]),
                    "sizes_omitted": max(0, len(ranked) - MAX_LISTED_SIZES),
                    "dominant": (
                        {"dimensions": dominant_size, "images": dominant_count}
                        if is_dominant
                        else None
                    ),
                },
            )
        ]

    def _modes(self, images: list[tuple[FileInfo, AnalysisResult]]) -> list[QualityFinding]:
        modes: dict[str, int] = {}
        for _, result in images:
            mode = str(result.details.get("mode"))
            modes[mode] = modes.get(mode, 0) + 1

        if len(modes) < 2:
            return []

        ranked = sorted(modes.items(), key=lambda item: (-item[1], item[0]))
        summary = ", ".join(f"{mode}: {count:,}" for mode, count in ranked)

        return [
            QualityFinding(
                message=f"images use mixed colour modes ({summary})",
                category=self.category,
                severity=Severity.WARNING,
                check=self.name,
                evidence={"modes": dict(ranked), "images": sum(modes.values())},
            )
        ]
