# Dataset Doctor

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

Dataset Doctor is a Python package (Python 3.12+) managed with [uv](https://docs.astral.sh/uv/).

```bash
git clone https://github.com/soheil-norouzi/dataset-doctor.git
cd dataset-doctor
uv sync
```

Run it without installing anything globally:

```bash
uv run dataset-doctor --help
```

---

## Usage

```bash
dataset-doctor analyze <dataset-directory>
dataset-doctor version
```

Options for `analyze`:

| Option | Description |
| --- | --- |
| `--sample-size N` | Inspect at most `N` rows/values per file (default `1000`, `0` = everything) |
| `--format console\|json` | Report format: human readable output, or machine readable JSON |
| `--output PATH` | Write the report to a file instead of printing it |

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

data.csv (CSV) ─────────────────────────────────────────────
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

Observations ───────────────────────────────────────────────
failed  image.png: UnidentifiedImageError: cannot identify image file '...

1 file(s) failed, 0 observation(s) raised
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
Models (models/)             FileInfo, DatasetInfo, AnalysisResult
  |
Reports (reports/)           console (Rich) and JSON rendering
```

Rules that keep it maintainable:

1. Every layer only talks to the layer below it.
2. Analyzers return an `AnalysisResult` - they never print and never raise for bad input.
3. Reports only format; they compute nothing.
4. Adding a format means adding one analyzer module and one registry entry.

```text
src/dataset_doctor/
├── cli.py
├── commands/analyze.py
├── analyzers/       __init__.py (registry + dispatcher), csv.py, json.py, image.py, numpy.py
├── models/          file.py, dataset.py, analysis.py
├── scanner/filesystem.py
└── reports/         console.py, json.py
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

---

## Status and limitations

Working today: scanning, four analyzers, console reporting, JSON export, linted and tested code.

Not implemented yet:

- More formats (Parquet, HDF5, NIfTI, EDF) - each one is a small addition thanks to the registry.
- Cross-file checks (resolution consistency, duplicate images, class balance, train/test leakage).
- HTML and PDF reports.
- Domain profiles (`--type neuroscience`) so that checks can adapt to a field.
- Continuous integration and a published package on PyPI.

---

## Roadmap

| Milestone | Focus |
| --- | --- |
| 5 | Dataset quality engine: cross-file checks, corrupt-file inventory, class balance, metadata validation |
| 6 | Reporting: HTML report, export formats, charts |
| 7+ | An optional explanation layer on top of the measured facts, plus dataset documentation generation |

The engine stays deterministic and local-first on purpose: any future language-model layer will only
explain numbers this tool measured.

---

## License

No license has been chosen yet. Until one is added, all rights are reserved.

