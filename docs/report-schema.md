# JSON report contract

`dataset-doctor analyze --format json` writes one JSON document describing a
single run. `--format json` is meant for scripts and CI; console, HTML, PDF and
Markdown outputs are rendered from the same report model.

The top-level `report_version` is currently `1`. Within one report version,
keys are only ever **added**, never renamed or given a different meaning. The
tool version is reported separately in `tool_version`.

## Root object

| Key | Type | Meaning |
| --- | --- | --- |
| `tool` | string | Always `"dataset-doctor"`. |
| `tool_version` | string | Dataset Doctor version that produced the report. |
| `report_version` | integer | Contract version (`1`). |
| `generated_at` | string | ISO 8601 local timestamp with offset. |
| `dataset` | object | Scope and inventory of the scanned folder. |
| `thresholds` | object | Profile/config provenance and every effective threshold value. |
| `quality` | object | Counts, highest severity, and ordered findings. |
| `statistics` | object | Derived aggregates for quick consumption. |
| `recommendations` | array | Rule-based next steps derived from findings. |
| `files` | array | Per-file measurements and findings, in scan order. |

## `dataset`

| Key | Type | Meaning |
| --- | --- | --- |
| `name` | string | Display name (the dataset folder's name). |
| `path` | string | Scanned path as provided to the CLI. |
| `files` | integer | Files included in the report after exclusions. |
| `size_bytes` | integer | Total bytes of the included files. |
| `analyzed` | integer | Files with a successful analyzer result. |
| `failed` | integer | Files an analyzer tried to read and could not. |
| `unsupported` | integer | Files no analyzer understands. |
| `excluded` | integer | Files removed by `--exclude` patterns. |
| `files_on_disk` | integer | `files + excluded`. |
| `exclude_patterns` | array of strings | Patterns passed with `--exclude`. |
| `unmatched_patterns` | array of strings | Patterns that matched no file. |
| `excluded_examples` | array | Up to five removed paths: `{"path": ..., "pattern": ...}`. |
| `extensions` | object | Map of extension (or `"(none)"`) to `{"files": int, "size_bytes": int}`. |

`analyzed + failed + unsupported == files`, and `files + excluded == files_on_disk`.

## `thresholds`

| Key | Type | Meaning |
| --- | --- | --- |
| `profile` | string or null | Explicit `--profile` name, or `null` when none was requested. |
| `source` | string or null | `--config` path, or `null` when no config file was used. |
| `values` | object | Every effective threshold name and value. |

`values` is complete even when only one override was supplied: an archived
report remains interpretable without the profile definition or config file.
Precedence is defaults, then profile, then config file.

## `quality`

| Key | Type | Meaning |
| --- | --- | --- |
| `counts` | object | Findings per severity: `critical`, `warning`, `info` (zero-filled). |
| `highest_severity` | string or null | Most urgent severity present, or `null`. |
| `findings` | array | Findings, most urgent first. |

Each finding has:

| Key | Type | Meaning |
| --- | --- | --- |
| `category` | string | Theme, e.g. `integrity`, `missing_data`, `duplicates`, `class_balance`, `metadata`, `coverage`. |
| `severity` | string | `critical`, `warning`, or `info`. |
| `message` | string | Human-readable observation. |
| `check` | string | Check that produced the finding. |
| `path` | string or null | File the finding is about, or `null` for dataset-level findings. |
| `evidence` | object | Structured measurements behind the finding, including thresholds. |

`quality.findings` is the complete list. `files[].findings` repeats the subset
about that file for convenience; scripts should prefer `quality.findings` when
they want every observation exactly once.

## `statistics`

| Key | Type | Meaning |
| --- | --- | --- |
| `analyzed_share_pct` | number | Percentage of included files that were analyzed. |
| `format_count` | integer | Number of distinct extensions present. |
| `category_counts` | object | Finding count per category. |
| `largest_files` | array | Up to five entries, largest first: `{"path": ..., "size_bytes": ...}`. |

## `recommendations`

Each entry is derived by fixed rules from findings, never inferred:

| Key | Type | Meaning |
| --- | --- | --- |
| `action` | string | Short next step. |
| `rationale` | string | Why the action follows from the findings. |
| `severity` | string | Most urgent severity covered by this recommendation. |
| `check` | string | Check whose findings triggered it. |
| `affected` | integer | Number of findings it covers. |
| `examples` | array of strings | Up to three affected paths. |

## `files`

Each entry has `path`, `name`, `extension`, `size_bytes`, `analysis`, and
`findings`. `analysis` is `null` when no analyzer supports the file type;
otherwise it contains `file_type`, `ok`, `error` (null on success), `warnings`
(sampling/parse notes), and `details` whose shape is analyzer-specific:

- CSV/TSV/TAB: row/column counts, missing and duplicate statistics, memory,
  and `column_stats`.
- JSON/JSON Lines: records, field count, missing/nesting statistics, and
  `field_stats`.
- Image: dimensions, mode, format, channel/luminance/alpha statistics.
- NumPy: array shapes, dtypes, sizes, sampling status, statistics and special
  value counts.

`details` is additive within a report version; consumers should ignore keys
they do not use. Files that failed carry `analysis.ok == false` and an error
message rather than aborting the run.

## Compatibility policy

- Bump `report_version` only for a breaking change (removing or renaming a key,
  or changing its meaning). Additive keys leave it unchanged.
- Bump the tool version according to Semantic Versioning; changelog in
  `CHANGELOG.md`.
- Exit codes are stable: `0` for a produced report that did not trip
  `--fail-on`, `1` for user/configuration errors or a tripped severity gate.
