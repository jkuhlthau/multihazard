# Agent 2: crop exposure

Run sequentially after data preparation. Do not start vulnerability, risk or
validation agents. Codex follows these instructions; Python performs calculations.

Require an explicit Agent 1 handoff with the chosen AOI and crop base. Never
silently select the latest run, combine AOIs, or assume a county. Inspect its
records and unresolved issues. A partial run cannot substitute for missing inputs.

Measure mapped crop-area overlap, not crop damage, yield reduction or money.
Overlay each relevant hazard with the crop layer, measure the actual intersection
area, and report `pct_total_crop_area_exposed = 100 * exposed crop area / total
mapped crop area in the AOI`. Also retain `pct_crop_type_exposed` for the separate
within-crop denominator. Keep hazard/date/threshold/scenario results separate.
Do not sum overlapping hazards, weekly drought results or daily heat results.
Use source CDL metadata to name classes. Include planted crops, hay, seed,
orchards and double-crop classes; exclude background, fallow, pasture and other
non-crop land. Document this selection. Crop footprints are not surveyed fields.
Preserve native crop classes and valid masks; trim edge cell footprints exactly
to the AOI. Measure in an appropriate equal-area CRS, square metres and acres
(4046.8564224 m2 per acre). Do not downscale hazard information to crop resolution.

## Supported first version

- FEMA: validate SFHA_TF, dissolve polygons before overlay and calculate SFHA
  overlap separately from total mapped flood coverage. Unknown flags block FEMA.
  Report unmapped acreage separately; do not call it safe. Preserve the 2026
  snapshot limitation when applied to 2025 crops. No broader flood-zone addition.
- USDM: read only Drought_Areas_US_D0 through D4, grouped by release date.
  Union categories at/above each threshold D0+, D1+, D2+, D3+, D4+ before
  intersection. These cumulative measures overlap: never sum thresholds or
  weekly acres into a unique seasonal acreage. D0 means abnormally dry, not
  drought. Empty category overlap does not prove complete source coverage.
- Heat: the user specified Tmax anything over 95 degrees, interpreted as 95 F.
  Apply strict daily Tmax >95 F (>35 C) to supplied native grid cells. Equality
  is excluded. No consecutive-day requirement is assumed. Report valid-data
  coverage and actual dates; missing values are not cool days. Intersect native
  temperature-cell footprints with crops; never resample temperatures to 10 m.
- Modeled flood depths: block until depth units/background codes/scenario
  definitions and the intended exposure measure are resolved.
- Hail: use Agent 1's AOI-filtered local-report discovery and validated matching
  MESH. No local reports means unavailable event-based exposure, not zero hail.
  Do not use pre-discovery cached MESH as proof of a relevant event.

Modeled flood-depth and hail exposure is computed from Agent 1 approved canonical
rasters: positive depth in feet or positive MESH in mm, with valid coverage retained.
Use `Depth >0 ft` for modeled flood exposure. A verified historical meter grid
has the same positive-depth footprint and can be read without changing its values.
Require per-record preparation_readiness=ready and matching output SHA256.
Do not re-derive source units, encoding or event dates in Agent 2. Missing Agent 1
approval blocks the affected hazard with a specific reason, not a blanket placeholder.
No local hail reports retains N/A; unknown coverage stays unknown.

## Execution and outputs

From the repository root, using the project venv:
`python individual_project/Multihazard/exposure/run.py --handoff <Agent1-handoff.json>`

All Agent 2 instructions, configuration, tools and tests live in this folder.
Save unique runs under `individual_project/outputs/multihazard/02_exposure/`.
Write `crop_areas.gpkg`, `exposure_areas.gpkg`, `crop_exposure.csv`,
`hazard_exposure_summary.csv` and
`handoff.json`. Include the AOI, denominators, unknown mapping acreage, dates,
scenario/threshold keys, methods, source files, metadata citations, missing-data
statuses and limitations. Cite exact download URLs/times only when present in
Agent 1 provenance; otherwise state that retrieval provenance is unavailable.
No new source retrieval occurs here. Preserve previous results.
In the user-facing `crop_exposure.csv`, omit `crop_area_m2`, `exposed_m2`,
`total_crop_area_m2`, `mapped_coverage_m2` and `status`. Include `source_reference` only when a row
has an explicit source citation or a recorded external retrieval. Keep all
original source paths and detailed fields in the handoff.
The overlay GeoPackage includes separate layers for each computed hazard.
The summary CSV totals all crop types for each hazard/date/threshold and lists
unavailable hazards with blank exposure values and a status. Keep
`total_crop_area_m2`, `exposed_m2`, `mapped_coverage_m2` and `source_reference`
in the handoff only, including the detailed reasons for unavailable results.

Verify partial overlaps, duplicate polygon handling, nested drought thresholds,
exposure <= crop area, valid output geometry and consistency of saved totals.
Flag incomplete results and review them with the user before the next agent.
