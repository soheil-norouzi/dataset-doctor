"""Release metadata must stay consistent across the project."""

import tomllib
from pathlib import Path

from dataset_doctor import __version__

ROOT = Path(__file__).resolve().parents[1]


def project_metadata():
    with (ROOT / "pyproject.toml").open("rb") as handle:
        return tomllib.load(handle)["project"]


def test_package_version_matches_pyproject():
    assert __version__ == project_metadata()["version"]


def test_distribution_name_avoids_the_occupied_pypi_name():
    """`dataset-doctor` on PyPI is unrelated; the command/import stay unchanged."""
    metadata = project_metadata()

    assert metadata["name"] == "dataset-doctor-cli"
    assert metadata["scripts"]["dataset-doctor"] == "dataset_doctor.cli:main"


def test_build_backend_maps_the_distribution_to_the_import_package():
    with (ROOT / "pyproject.toml").open("rb") as handle:
        config = tomllib.load(handle)

    backend = config["tool"]["uv"]["build-backend"]
    assert backend["module-name"] == "dataset_doctor"
    assert backend["module-root"] == "src"
