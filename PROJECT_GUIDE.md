# Dataset Doctor — Project Structure and Continuation Guide

This guide reflects the repository as inspected on 2026-12-20. It describes the current implementation and its boundaries so a contributor or coding assistant can orient themselves before changing code.

## Project at a glance

Dataset Doctor is a local Python CLI that recursively scans a dataset directory, recognizes a limited set of file formats, measures their contents, applies configurable quality checks, and emits a report. It records observations and evidence; it does not modify the dataset or assign a single quality score.

The working pipeline is:

```text
CLI -> analyze command -> filesystem scanner -> analyzer registry -> per-format analyzers
                                                   |                           |
                                                   +------ AnalysisResult -----+
                                                                            |
                                  quality checks <- QualityEngine <- scan results
                                                                            |
                    ReportBuilder -> DatasetReport -> console / JSON / HTML / PDF
```

Key contracts:

- `FileInfo`/`DatasetInfo` describe files and the dataset inventory.
- Each analyzer returns an `AnalysisResult`; unsupported files return `None`, and parse failures are represented by an error result.
- Quality checks consume measurements and return `QualityFinding` values with severity, category, and evidence. They do not open files.
- `ReportBuilder` calculates common aggregates once. Renderers format the same `DatasetReport` and should not recompute analysis.
- The CLI catches invalid dataset paths. Individual file and check failures are captured so the rest of the report can still be produced.

## Repository tree

