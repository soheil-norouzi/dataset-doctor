from pathlib import Path
from typing import Any

from PIL import Image
import numpy as np

from dataset_doctor.models.analysis import AnalysisResult


def analyze_image(
    path: Path
) -> AnalysisResult:
    """
    Analyze image files with comprehensive quality metrics.
    """
    
    try:
        with Image.open(path) as img:
            # Basic info
            width, height = img.size
            mode = img.mode
            format_ = img.format
            
            # Convert to numpy for analysis
            if mode in ('RGBA', 'LA', 'P'):
                # Handle transparency
                rgb_img = img.convert('RGB')
            else:
                rgb_img = img.convert('RGB')
            
            arr = np.array(rgb_img)
            
            # Channel statistics
            channels = {
                'R': arr[:, :, 0],
                'G': arr[:, :, 1],
                'B': arr[:, :, 2],
            }
            
            channel_stats = {}
            for name, channel in channels.items():
                channel_stats[name] = {
                    "min": int(channel.min()),
                    "max": int(channel.max()),
                    "mean": float(channel.mean()),
                    "std": float(channel.std()),
                    "median": float(np.median(channel)),
                }
            
            # Overall brightness (luminance)
            luminance = 0.299 * arr[:, :, 0] + 0.587 * arr[:, :, 1] + 0.114 * arr[:, :, 2]
            
            # Detect issues
            is_grayscale = np.allclose(arr[:, :, 0], arr[:, :, 1]) and np.allclose(arr[:, :, 1], arr[:, :, 2])
            
            # Check for corruption/oddities
            has_alpha = mode in ('RGBA', 'LA')
            alpha_channel = None
            if has_alpha:
                alpha = np.array(img)[:, :, 3]
                alpha_channel = {
                    "min": int(alpha.min()),
                    "max": int(alpha.max()),
                    "mean": float(alpha.mean()),
                    "transparent_pixels": int((alpha == 0).sum()),
                    "opaque_pixels": int((alpha == 255).sum()),
                }
            
            # Color histogram (simplified)
            hist_r = np.histogram(arr[:, :, 0], bins=16, range=(0, 255))[0].tolist()
            hist_g = np.histogram(arr[:, :, 1], bins=16, range=(0, 255))[0].tolist()
            hist_b = np.histogram(arr[:, :, 2], bins=16, range=(0, 255))[0].tolist()
            
            return AnalysisResult(
                file_type="Image",
                details={
                    "width": width,
                    "height": height,
                    "mode": mode,
                    "format": format_,
                    "megapixels": round(width * height / 1_000_000, 2),
                    "aspect_ratio": round(width / height, 2),
                    "has_alpha": has_alpha,
                    "is_grayscale": bool(is_grayscale),
                    "channels": channel_stats,
                    "luminance": {
                        "min": float(luminance.min()),
                        "max": float(luminance.max()),
                        "mean": float(luminance.mean()),
                        "std": float(luminance.std()),
                    },
                    "alpha": alpha_channel,
                    "histograms": {
                        "R": hist_r,
                        "G": hist_g,
                        "B": hist_b,
                    },
                },
            )
    except Exception as e:
        return AnalysisResult(
            file_type="Image",
            details={
                "error": str(e),
                "path": str(path),
            },
        )