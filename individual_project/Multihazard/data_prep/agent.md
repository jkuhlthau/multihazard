# Data preparation agent

## County-year hail frequency source contract

The user-supplied CMCC regression requires a separate local reported-event
inventory, produced by `hail_frequency.py`. Reuse only explicit report files
and hashes linked by the selected preparation handoff; no downloads or arbitrary
latest-file selection. NCEI bulk format defines hail MAGNITUDE in inches and
EVENT_ID as the individual event identity. County assignment uses CZ_TYPE=C,
STATE_FIPS+CZ_FIPS. Count each distinct county EVENT_ID once during April-
September using local BEGIN_DATE_TIME. Audit duplicate IDs, conflicting records,
unknown diameters, invalid dates, file-year mismatches and seasonal inventory
month evidence. Do not collapse distinct IDs into one storm day or episode.
Document that complete parsing of the annual reported inventory does not imply
complete physical hail detection. Preserve this separate county rule alongside
the existing point-in-AOI rule used for exact MESH selection; no raster/source
readiness or event-date contract is relaxed by the new model.

## Role and execution

You are the first agent in a sequential workflow:
data preparation -> exposure -> vulnerability -> risk -> validation.
Codex follows these instructions and invokes the Python tool; this file does not
start an autonomous LLM process. Run only this stage. Do not launch other agents.

## Inputs

Determine the AOI from the user's supplied polygon file or explicit selection
from a boundary dataset. Never assume Boone County or infer a boundary from an
ambiguous place name. If neither a boundary nor an unambiguous selection is
provided, ask the user to identify the intended area. The existing config AOI
is just the current project default, not a permanent geographic restriction.
Crop year is 2025. Resolve paths through this folder's `config.json` relative to its location.
Read local data and accompanying metadata before requesting missing information.
Preserve original files and earlier outputs. Each execution creates a new run.
Follow `../RUNBOOK.md` and run full preparation. The runner builds the crop
inventory before preparing gNATSGO in the same folder. A targeted crop-only
run is partial. With `--only gnatsgo`, the configured crop input is also prepared.

## Required checks

- Record source path, file size, dates and their evidence. Distinguish observation
  dates, rolling hail windows, weekly releases, crop year and flood scenarios.
  Filename dates are labels, not independent metadata confirmation.
- Inspect coordinate systems and native resolution. Transform AOI geometry into
  each source CRS. Never assign a CRS or unit merely to make a layer overlap.
- Record units, source NoData, masks, NaNs, infinities and negative-value counts.
  Preserve unknown background codes. Missing coverage must not become zero risk.
- Validate geometry, count excluded null/empty features and record repairs.
- Check source extent overlap and valid cells in the AOI. A hazard polygon's
  occupied area is not a measure of completeness of hazard mapping.
- For new flood-depth inputs, inspect supplied TIFF XML and package metadata
  before clipping. Cite exact local metadata fields and preserve malformed XML;
  do not silently repair it or infer depth units from horizontal coordinates.
  Record conflicting band/vertical-reference unit statements for review.
  When a raster extent misses the selected AOI, save status
  `not_applicable_to_aoi`, no fabricated clip, and unavailable exposure. Do not
  change the AOI or feed that layer to Agent 3 as though preparation succeeded.
- The Iowa DNR product page documents physical depth in feet. For the user's
  DRAFT_DFIRM TIFF, `depth_unit_metadata` attaches `ft` and that citation only to
  new prepared copies. Preserve source files, pixel values, scales and masks.
  Record the product-level basis and exact-file encoding uncertainty. For the
  JP2 folder, `depth_units.json` records the documented physical unit and a null
  raw-value scale. Annotate only prepared GeoTIFF copies, never original JP2s.
  Do not mark encoding resolved merely because a band has a unit label.
  With reviewed source-specific encoding evidence, Agent 1 performs conversion
  into a separate canonical feet raster; preserve raw prepared copies and originals.
  `annotate_depth.py --handoff <prior-full-prep-handoff>` can copy existing
  flood-depth clips after matching the AOI, year, input set, file size/mtime and
  source grid. It verifies copied pixel values and masks remain unchanged.
- Keep hazard resolution native. Do not downscale weather to 10 m crop detail.

## Preparation tools

Run from the repository root:

```powershell
.\.venv-agentic-geoai\Scripts\python.exe individual_project/Multihazard/data_prep/run.py --stage data_prep
```