```text
dataset-doctor/
├── .github/
│   └── workflows/
│       ├── ci.yml                   # lint, test matrix (3.12/3.13), build + wheel/sdist smoke test
│       └── release.yml              # tag-triggered PyPI trusted publishing + TestPyPI dry run
├── .gitignore
├── .python-version
├── CHANGELOG.md                     # release history
├── CONTRIBUTORS.md                  # project maintainer and contributors
├── LICENSE                          # MIT
├── README.md
├── PROJECT_GUIDE.md                 # this contributor/AI orientation guide
├── docs/
│   └── report-schema.md             # JSON report contract and compatibility policy
├── pyproject.toml                   # package metadata, dependencies, CLI entry point, dev config
├── uv.lock                          # pinned dependency resolution for uv
├── src/
│   └── dataset_doctor/
│       ├── __init__.py               # package version and package description
│       ├── cli.py                    # Typer app and command registration
│       ├── commands/
│       │   ├── __init__.py           # command package
│       │   ├── _audit.py             # shared scan/analyze/evaluate/build pipeline
│       │   ├── analyze.py            # analyze command orchestration and rendering
│       │   └── document.py           # Markdown dataset card command
│       ├── scanner/
│       │   ├── __init__.py           # scanner package
│       │   ├── excludes.py           # --exclude pattern normalization and matching
│       │   └── filesystem.py         # recursive file discovery and inventory models
│       ├── analyzers/
│       │   ├── __init__.py           # extension registry, dispatch, exception boundary
│       │   ├── _helpers.py           # shared conversion, sampling, and stats helpers
│       │   ├── csv.py                # CSV, TSV, TAB measurements
│       │   ├── json.py               # JSON document and JSON Lines measurements
│       │   ├── image.py              # raster image geometry and pixel statistics
│       │   └── numpy.py              # NPY arrays and NPZ archives
│       ├── models/
│       │   ├── __init__.py           # model package
│       │   ├── analysis.py           # AnalysisResult and ScanResults
│       │   ├── dataset.py            # DatasetInfo and derived inventory summaries
│       │   ├── file.py               # FileInfo
│       │   └── quality.py            # Severity, Category, QualityFinding, QualityReport
│       ├── quality/
│       │   ├── __init__.py           # public evaluate() convenience API
│       │   ├── base.py               # QualityCheck contract
│       │   ├── config.py             # QualityThresholds defaults, validation, and TOML loading
│       │   ├── profiles.py           # domain threshold presets and config/profile resolution
│       │   ├── engine.py             # executes checks, captures check errors, orders findings
│       │   └── checks/
│       │       ├── __init__.py       # explicit default check registration/order
│       │       ├── _helpers.py       # bounded lists, percentages, doc and stats helpers
│       │       ├── class_balance.py  # class distribution of the nominated label column
│       │       ├── consistency.py    # small/mixed/inconsistent image sets
│       │       ├── coverage.py       # empty or poorly analyzable dataset coverage
│       │       ├── duplicates.py     # repeated rows in tabular inputs
│       │       ├── files.py          # empty, failed, unsupported file findings
│       │       ├── metadata.py       # README/metadata/license and empty metadata checks
│       │       └── missing_values.py # missing CSV/JSON fields and NumPy NaNs
│       └── reports/
│           ├── __init__.py           # report package exports
│           ├── builder.py            # assembles the canonical DatasetReport
│           ├── model.py              # report DTOs consumed by every renderer
│           ├── recommendations.py    # evidence-matched, rule-based next steps
│           ├── console.py            # Rich terminal rendering
│           ├── json.py               # machine-readable JSON serialization
│           ├── html.py               # self-contained HTML report
│           ├── markdown.py           # generated Markdown dataset card
│           └── pdf.py                # PDF export rendered from report HTML
├── tests/
│   ├── conftest.py                   # shared factories and fixtures
│   ├── test_cli.py                   # CLI arguments, output, and exit behavior
│   ├── test_scanner.py               # recursive discovery, inventory and exclusions
│   ├── test_excludes.py              # --exclude pattern language
│   ├── test_registry.py              # extension lookup and analyzer dispatch
│   ├── test_helpers.py               # shared analyzer helper behavior
│   ├── test_csv_analyzer.py          # CSV/TSV analyzer behavior
│   ├── test_json_analyzer.py         # JSON and JSON Lines behavior
│   ├── test_image_analyzer.py        # raster image measurements
│   ├── test_numpy_analyzer.py        # NPY/NPZ array measurements
│   ├── test_models.py                # core data models
│   ├── test_package_metadata.py      # version, distribution name and build-backend mapping
│   ├── test_quality_models.py        # findings and quality report models
│   ├── test_quality_config.py        # threshold defaults, TOML overrides and rejection
│   ├── test_quality_profiles.py      # domain presets, validation and config precedence
│   ├── test_quality_engine.py        # check orchestration and ordering│   ├── test_quality_checks_files.py  # file integrity check
│   ├── test_quality_checks_missing_values.py # missingness check
│   ├── test_quality_checks_duplicates.py      # duplicate row check
│   ├── test_quality_checks_consistency.py     # image consistency check
│   ├── test_quality_checks_metadata.py        # metadata check
│   ├── test_quality_checks_class_balance.py   # label distribution check
│   ├── test_quality_checks_coverage.py        # coverage check
│   ├── test_report_model.py          # report DTOs
│   ├── test_report_builder.py        # report assembly and aggregates
│   ├── test_reports.py               # console/JSON behavior and shared report output
│   ├── test_html_report.py           # HTML-specific rendering
│   ├── test_markdown_report.py       # generated dataset card
│   └── test_pdf_report.py            # PDF structure/layout/rendering
└── test_dataset/                     # hand-made end-to-end example dataset
    ├── data.csv
    ├── data.jsonl
    ├── image.png                     # deliberately invalid image to demonstrate failure handling
    ├── metadata.json
    └── real_image.png
```

## Directory and module responsibilities

### Entrypoints and orchestration

