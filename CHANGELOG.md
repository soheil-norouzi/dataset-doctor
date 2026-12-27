# Changelog

All notable changes to Dataset Doctor are recorded here. The format follows
[Keep a Changelog](https://keepachangelog.com/en/1.1.0/) and releases use
[Semantic Versioning](https://semver.org/).

## [0.1.0] - 2026-12-28

First public release. Dataset Doctor is a local-first CLI that measures what is
inside a dataset and reports evidence-backed observations; it does not modify
data, assign a quality score, or require network access.

### Added

- Recursive, deterministic dataset scanning with `--exclude` glob controls
  (`*`, `**`, name matches, and explicit reporting of matched and unmatched
  patterns).
- Analyzers for CSV/TSV/TAB, JSON/JSON Lines, raster images (PNG/JPEG/TIFF/BMP/WEBP),
  and NumPy `.npy`/`.npz` files, with configurable sampling per file.
- Quality checks for file integrity, missing values, duplicate rows, image size
  and consistency, metadata/documentation, dataset coverage, and class balance
  via `--label-column`.
- Central `QualityThresholds`, TOML overrides via `--config`, and domain profiles
  via `--profile` (`general`, `vision`, `tabular`, `neuroscience`), with
  precedence `defaults < profile < --config`.
- Reports in console, JSON, self-contained HTML, printable PDF, and generated
  Markdown dataset cards (`document`), all rendered from one report model.
- Report provenance for exclusions, profile, threshold source and effective
  threshold values; JSON `report_version` starts at `1` with additive-only
  changes within a version.
- Rule-based, evidence-linked recommendations derived from findings.
- `--fail-on warning|critical` exit-code gate for CI workflows.
- Packaging under the PyPI distribution name `dataset-doctor-cli`, installing
  the `dataset-doctor` command, with a wheel/sdist smoke-test CI pipeline and a
  trusted-publishing release workflow.

### Notes

- `dataset-doctor` on PyPI is an unrelated project, so the distribution is
  named `dataset-doctor-cli`; the command and `dataset_doctor` import package
  are unchanged.
- The repository is MIT licensed.