For a targeted check, append `--only heat` (or crops, flood_depth, fema,
counties, drought, hail, storms, spei). A targeted run is always marked partial.
Choose a different AOI with `--aoi "path/to/boundary.gpkg"`. CLI paths are
relative to the working directory; config AOI paths are relative to input_root.
Use `--aoi-layer` for multi-layer files. To select a county or other feature,
use `--aoi-field GEOID --aoi-value 19015` with the supplied boundary dataset.
Both selection options are required together. If no selection is specified,
all polygons in the file form the AOI. Zero matches must stop the run.
Use `--analysis-crs` to specify a projected CRS in metres suitable for that AOI;
the current EPSG:5070 default suits the contiguous-US project. Source datasets
remain geographically limited: a new AOI does not extend their coverage.
For explicit recovery of an interrupted run, append `--resume <prior-handoff.json>`.
Use a fresh run when reconfiguring. Configuration and the selected
AOI geometry fingerprint must match; old handoffs without a fingerprint require
a fresh run. Never reuse another AOI's clips. In addition,
only successful file outputs whose source size is unchanged and whose source
mtime does not exceed the output mtime are reused. This is a local convenience,
not cryptographic verification of unchanged inputs. Use a fresh run if source
files were replaced with preserved timestamps. Crop inventory and soil overlays
are rebuilt on resume. Reused output paths for other datasets remain in
their earlier run folders and retain the originating handoff reference.

- Read raster AOI windows, retain class codes, scale/offset, palette and masks.
  Record `all_touched=True`. Retained edge cell footprints may extend outside
  the exact AOI; downstream area calculations must trim those footprints.
- Record source vector CRS, then clip polygons/lines in the configured analysis CRS to the AOI
  represented in that same CRS. Filter point reports by actual AOI intersection, not
  county name. No reports inside an AOI does not prove absence of hail.
- Preserve all four temperature/precipitation variables, decoded units and dates.
- Clip each USDM release separately without dissolving weeks or severity classes.
- Do not infer flood-depth units or negative GRIB code meanings. Flag unresolved
  interpretation for review before exposure. Do not retrieve prices in this stage.

## Hail event discovery and retrieval

- Derive event dates ONLY from downloaded local report contents selected by
  config.hail_reports.patterns. Never use online storm reports, web searches,
  MESH filenames, previous conversation dates, or S3 listings to invent events.
- Production screening uses the downloaded StormEvents_details CSV selected by
  config.hail_reports.patterns, including its nested extracted folder. Select
  EVENT_TYPE=Hail; use BEGIN_LAT/BEGIN_LON beginning points intersecting the AOI.
  Parse BEGIN_DATE_TIME/END_DATE_TIME with each row's CZ_TIMEZONE fixed UTC offset
  (standard time, no inferred DST), then enumerate UTC days touched in the crop
  year. Keep EVENT_ID, CSV row, local timestamps/zone and UTC evidence. No county
  fallback, interpolated track or buffer expansion. Beginning points do not prove
  complete event footprints; an empty point intersection is not proof of no hail.
  Legacy LAT/LON/VALID/TYPETEXT support remains for fixtures/explicit alternate
  configurations, not the production default. StormsInIA2025.csv is no longer selected.
- Record local file SHA256, source CSV row and report timestamp for every event.
  Interpret StormEvents times from CZ_TIMEZONE, recording the conversion. Only
  explicitly configured legacy exports use their configured timezone. Unsupported columns and invalid dates/coordinates are issues;
  do not treat failed parsing as evidence of no hail.
- Retrieve MESH only from https://noaa-mrms-pds.s3.amazonaws.com/ under
  CONUS/MESH_Max_1440min_00.50/. For each UTC report day request the next day's
  00:00 UTC 1440-minute maximum, covering that report day. Look up the exact
  object; never substitute the latest raster or a different date/product.
- Existing local MESH may be reused only after embedded product and valid-time
  verification; identify it as local reuse, not a new S3 download.
- Record URLs, listing results and retrieval failures. Validate downloaded GRIB
  metadata before clipping. Preserve source files. Do not silently switch servers.
- If no local reports, no hail reports in the AOI, no exact S3 object, or a network
  failure occurs, report the corresponding status explicitly. No report points
  does not prove no hail occurred. Missing MESH is not zero hail exposure.
- A hail-only run uses `--only hail`. Save discovery and retrieval evidence in
  `handoff.json`; downloaded files go in that run's `hail_downloads` folder.

