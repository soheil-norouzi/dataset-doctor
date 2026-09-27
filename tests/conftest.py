"""Shared fixtures for the Dataset Doctor test suite.

Every fixture builds its data in ``tmp_path``: tests must not depend on the
sample dataset that happens to sit in the repository.
"""

import numpy as np
import pytest
from PIL import Image

#: The three-row CSV used in the project documentation.
MOUSE_CSV = "name,age,score\nmouse1,20,0.8\nmouse2,,0.7\nmouse3,25,0.9\n"

#: Five flat records, two of which carry a null value.
MOUSE_JSONL = (
    "\n".join(
        [
            '{"name": "Alice", "age": 30, "city": "New York", "salary": 50000}',
            '{"name": "Bob", "age": 25, "city": "Los Angeles", "salary": 60000}',
            '{"name": "Charlie", "age": null, "city": "Chicago", "salary": 55000}',
            '{"name": "Diana", "age": 35, "city": "New York", "salary": null}',
            '{"name": "Eve", "age": 28, "city": "Boston", "salary": 48000}',
        ]
    )
    + "\n"
)


@pytest.fixture
def mouse_csv(tmp_path):
    """Write the documentation CSV and return its path."""
    path = tmp_path / "data.csv"
    path.write_text(MOUSE_CSV, encoding="utf-8")
    return path


@pytest.fixture
def mouse_jsonl(tmp_path):
    """Write a JSON Lines file with two missing values."""
    path = tmp_path / "data.jsonl"
    path.write_text(MOUSE_JSONL, encoding="utf-8")
    return path


@pytest.fixture
def make_png(tmp_path):
    """Write a PNG from a NumPy array (the mode follows the array shape)."""

    def _make(array, name="image.png"):
        path = tmp_path / name
        Image.fromarray(array).save(path)
        return path

    return _make


@pytest.fixture
def make_npy(tmp_path):
    """Write a ``.npy`` file from a NumPy array."""

    def _make(array, name="array.npy"):
        path = tmp_path / name
        np.save(path, array)
        return path

    return _make


@pytest.fixture
def sample_dataset(tmp_path):
    """A dataset holding analyzable, unsupported and unreadable files."""
    dataset = tmp_path / "dataset"
    (dataset / "images").mkdir(parents=True)
    (dataset / "data.csv").write_text("a,b\n1,2\n", encoding="utf-8")
    (dataset / "records.jsonl").write_text('{"a": 1}\n{"a": 2}\n', encoding="utf-8")
    Image.new("RGB", (8, 4), (255, 0, 0)).save(dataset / "images" / "red.png")
    (dataset / "broken.png").write_bytes(b"not an image")
    (dataset / "notes.txt").write_text("unsupported", encoding="utf-8")
    return dataset
