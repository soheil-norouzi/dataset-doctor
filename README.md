# Dataset Doctor

[![CI](https://github.com/soheil-norouzi/dataset-doctor/actions/workflows/ci.yml/badge.svg)](https://github.com/soheil-norouzi/dataset-doctor/actions/workflows/ci.yml)
[![License: MIT](https://img.shields.io/badge/License-MIT-yellow.svg)](https://github.com/soheil-norouzi/dataset-doctor/blob/main/LICENSE)
[![Python 3.12+](https://img.shields.io/badge/python-3.12%2B-blue.svg)](https://www.python.org/downloads/)

**A command-line tool that tells you what is actually inside a dataset.**

Dataset Doctor walks a dataset directory, recognizes the file formats it finds, and reports what each
file contains in a form you can act on: structure, missing values, duplicates, pixel statistics,
array shapes, NaN counts - plus explicit notes when something looks off.

It is built for researchers and engineers who receive a dataset and need answers to questions such as:

- What is in this folder, and how much of it is there?
- Which files can I actually use for analysis or machine learning?
- Are there missing values or duplicate records I should know about?
- Is anything corrupted, empty or unreadable?

Nobody should have to write a throwaway script to answer these.

---

## Installation

Dataset Doctor is a Python package (Python 3.12+). It is distributed on PyPI as
**`dataset-doctor-cli`** - the name `dataset-doctor` on PyPI belongs to an unrelated project -
while the installed command is still `dataset-doctor`.

```bash
pip install dataset-doctor-cli
# or install it as an isolated command-line tool
uv tool install dataset-doctor-cli
# or run it without installing
uvx --from dataset-doctor-cli dataset-doctor --help
```

After installation:

```bash
dataset-doctor --help
```

From a checkout (also works before the first PyPI release or for development):

```bash
git clone https://github.com/soheil-norouzi/dataset-doctor.git
cd dataset-doctor
uv sync
uv run dataset-doctor --help
```

---

## Usage

```bash
dataset-doctor analyze <dataset-directory>
dataset-doctor document <dataset-directory>
dataset-doctor version
```

Options for `analyze`:

| Option | Description |
| --- | --- |
| `--sample-size N` | Inspect at most `N` rows/values per file (default `1000`, `0` = everything) |
| `--exclude GLOB` | Skip files matching a pattern; repeat for several patterns (see below) |
| `--profile NAME` | Threshold preset: `general`, `vision`, `tabular`, `neuroscience` (see [Domain profiles](#domain-profiles)) |
| `--config PATH` | TOML file overriding the quality thresholds, on top of any profile (see [Tuning thresholds](#tuning-thresholds)) |
| `--label-column NAME` | CSV column or JSON field holding class labels (see [Checking class balance](#checking-class-balance)) |
| `--format console\|json\|html\|pdf` | Report format: human readable output, machine readable JSON, a self-contained HTML page, or a printable PDF (PDF needs `--output`) |
| `--output PATH` | Write the report to a file instead of printing it |
| `--fail-on none\|warning\|critical` | Exit with status `1` when findings reach that severity (for CI) |

### Leaving files out

Real datasets arrive with files that are not data: `.DS_Store`, `__pycache__`, training checkpoints,
raw exports, temporary copies. `--exclude` drops them before analysis, and the report still states
how many files it removed and which pattern matched.

```bash
dataset-doctor analyze ./dataset -x '.DS_Store' -x '__pycache__' -x '*.tmp'
dataset-doctor analyze ./dataset --exclude 'raw/**'
```

Patterns are matched against the path **relative to the dataset root**, using `/`:

| Pattern | Removes |
| --- | --- |
| `*.tmp` | every `.tmp` file, at any depth |
| `__pycache__` | every `__pycache__` folder, at any depth |
| `raw/*.csv` | CSV files directly inside `raw/`, but not in `raw/2024/` |
| `raw/**` | everything below `raw/` |
| `**/*.bak` | every `.bak` file, at any depth |

- `*` stays inside one folder name; `**` crosses folders.
- A pattern without `/` is also tried against every file and folder name, which is why `__pycache__`
  works at any depth.
- Excluding a folder excludes everything below it.
- Matching is case-sensitive on every platform, so a report made on Linux reproduces on Windows.

A pattern that removes nothing is called out in the report rather than ignored: it usually means
the pattern is too narrow (`raw/*` does not reach `raw/2024/`) or misspelled.

Exclusion is never silent: the summary shows an `Excluded` row and the total number of files on
disk, and the JSON document carries `exclude_patterns`, `unmatched_patterns` and
`excluded_examples`.

### Example

```bash
uv run dataset-doctor analyze test_dataset
```

```text
╭────────────────────────────────────────╮
│ Dataset Doctor - data quality analysis │
╰───────────── test_dataset ─────────────╯
╭────────────┬────────────────╮
│ Location   │ test_dataset   │
│ Files      │ 5              │
│ Total size │ 711 Bytes      │
│ Analyzed   │ 4 of 5 file(s) │
│ Failed     │ 1              │
╰────────────┴────────────────╯
           Composition
╭───────────┬───────┬───────────╮
│ Extension │ Files │      Size │
├───────────┼───────┼───────────┤
│ .png      │     2 │ 302 Bytes │
│ .csv      │     1 │  55 Bytes │
│ .json     │     1 │  25 Bytes │
│ .jsonl    │     1 │ 329 Bytes │
╰───────────┴───────┴───────────╯
                                 Quality observations
╭──────────┬──────────┬────────────────────────────────────────────────────────────╮
│ Severity │ Category │ Observation                                                │
├──────────┼──────────┼────────────────────────────────────────────────────────────┤
│ info     │ metadata │ no LICENSE file found, so the terms for reusing this       │
│          │          │ dataset are unclear                                        │
│ info     │ metadata │ no README file found, so the dataset carries no written    │
│          │          │ description                                                │
╰──────────┴──────────┴────────────────────────────────────────────────────────────╯

data.csv (CSV) ─────────────────────────────────────────────────────────────────────
            Summary
╭────────────────┬────────────╮
│ Metric         │ Value      │
├────────────────┼────────────┤
│ Rows           │ 3          │
│ Columns        │ 3          │
│ Missing values │ 1 (11.11%) │
│ Duplicate rows │ 0 (0.0%)   │
│ Memory used    │ 345 Bytes  │
╰────────────────┴────────────╯
                                 Column analysis
╭────────┬─────────┬────────────┬────────┬────────────┬────────────────────────╮
│ Column │ Type    │ Missing    │ Unique │ Spread     │ Sample values          │
├────────┼─────────┼────────────┼────────┼────────────┼────────────────────────┤
│ name   │ str     │ 0 (0.0%)   │ 3      │ length 6-6 │ mouse1, mouse2, mouse3 │
│ age    │ float64 │ 1 (33.33%) │ 2      │ 20 .. 25   │ -                      │
│ score  │ float64 │ 0 (0.0%)   │ 3      │ 0.7 .. 0.9 │ -                      │
╰────────┴─────────┴────────────┴────────┴────────────┴────────────────────────╯
  warning column 'age' is 33.33% missing (1 of 3 cells)

… one section per file …

1 file(s) failed, 0 unsupported, 1 critical / 3 warning / 2 info observation(s)
```

### Machine readable output

```bash
uv run dataset-doctor analyze test_dataset --format json --output report.json
uv run dataset-doctor analyze test_dataset --format json | jq '.dataset'
```

---

## Supported formats

| Format | Extensions | What is reported |
| --- | --- | --- |
| Delimited text | `.csv`, `.tsv`, `.tab` | rows, columns, missing cells, duplicate rows, per-column type/spread/samples |
| JSON / JSON Lines | `.json`, `.jsonl`, `.ndjson` | record count, flattened field inventory, nesting depth, missing fields |
| Raster images | `.png`, `.jpg`, `.jpeg`, `.tif`, `.tiff`, `.bmp`, `.webp` | dimensions, mode, channels, per-channel min/max/mean/std/median, luminance, alpha, histograms |
| NumPy | `.npy`, `.npz` | shape, dtype, size, spread, percentiles, NaN/Infinity/zero counts, one section per array |

Anything else is listed as *unsupported* rather than guessed at.

---

## Reading the report honestly

- **Sampling is explicit.** Statistics computed from a sample are marked `(sampled)`, and the JSON
  export sets `truncated: true` next to `sample_size`. A sampled row count is never presented as the
  total.
- **Failures are reported, not hidden.** A file that cannot be parsed becomes an `error` entry and
  the scan continues, so one corrupt file cannot abort a whole dataset report.
- **Observations, not verdicts.** Dataset Doctor states what it measured ("40% of all cells are
  missing"). It does not claim a dataset is *good*, because that depends on the research question.
- **Statistics are dtype-correct.** A 16-bit intensity image is described with its real 0-65535
  range instead of being clipped to 8-bit, and NaN values never silently poison a mean.
- **Measurement and judgement are separate.** Analyzers report facts, checks apply thresholds. A fact
  is never suppressed by a threshold, and a threshold is never hidden inside a parser.

---

## Quality observations

Analysis answers *what is in the dataset*; the quality engine answers *which of those measurements
deserve attention*. It is a separate layer on purpose: the same measurement can be expected in one
field and alarming in another, so thresholds live outside the analyzers and can be changed without
touching a parser. Every finding carries the numbers behind it.

| Check | Looks at | Example observation |
| --- | --- | --- |
| `coverage` | the dataset as a whole | "only 3 of 5,000 files (0.06%) could be analyzed, so this report covers part of the dataset" |
| `file_integrity` | every file | "file is empty (0 bytes)", "could not be analyzed: UnidentifiedImageError: …", "12 file(s) with extension .zip are not supported yet" |
| `missing_values` | CSV columns, JSON fields, NumPy arrays | "column 'age' is 18.0% missing (45 of 250 cells)" |
| `duplicates` | rows of a tabular file | "230 duplicate rows (12.5% of the analyzed rows)" |
| `class_balance` | the column named by `--label-column` | "label column 'diagnosis' holds 2 classes among 100 labels: 'healthy' 90 (90.0%), 'disease' 10 (10.0%)" |
| `image_consistency` | image geometry, per file and across files | "image dimensions are inconsistent: 9 of 10 images are 224x224, 1 uses another size" |
| `metadata` | documentation and metadata files | "no README file found, so the dataset carries no written description" |

Every observation has three parts: a **severity** (`info` = context, `warning` = look before you use
it, `critical` = probably unusable as it stands), a **category** (the theme of the observation), and
**evidence** - the numbers behind the sentence, included in the JSON report so a claim can be
checked instead of trusted.

### What Dataset Doctor will not do

- **No quality score.** There is no "87/100" here. What makes a dataset good depends on the research
  question, which the tool cannot see.
- **No automatic fixes.** Nothing is dropped, imputed or rewritten: this is a report, not a pipeline.
- **No guessing.** Every sentence is generated from a number an analyzer measured.

### Thresholds

Thresholds live in one place - `QualityThresholds` in `dataset_doctor/quality/config.py` - and every
finding records the threshold that triggered it in its evidence.

| Threshold | Default | Meaning |
| --- | --- | --- |
| `missing_pct_warning` / `missing_pct_critical` | `10.0` / `50.0` | share of a column, field or array that is empty |
| `max_missing_columns` | `5` | columns named individually before the rest are summarised |
| `duplicate_pct_warning` / `duplicate_pct_critical` | `5.0` / `20.0` | share of duplicated rows |
| `class_balance_pct_warning` / `class_balance_pct_critical` | `80.0` / `95.0` | share of labels held by the largest class, when a label column is named |
| `min_image_pixels` | `16` | images smaller than this look like icons rather than data |
| `image_dominant_share` | `0.9` | share that has to agree before one size is called dominant |
| `documentation_min_files` | `10` | below this, missing documentation is `info` rather than a warning |
| `min_analyzable_share` / `coverage_min_files` | `0.5` / `10` | when low coverage is worth reporting at all |
| `max_named_files` | `10` | files named individually in a finding before the rest are counted |

Findings are bounded by design: five thousand empty files produce eleven lines, not five thousand.

### Domain profiles

The defaults suit a general dataset. A domain profile is a named starting set of thresholds for a
common kind of dataset; it changes no measurements and adds no domain-specific checks.

```bash
dataset-doctor analyze dataset/ --profile vision
dataset-doctor analyze dataset/ --profile tabular --config thresholds.toml
```

| Profile | Overrides | Starting point for |
| --- | --- | --- |
| `general` | none | any dataset; the tool defaults |
| `vision` | `min_image_pixels=32`, `image_dominant_share=0.95`, `min_analyzable_share=0.8` | image collections where tiny images, mixed sizes and unreadable files are likely preprocessing problems |
| `tabular` | `missing_pct_warning=5`, `missing_pct_critical=30`, `duplicate_pct_warning=1`, `duplicate_pct_critical=5`, `min_analyzable_share=0.8` | CSV/JSON tables where missing cells, repeated rows and unreadable files matter sooner |
| `neuroscience` | `missing_pct_warning=5`, `missing_pct_critical=25`, `duplicate_pct_warning=1`, `duplicate_pct_critical=5`, `documentation_min_files=3`, `coverage_min_files=3`, `min_analyzable_share=0.8` | research studies where structured documentation is expected earlier and missing or repeated records deserve a closer look |

- Precedence is **defaults < profile < `--config`**: a config file overrides only the keys it lists,
  and the profile's values survive for keys the file does not mention.
- Unknown profile names are rejected before scanning, with the available profiles listed.
- Profiles are starting points, not domain verdicts: any value can be overridden with `--config`,
  and the report records the profile and every effective threshold.
- They tune existing threshold checks only. `neuroscience` is not a BIDS validator; profiles add no
  analyzers, checks or metadata magic.

### Tuning thresholds

The defaults and profiles are judgements, not laws. `--config` reads a TOML file whose `[thresholds]`
table overrides any subset of the values above; keys you leave out keep their current value (the
default, or the chosen profile's).

```toml
# thresholds.toml
[thresholds]
missing_pct_warning = 5      # this study tolerates less missingness
missing_pct_critical = 30
duplicate_pct_warning = 1
min_analyzable_share = 0.8
```

```bash
dataset-doctor analyze dataset/ --config thresholds.toml
```

- Key names are the threshold names in the table above, unchanged.
- **Units follow the name:** `*_pct_*` fields are percentages (`0`-`100`), `*_share` fields are
  shares (`0`-`1`), and the rest are whole numbers. A wrong unit is rejected, not reinterpreted.
- `warning` may not exceed `critical`, and every value is range-checked; the run stops with a
  one-line error before the dataset is scanned.
- **Unknown sections and keys are rejected**, with the list of valid keys. A typo must not leave a
  threshold at its default while you believe otherwise.
- The report records what it used: the console header shows `thresholds: defaults`,
  `thresholds: configs/thresholds.toml`, `thresholds: profile vision`, or
  `thresholds: profile vision + configs/thresholds.toml`; JSON carries `thresholds.profile`,
  `thresholds.source` and every effective value, so an archived report stays interpretable after
  the config file is gone. Markdown cards name the profile and thresholds in their scope section.

### Checking class balance

A dataset can be complete, clean and still impossible to evaluate if one class holds almost every
example. Name the label column and Dataset Doctor reports the distribution of every analyzed file
that contains it:

```bash
dataset-doctor analyze dataset/ --label-column diagnosis
```

```text
warning  class_balance  label column 'diagnosis' holds 2 classes among 100 labels:
                        'healthy' 90 (90.0%), 'disease' 10 (10.0%)        labels.csv
```

- The metric is the **share held by the largest class**. With two classes, 50% is balanced and 80%
  is a 4:1 split. The default warning/critical lines are `80%` / `95%`; change them with
  `--config` like any other threshold.
- The check is **per file**, because two tabular files are two tables. A features file without the
  label column is ignored; a `labels.csv` next to it is assessed normally.
- It applies to **CSV and JSON/JSONL** (column and field names respectively). NumPy arrays and
  images have no label column to read.
- A balanced column is still reported as `info`, so the check visibly ran. The full class counts are
  in the finding evidence; the sentence names at most four classes and summarises larger sets.
- Exact class counts are kept for columns with up to **50 distinct scalar values**. A free-text or
  identifier column is reported as not assessable rather than guessed at.
- A misspelled column name is a **warning**, with the available column names listed: a typo must not
  turn the check into a silent no-op.
- The finding states the split; it does not call it good or bad. A 90/10 prevalence can be the point
  of a study, so the threshold is a line you set, not a verdict.

### Generating a dataset card

A dataset needs documentation next to it: what it contains, what the columns mean, and what a reader
should know before using it. `document` writes a Markdown card from the same measurements as the
audit:

```bash
dataset-doctor document dataset/ --output DATASET_CARD.md
```

```text
# mouse-study

> This card was generated by Dataset Doctor v0.1.0 from one audit run. ...

## Overview

| Field | Value |
| --- | --- |
| Files | 5 (3 analyzed, 1 failed, 1 unsupported) |
| Highest severity | warning (0 critical, 2 warning, 2 info) |

**Coverage:** 3 of 5 files could be analyzed (60.0%). 1 file could not be read and
1 file had a type no analyzer supports; this card describes only the 3 files that
could be measured.

## Variables

### `data.csv`

3 rows, 3 columns. 1 value is missing (11.11%).

| Column | Type | Present | Missing | Unique | Range / examples |
| --- | --- | --- | --- | --- | --- |
| age | float64 | 2 | 1 (33.33%) | 2 | 20.0 – 25.0 |
```

The card contains:

- an overview with file counts, size, composition and how much of the folder could actually be
  analyzed;
- a file inventory, one section per tabular file with its columns/fields, and compact tables for
  NumPy arrays and images;
- every quality observation with its evidence, and the rule-based next steps;
- the scope: `--exclude` patterns, matched and unmatched, the quality profile and effective
  thresholds (with the full table when a profile or a `--config` file set them).

Options for `document`:

| Option | Description |
| --- | --- |
| `--output PATH` / `-o` | Write the card to this Markdown file; without it the card is printed |
| `--force` | Allow overwriting an existing `--output` file |
| `--title TEXT` | Card heading; defaults to the dataset folder name |
| `--exclude GLOB` | Leave files out, exactly as in `analyze` |
| `--profile NAME` | Apply the same threshold preset as `analyze` |
| `--config PATH` | Apply the same quality threshold overrides as `analyze`, after the profile |
| `--label-column NAME` | Include the class-balance observations for this label column |
| `--sample-size N` | Analyze at most `N` rows/values per file |

The output is a **starting point**, not an authoritative description: it restates measurements and
observations, so it cannot explain the research question, units or provenance that only the dataset's
authors know. Review and edit it before publishing. Generation is safe by default - it prints to
stdout, and refuses to overwrite an existing file unless `--force` is given, so a hand-written
`README.md` cannot be replaced by accident.

### Using it as a CI gate

```bash
uv run dataset-doctor analyze dataset/ --fail-on critical    # exit 1 when something is critical
uv run dataset-doctor analyze dataset/ --format json | jq '.quality.counts'
```

The JSON document's fields, guarantees and additive compatibility policy are documented in
[docs/report-schema.md](docs/report-schema.md).

---

## Architecture

```text
CLI (cli.py)                 entry point, wires the commands up
  |
Commands (commands/)         orchestration: scan -> analyze -> report
  |
Scanner (scanner/)           filesystem discovery -> FileInfo / DatasetInfo
  |
Analyzers (analyzers/)       one module per format, selected by file extension
  |
Quality (quality/)           checks turn measurements into findings
  |
Models (models/)             FileInfo, DatasetInfo, AnalysisResult, QualityFinding
  |
Reports (reports/)           builder -> DatasetReport, rendered as console / JSON / HTML / PDF / Markdown
```

Rules that keep it maintainable:

1. Every layer only talks to the layer below it.
2. Analyzers measure, checks judge: an analyzer never applies a threshold, a check never opens a file.
3. Analyzers return an `AnalysisResult` - they never print and never raise for bad input.
4. A check that raises becomes a `critical` finding naming itself, so a bug cannot hide findings.
5. Reports only format; they compute nothing.
6. Adding a format is one analyzer module plus one registry entry; adding a check is one module plus
   one line in `quality/checks/__init__.py`.

```text
src/dataset_doctor/
├── cli.py
├── commands/        _audit.py (shared pipeline), analyze.py, document.py
├── analyzers/       __init__.py (registry + dispatcher), csv.py, json.py, image.py, numpy.py
├── quality/         engine.py, base.py, config.py, profiles.py,
│                    checks/{_helpers,class_balance,coverage,files,missing_values,duplicates,consistency,metadata}.py
├── models/          file.py, dataset.py, analysis.py, quality.py
├── scanner/         filesystem.py, excludes.py
└── reports/         builder.py, model.py, recommendations.py,
                     console.py, json.py, html.py, pdf.py, markdown.py
```

---

## Development

```bash
uv sync                 # install dependencies, including dev tools
uv run pytest           # run the test suite
uv run ruff check .     # lint
uv run ruff format .    # format
```

Tests build their own CSV/JSON/PNG/NumPy files in `tmp_path`, so they never depend on the sample
data that happens to sit in `test_dataset/`.

`test_dataset/` is the hand-made demo dataset. It deliberately contains a file that is not a real
image (`image.png`), so that error handling is visible end to end.

### Releasing

1. Update `CHANGELOG.md` and the version in `pyproject.toml` (the package's `__version__` is checked
   against it by tests).
2. Tag the commit as `vX.Y.Z` and push the tag. `.github/workflows/release.yml` verifies that the
   tag matches the package version, runs tests, checks the build with `twine`, smoke-tests both the
   wheel and the sdist in clean environments, and publishes through PyPI trusted publishing.
3. One-time PyPI setup: add a trusted publisher for distribution `dataset-doctor-cli` on this
   repository with workflow `release.yml` and environment `pypi` (and one for TestPyPI using
   environment `testpypi` if you want dry runs). No API token is stored.
4. Before tagging, the workflow can be run manually with `workflow_dispatch` against **TestPyPI**
   as a dry run. The built artifacts are also uploaded to the workflow run.

---

## Status and limitations

Working today: scanning, four analyzers, seven quality checks, console reporting, JSON export with
quality findings, self-contained HTML reports, printable PDF reports rendered from that HTML
(`--format pdf --output report.pdf`), generated Markdown dataset cards (`document`), a CI gate
(`--fail-on`), `--exclude` scope control, `--profile` domain presets, `--config` threshold overrides,
`--label-column` class balance, a documented JSON report contract, and a linted, tested code base
with a tag-driven trusted-publishing release workflow.

Not implemented yet:

- More formats (Parquet, HDF5, NIfTI, EDF) - each one is a small addition thanks to the registry.
- Duplicate *files* by content. Finding them needs a byte-level pass over the dataset, and a cheap
  hash (size + first kilobyte) would produce false "duplicate" claims - which this tool refuses to
  make. It needs a streaming pass with a size budget, not a shortcut.
- The first PyPI upload has not happened yet. Release artifacts are prepared under the distribution
  name `dataset-doctor-cli` (the PyPI name `dataset-doctor` belongs to an unrelated project).

---

## Roadmap

| Milestone | Focus |
| --- | --- |
| 4 | Analyzers, JSON report, tests, linting - done |
| 5 | Dataset quality engine: integrity, missing values, duplicates, image consistency, metadata, coverage - done |
| 6 | Reporting: report model + builder, console, JSON, HTML, PDF - done |
| 7 | Content-level duplicate files, more formats; configurable thresholds, domain profiles, label/class balance and generated dataset cards - done |
| 8+ | An optional explanation layer on top of the measured facts |

The engine stays deterministic and local-first on purpose: any future language-model layer will only
explain numbers this tool measured.

---

## License

Released under the [MIT License](LICENSE). You may use, modify and redistribute the code, including
commercially, provided the copyright notice and permission notice are kept.