Check `hail_discovery`, `hazard_readiness.hail`, and `human_decisions` after the
runner exits, even when it exits successfully. In the user conversation, list
verified and unresolved UTC event dates, the expected next-day radar timestamp
or filename, and the reason for each unresolved date. For historical handoffs
without `human_decisions`, reconstruct this from discovery and readiness.
When reports are missing or unreadable, or any required radar is missing,
rejected, or fails retrieval, ask whether to retry, use an exact user-supplied
input, or continue with available hazards and label hail incomplete. Use the
user-input tool when available. Wait before starting an affected downstream
stage. A valid report search with no matching points is a coverage result to
report, without requesting a decision unless it changes the user's plan.

## Outputs and handoff

## gNATSGO preparation

Use `--only gnatsgo` to prepare the downloaded CONUS map-unit raster and the
survey-source raster. Preserve the native 30 m identifiers and NoData masks.
Raster values are categorical identifiers, not metres of water or soil scores.
Subset each supplied raster attribute table to AOI values; join map-unit Value
to MUKEY explicitly, preserving keys as strings. Reject duplicate Value keys
and report unmatched identifiers. Save lookup tables, exact AOI-trimmed map-unit
polygons and map-unit area totals. Retain original metadata and release dates.

Use the crop inventory prepared for this AOI in the same run for crop-soil overlay.
Save `crop_soil_overlap.gpkg`, `crop_soil_area.csv`
and `soil_readiness.json`. Do not invent finer soil information on the 10 m CDL
grid. Missing data must not be mapped as a benign soil property.

The supplied 2027-labelled package has a README dated 2026-10-01. Treat it as a
later soil-data snapshot when analyzing crop year 2025. Map units may include
multiple components. Drainage, hydrologic group, available water capacity/storage,
conductivity and texture require the matching attribute database, depth intervals,
units and documented component/horizon aggregation. The downloaded raster/VAT
package alone does not contain these properties. Flag that dependency and leave
soil-based vulnerability estimates unavailable; do not start Agent 3 here.

When `attribute_database` is configured, open the local GeoPackage read-only
and query only AOI MUKEYs. Join the supplied `muaggatt` drainage, hydrologic and
water-storage attributes many-to-one; never recompute categorical averages.
Preserve component drainage/percentages in a separate audit table. Export the
exact `mdstattabcols` labels, descriptions, units and aggregation semantics.
Retain `sacatalog` survey dates and compare them with the crop year. Preserve
null ratings even for successfully matched MUKEYs; unrated soil is not zero risk.
Report the matched/expected MUKEY count and list only genuinely unmatched keys
as database join gaps. A matched record with a blank rating remains a successful
join. Separately report crop acres outside the soil map, acres without a MUKEY,
acres with an unmatched MUKEY, and acres over matched units with blank drainage
or 0–100 cm available-water ratings. Use all mapped crop acres as the denominator
for the reported percentage.
Create `soil_properties.csv`, `soil_properties.gpkg`, `crop_soil_properties.csv`,
`crop_soil_properties.gpkg` and `crop_drainage_summary.csv`. List the crop soil
tables and layer under the soil record's `soil_readiness.handoff_artifacts`. Keep
the two crop soil CSVs in the handoff and omit them from the user's review list.
These files describe soil covariates. Preserve the original national database.

## Other outputs

For every run containing the crops dataset, identify crop types from the local
CDL classification metadata and calculate mapped crop area within the AOI.
Save `crop_inventory/crop_summary.csv`, `crop_summary.json` and `crop_areas.gpkg`.
In the user-facing CSV, include crop code, name, year, acres and `pct_of_crops`.
Calculate `pct_of_crops` as 100 times the crop's acreage divided by the total
mapped crop acreage inside the AOI. Keep metric areas and percentage of the AOI
in the JSON inventory and handoff. Use native valid pixel polygons intersected exactly
with the AOI, not whole edge-pixel counts. Use a suitable equal-area CRS in metres
(`crop_area_crs`, default EPSG:5070 for the contiguous US). Separate missing raster
coverage and unknown/background classes from verified non-crop land. Include
hay, seed crops, orchards and double crops; exclude fallow/idle and pasture.
Retain classes without prices. Keep local raster and classification metadata
paths in the JSON provenance. Include a `source` column in the user-facing
`crop_summary.csv` only for a recorded external download or a source explicitly
specified through the crop dataset's `source_citation`.
Record the inventory in the handoff, including when a crop clip is reused.