- `pyproject.toml` defines Python `>=3.12`, package version `0.1.0`, runtime dependencies (`humanize`, `numpy`, `pandas`, `Pillow`, `rich`, `typer`), development dependencies (`pytest`, `ruff`), and the `dataset-doctor = dataset_doctor.cli:main` console script. The PyPI distribution is named `dataset-doctor-cli` because `dataset-doctor` is taken by an unrelated project; `[tool.uv.build-backend]` maps that distribution to the `dataset_doctor` import package (`module-name = "dataset_doctor"`, `module-root = "src"`).
- `src/dataset_doctor/cli.py` creates the Typer app, exposes `version`, and registers `commands.analyze.analyze` and `commands.document.document`.
- `src/dataset_doctor/commands/_audit.py` owns the shared scan -> analyze -> evaluate -> build sequence. Keeping it in one place means the audit report and a generated dataset card consume identical measurements. It resolves the profile and threshold file before reading any file, raising `ConfigError` for an unknown profile or invalid threshold file, and lets an unscannable path raise `OSError`; each command decides how to print those.
- `src/dataset_doctor/commands/analyze.py` owns the user-facing audit options and renders the report. It supports console, JSON, HTML, and PDF; sampling; `--exclude` patterns; `--profile` domain presets; `--config` threshold overrides; `--label-column` class balance; file output; and `--fail-on none|warning|critical`. PDF requires an output path because its content is binary.
- `src/dataset_doctor/commands/document.py` generates a Markdown dataset card from the same audit. It prints to stdout by default, writes `--output` when asked, and refuses to overwrite an existing file without `--force`. It supports `--title` plus the same profile, scope, threshold, label and sampling options as `analyze`.
- `scanner/filesystem.py` validates that the path exists and is a directory, recursively enumerates files in stable sorted order, applies the exclude patterns, and collects extension and byte size. It does not read file content. Excluded paths are retained with the pattern that matched them, so the report can state its own scope.
- `scanner/excludes.py` defines the pattern language: `*` stays within one path component, `**` crosses components, a pattern without `/` is tried against every component, and a path pattern matches any prefix (excluding a folder excludes its subtree). Matching is case-sensitive on every platform.

### Analyzers and registry

`analyzers/__init__.py` maps extensions to analyzers and provides one safe dispatch entry point. Extensions are normalized to lowercase. Unsupported extensions produce `None`; any analyzer exception is converted into a failed `AnalysisResult`, allowing the dataset run to continue. The currently registered extensions are:

- Delimited text: `.csv`, `.tsv`, `.tab`
- JSON: `.json`, `.jsonl`, `.ndjson`
- Images: `.png`, `.jpg`, `.jpeg`, `.tif`, `.tiff`, `.bmp`, `.webp`
- NumPy: `.npy`, `.npz`

Analyzer responsibilities:

- `csv.py`: tabular rows/columns, truncation/sample metadata, missing and duplicate counts, memory use, column statistics. TSV/TAB delimiters are selected from the extension.
- `json.py`: detects JSON Lines versus a single JSON document, normalizes values into records, flattens nested fields, and reports record/field inventory, missingness, nesting, and sample information.
- `image.py`: reads raster dimensions, format/mode/channels, per-channel and luminance statistics, alpha/transparency, and histograms. Image analysis is not row-sampled.
- `numpy.py`: reads NPY or arrays in an NPZ archive and describes shape, dtype, size, sample status, numeric spread/percentiles, NaN/Inf/zero/negative counts, or string-like statistics.
- `_helpers.py`: converts NumPy/pandas values to plain Python types, handles percentages/sampling/unique values, produces shared series statistics (including a bounded exact value distribution for low-cardinality columns), and constructs analyzer error results.

`AnalysisResult.details` is analyzer-specific measurement data, `warnings` is structural context such as sampling, and `error` denotes failure. `ok` is derived from the absence of an error. Keep details JSON-serializable because report JSON carries them forward.

### Models

- `models/file.py`: `FileInfo(path, extension, size)`; extension is lowercase and includes the dot, or empty for extensionless files.
- `models/dataset.py`: `DatasetInfo(path, files, excluded, exclude_patterns)` plus derived `total_files`, `total_size`, per-extension count/size breakdown, `excluded_count`, `files_on_disk` and `unmatched_patterns`. `ExcludedFile` pairs a removed path with the pattern that matched it.
- `models/analysis.py`: `AnalysisResult` and `ScanResults`, the ordered file/result pairs used by quality evaluation and report construction.
- `models/quality.py`: severity/category enums, evidence-bearing immutable `QualityFinding`, and `QualityReport` lookups/counts/severity gate helpers.

### Quality checks

`quality/config.py` centralizes thresholds. Defaults include missingness warning/critical at 10%/50%, duplicate warning/critical at 5%/20%, label-balance warning/critical at 80%/95%, minimum image dimension 16 pixels, dominant image-size share 90%, documentation and coverage minimum dataset sizes of 10 files, minimum analyzable share 50%, and bounded finding lists. Configuration validates warning/critical order, percentage ranges (0-100), share ranges (0-1, excluding 0), and non-negative counts; `bool` is rejected as a number.

`load_thresholds(path)` reads TOML and applies only the keys present in a single `[thresholds]` table over a base (the defaults or a profile's values), so a config may override one value or all of them. Unknown sections and keys, wrong types, invalid TOML, and unreadable files raise `ConfigError` with the file and offending key named. `thresholds_from_mapping()` exposes the same validation for tests and other callers. The effective values and the config path travel into the report (`thresholds`, `thresholds_source`), so a report stays interpretable after the file is gone.

`quality/profiles.py` defines the built-in threshold presets (`general`, `vision`, `tabular`, `neuroscience`) as small named override sets with a one-line rationale. `get_profile()` resolves `None` to `general` and rejects unknown names with `ConfigError` listing the available profiles. `resolve_thresholds(profile=..., config=...)` returns `(thresholds, profile_name, thresholds_source)` and enforces **defaults < profile < `--config`**: the config loader uses the profile's `QualityThresholds` as its base, so explicit config keys win and unmentioned profile values remain. Profiles tune existing thresholds only; they add no analyzers, checks or automatic fixes.

`quality/checks/__init__.py` explicitly sets the run order. `quality/engine.py` isolates failures per check by converting an exception into a critical `internal` finding, then gives results a stable severity/category/path/message ordering. `ClassBalanceCheck` is registered only when `label_column` is passed to `evaluate()`/`QualityEngine`; without a label there is nothing to balance and guessing one would be a silent assumption.

- `files.py`: zero-byte files, analyzer failures, and unsupported extensions.
- `missing_values.py`: notably incomplete columns/fields and arrays with NaNs.
- `duplicates.py`: duplicate rows using analyzer-provided tabular counts.
- `class_balance.py`: class distribution of the column named by `--label-column`, using the exact value counts stored in tabular statistics (up to 50 distinct scalar values). Reports per file, marks a missing column as a warning rather than a silent no-op, and caps named files with `max_named_files`.
- `consistency.py`: tiny images, varying dimensions, and mixed image modes.
- `metadata.py`: missing README, machine-readable metadata, or license; empty metadata files.
- `coverage.py`: empty datasets and datasets where too few files could be analyzed.
- `_helpers.py`: helper functions for percentages, bounded examples, documentation classification, and retrieving tabular field stats.

Checks consume `DatasetInfo` and `ScanResults`; they do not parse files. A new check belongs in its own module, follows `QualityCheck`, and is added explicitly to `default_checks`.

### Reports

- `reports/model.py` defines the canonical immutable `DatasetReport` and nested summary/composition/file/statistics/recommendation models, including exclusion scope (`exclude_patterns`, `excluded_examples`, `unmatched_patterns`), threshold provenance (`thresholds`, `thresholds_source`, `profile`) and the shared `thresholds_provenance` label. `REPORT_VERSION` tracks the report contract.
- `reports/builder.py` joins scanned files to analyses and findings and computes summary counts, composition ordering, category/severity counts, analyzed share, largest files, excluded counts and examples, effective threshold values, recommendations, and dataset display name.
- `reports/recommendations.py` maps structured evidence to deterministic, rule-based actions. It does not create new findings or alter data.
- `reports/console.py` renders the top-level summary, composition, findings, each file's measurements/notes, recommendations, and footer using Rich.
- `reports/json.py` converts the report to a plain dictionary and pretty JSON document for programmatic use; `thresholds` carries `profile`, `source` and `values`.
- `reports/html.py` renders a complete self-contained HTML document with summary, composition, findings, expandable file details, recommendations, and footer.
- `reports/markdown.py` renders a dataset card: overview and honest coverage, composition, file inventory, per-table column/field summaries, NumPy array and image tables, findings with evidence, rule-based next steps, and the run's scope/profile/threshold provenance. Long inventories and wide tables are capped with explicit counts; dataset values are escaped so a pipe cannot break a table.
- `reports/pdf.py` converts the project's generated HTML into layout blocks and writes a PDF. It has custom text wrapping, page layout, and PDF object writing; no browser runtime is used.

Renderers should remain formatting-only. If a cross-format aggregate is needed, add it to the report model/builder and render it in each output as appropriate.

## Test map and local workflow

`tests/conftest.py` supplies shared factories/fixtures. Tests are organized around scanner, registry, analyzers, models, each quality check/engine, report building/models, and CLI/output formats. The README notes that tests create temporary datasets under pytest `tmp_path`; `test_dataset/` is a manual demo, not a required test fixture.

Commands documented by the project:

```bash
uv sync
uv run dataset-doctor --help
uv run dataset-doctor analyze test_dataset
uv run dataset-doctor analyze DATASET --format json --output report.json
uv run dataset-doctor analyze DATASET --format html --output report.html
uv run dataset-doctor analyze DATASET --format pdf --output report.pdf
uv run dataset-doctor analyze DATASET --exclude 'raw/**' --config thresholds.toml
uv run dataset-doctor analyze DATASET --profile vision
uv run dataset-doctor analyze DATASET --profile tabular --config thresholds.toml
uv run dataset-doctor analyze DATASET --label-column diagnosis
uv run dataset-doctor document DATASET --profile neuroscience --output DATASET_CARD.md
uv run pytest
uv run ruff check .
uv run ruff format .
```

## How to extend the project

### Add a file format

1. Add an analyzer module implementing the `AnalysisResult` contract; return plain serializable values in `details` and represent expected input failures as error results.
2. Register its extension(s) in `analyzers/ANALYZERS`.
3. Decide whether sampling is supported by adding a `sample_size` parameter to the analyzer if appropriate.
4. Add focused analyzer and registry tests; add a renderer-specific view if a generic details view is not adequate.
5. If quality checks should use new measurements, update/add a check and test the evidence/threshold behavior.

### Add a quality rule

1. Put threshold values in `QualityThresholds` if users should be able to configure them.
2. Implement a check that only consumes inventory and analysis results.
3. Include clear evidence keys and bounded examples in findings.
4. Register the check in `default_checks` and test severity, threshold boundaries, and failure behavior.
5. Add a recommendation rule only when the finding supports a defensible concrete next step.

### Add report content

Put derived aggregates in `reports/builder.py`/`reports/model.py`, then update each relevant renderer and serialization tests. Do not duplicate derived calculations across renderers.

## Current scope and known limitations

The README describes the current working feature set as scanning; CSV/JSON/image/NumPy analysis; seven quality checks; console, JSON, HTML, PDF and generated Markdown dataset-card reporting; a CI severity gate; `--exclude` scope control; `--profile` domain presets; `--config` threshold overrides; and `--label-column` class balance. Not implemented according to the README: additional formats such as Parquet/HDF5/NIfTI/EDF and byte-level duplicate-file detection. The README records the MIT license and the GitHub Actions workflows in `.github/workflows/ci.yml` and `release.yml`. Release prep is complete (changelog, JSON contract in `docs/report-schema.md`, distribution name `dataset-doctor-cli`, trusted-publishing workflow, wheel/sdist smoke tests); the first PyPI upload has not happened yet.

## Documentation drift and review notes

- `uv.lock` is a large generated dependency lockfile; `pyproject.toml` is the source of dependency and tool configuration.
- The GitHub Actions workflow `ci.yml` runs lint, the test matrix, and a build job that smoke-tests both the installed wheel and sdist; it does not publish anywhere. `release.yml` runs on `v*` tags (or manually against TestPyPI) and publishes via PyPI trusted publishing using environments `pypi`/`testpypi`; the PyPI `dataset-doctor-cli` trusted publisher still needs to be configured once on PyPI.
- `LICENSE` is MIT, declared in `pyproject.toml` as a PEP 639 license expression, and shipped inside both the wheel and the sdist.
- Sample `test_dataset/image.png` is deliberately invalid while `real_image.png` is the valid image example. This demonstrates per-file failure capture.

## Suggested first files when continuing work

1. Read `README.md` for product goals, constraints, usage, and roadmap.
2. Read `commands/_audit.py` and `commands/analyze.py` for end-to-end control flow.
3. Read the relevant analyzer/check, then its tests, before changing measurement behavior.
4. Read `reports/model.py` and `reports/builder.py` before changing report facts or aggregates.
5. Run the narrowly relevant test file while iterating, then the full suite and Ruff when appropriate.