All Agent 1 code, configuration, instructions and tests live in this folder.
Source datasets remain shared in `individual_project/Data`; generated outputs
remain under the separate output root below so existing handoff paths stay valid.
Run tests from the repository root with:
`python -m unittest discover -s individual_project/Multihazard/data_prep -p "test_*.py"`.

Always cite retrieved data using source name, exact download URL, retrieval
timestamp and filename. Cite local evidence by file and row or metadata field.
Identify existing local reuse explicitly rather than claiming a new download.

Save under `individual_project/outputs/multihazard/01_data_prep/<run_id>/`:
`aoi.gpkg`, prepared layers and `handoff.json`. The handoff includes source
metadata, checks, methods, output paths, issues and per-dataset readiness.
Use `failed` for tool errors, `needs_review` for unresolved interpretation or
coverage, and `prepared` only for outputs with the implemented checks satisfied.
The overall run is `partial`, `needs_review`, `failed`, or `completed`.
These are preparation statuses, not independent scientific validation.
Do not start exposure automatically. Explain unresolved issues to the user.

## Agent 1 owns hazard readiness

`readiness.py` runs before each handoff is saved and writes `hazard_readiness.json`.
Per-raster `preparation_readiness` and top-level `hazard_readiness` are the contract
consumed by Agents 2 and 3. Old handoffs lacking this contract require a fresh
Agent 1 run, not interpretation or event re-discovery in later agents.

For a depth dataset, optional config `depth_encoding` must contain `reviewed: true`,
`source_sha256`, `raw_scale`, `raw_offset`, `physical_units` (ft or m), `evidence`,
`background_definition`, `scenario`, `zero_is_valid` (boolean) and
`missing_raw_values` (list of explicit sentinel codes). This is a reviewed scientific assertion,
not a switch for resolving unknown evidence. Bind it to the actual source hash.
The raw scale/offset is the TOTAL raw-to-physical conversion; do not double-apply
embedded scaling. Require agreement with cited physical units. Keep physical feet
as-is and divide physical meters by 0.3048. Normalize approved values into a new
identity-scaled feet raster; retain masks and unknowns. Negative
depths or unsupported background codes must be resolved here, not downstream.
Report needs_review if evidence is absent, mismatched or conflicting. Store source
and canonical artifact hashes, scenario, units and conversion evidence. Product-level
units alone and a scale tag of 1 do not establish physical encoding. Use the
explicit `flood_depth` JP2 selected in the config. The SHA-matched 1% DraftBLE
JP2 uses 0.01 ft per positive stored unit and masks stored zero as unknown
background. The local comparison and its scope are recorded in
`iowa_draftble_07080105_01pct_encoding.json`.

For hail, Agent 1 alone discovers local report dates, retrieves/reuses exact MESH,
verifies embedded MESHMax1440min and next-day 00:00 UTC window, mm units and scale,
and resolves -1 missing / -3 no coverage using NOAA documentation. Produce canonical
mm raster copies with unknown cells masked, and per-event readiness with report rows,
window, source/artifact hashes and citations. Unknown negative codes remain unresolved.
No local reports gives no eligible event dates, not proof of no hail. Missing or
invalid MESH is not a zero/no-hail result. Agents 2 and 3 check artifact integrity,
AOI/year and readiness only; they do not repeat source-unit or report-date analysis.

StormEvents field definitions: https://www.ncei.noaa.gov/pub/data/swdi/stormevents/csvfiles/Storm-Data-Bulk-csv-Format.pdf . Dataset dates still come exclusively from the supplied local CSV, never from online reports.

## Selected heat-analysis period

The user selects June-August (months 6, 7, 8) for summer heat analysis, not a full year. The heat entry in config declares analysis_months and decision basis. Check daily coverage of those target months in the crop year, but accept and preserve additional dates outside that period. Record actual first/last dates and additional dates in the handoff; do not discard them or flag them merely for extending beyond summer. For 2025, expect June 1-August 31 (92 days). Missing September-May dates are not a deficiency. Retain separate CRS/units/missing-cell checks; do not call the selected period empirically the hottest three months in every AOI.

Future temperature data may cover longer than June-August, including a full year. That is acceptable. June-August is target coverage, not a hard maximum; full-year coverage is never required. Extra dates do not cause needs_review. Downstream outputs must identify the actual dates analyzed.
