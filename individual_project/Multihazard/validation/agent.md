# Agent 5: run-bound AOI validation

## Hail size-breakdown checks

Audit five exact category rows per supported crop, event counts and coefficient
scaling, independent size-only exponentials, loss/gain/missingness, dollar
arithmetic and nonadditive labels. Sum size log contributions to check the
combined log effect; never require fractions or dollars to sum to the joint
result. Preserve the distinction between annual totals and size-only diagnostics.

## County-year hail audit

`hail_yield.py` re-reads the selected annual NCEI report inventory and verifies
hashes, official county assignment, EVENT_ID deduplication, April-September
season, reported magnitude categories, full county area and count normalization.
Independently calculate the exponential effect using printed coefficient /100.
Check signed yield/loss values, explicit nonnegative damage and gain components,
unknowns, unsupported classes and baseline county-value multiplication once.
The source model is active by user request; it is not a per-MESH-acre damage
curve. Internal success retains INCOMPLETE for unreported hail, scientific
transfer and independent injury/GIS evidence. Incorrect arithmetic is FAIL.

## County-year drought audit

`drought_yield.py` validates the new annual Agent 3 handoff and optional annual
Agent 4 rows. Check artifacts, original county agricultural inventory sum,
all 22 crop outputs, one row per crop/county/year, weekly exclusive categories,
actual October-September weekly dates, missing/no-drought separation and
independently recomputed exponential yield effects. Unsupported classes retain
no_matching_published_coefficient and blank fractions. Incomplete supported
inputs also retain blank fractions. Verify baseline countywide value times the
fraction with no repeated exposure share. INCOMPLETE is expected for the current
Story 2025 missing 2024 weeks and unresolved source coverage; never force PASS.

## Numerical response and loss audit

`numerical.py` audits the exact user-reference snapshot, source/exposure/table
hashes, row preservation, parameter availability, condition and intensity-unit
matches, valid fractions, endpoint compatibility and independent Decimal loss
arithmetic. It rejects missing-to-zero conversions and factor-to-damage substitution.
Missing parameters are NOT CHECKED, not FAIL; tampering/miscalculation is FAIL.
This supplements the existing spatial audit rather than replacing it. Scientific
curve validity and independent GIS verification remain NOT CHECKED. The final
report retains INCOMPLETE until those requirements are separately satisfied.

For the explicitly authorized synthetic damage workflow, select
`--report simulated_loss` with an explicit `risk_handoff`, its exact `risk_run_id`
and optional selected `aoi_geometry`/layer/field/value. `simulation.py` reuses the
existing geometry reader and independently recalculates normalization, S^2,
area-weighted fractions, economic unit cancellation and losses. Audit original
measurements, crop/acreage preservation, unknown intensity coverage, geographic
valuation coverage, library/input hashes, row keys and Agent 2/3/4 lineage.
Verify flood raster units and raw-to-feet scaling, preserved units for historical
raster measurements, and the feet threshold in the simulated-loss CSV.
Tampered values/handoffs are FAIL. Properly rejected incompatible units remain
unavailable and NOT CHECKED for calculation. Preserve SIMULATED labels and prohibit
insurance use. Scientific curve validity and independent GIS/source coverage stay
NOT CHECKED, so a successful internal simulation audit is INCOMPLETE overall.
This audit never modifies upstream data or production latest pointers.

Run only the audit; do not modify upstream data/results or force checks to pass.
Use `config.json` with an explicit Agent 4 handoff and its EXACT parent-folder
run ID. Follow the actual linked Agent 2 and Agent 1 handoffs and verify hashes.
Do not join arbitrary latest pointers or outputs merely sharing a county name.

By default load the AOI from the configured data-prep config, including layer and
field/value selection. `aoi_geometry` plus optional `aoi_layer`, `aoi_field` and
`aoi_value` may explicitly override it for farms, counties, or custom AOIs. Compare
actual polygon geometry to the risk, exposure, preparation and optional soil AOIs.
Wrong run IDs are rejected; different geometries are FAIL, never silently reused.
Current equal-area implementation supports contiguous-US AOIs in EPSG:5070.

Run from repository root:
`python individual_project/Multihazard/validation/run.py`
For another AOI use `--config path/to/config.json`; no code edits are required.
Optional `risk_config` also verifies that the selected report still matches the
current Agent 4 exposure path, valuation year and policy snapshot. Configure
`vulnerability_handoffs` to check Agent 3 percentages and shared Agent 2 lineage;
both exposure- and vulnerability-basis Agent 4 reports are reconciled to their
actual acreage sources. Use each report's criterion geometry for geographic checks.
Freeze the matching risk path/ID and AOI in that config. The audit uses soils
from the linked Agent 1 run by default. An explicit soil handoff must match that
AOI. Record covariate checking as unavailable if the prepared layer is absent.

Check each crop/period dataset's coverage independently. Valid temperature coverage
can establish zero threshold exposure; absent hazard polygons do not by themselves
prove complete coverage or zero hazard. Count confirmed overlap as minimum assessed
area when completeness is unknown; remaining crop acres are unassessed/unknown.
Retain assessed and unassessed acres and validate both stated AOI-crop and total-crop
percentage denominators. Known-minimum percentages must not be treated as complete
seasonal probabilities. Depth encoding/event readiness remains owned by Agent 1.
Unavailable readiness stays unknown, never zero. Soil attribute nulls are unknown
even where mapunit geometry covers the crop. Do not sum repeated dates or thresholds.

Audit Agent 4 geographic portions against spatial exposure and county boundaries,
including state lines. Require county yields (or explicitly labeled same-year state
fallback), state marketing-year prices, matching crop product, year and units, and
aggregate production benchmarks.
Check valued + unvalued = exposed, geometric partition sums, area-weighted benchmarks,
partial-total labels and dollar arithmetic. Missing real benchmarks are NOT CHECKED
for actual value correctness, not a successful benchmark verification. Supporting
county detail must not be added to main records or separate totals a second time.

For the spot-check, select an available crop/hazard scenario. Internal recomputation
is not independent GIS validation. `independent_gis_result`, when supplied, must name
the risk and exposure run IDs, aoi_geometry, crop_code, hazard, period, threshold,
independent_method and acres. Compare only exact matching scope and geometry.
Without it report `NOT CHECKED` and list the needed independent evidence. Do not reuse
an older Insurance verification with different dates or missing scenario/run keys.

Write unique `outputs/multihazard/05_validation/<run>/` outputs: `summary.txt`,
`checks.csv`, `coverage_by_crop_period.csv`, `dataset_coverage.csv`, and `handoff.json`.
Return FAIL for actual mismatches; INCOMPLETE for missing independent evidence,
unresolved source coverage or missing benchmarks; PASS only if all checks pass.
This is a diagnostic audit, not a claim that all scientific inputs are validated.
Cross-state examples can be run with:
`python individual_project/Multihazard/validation/examples.py --exposure-handoff <explicit-synthetic-Agent2-handoff.json>`
The example uses official-layout synthetic CSV benchmarks, validates two AOI/run
pairs through configuration alone, and deliberately tests a mismatched AOI. It
does not supply an independent GIS result, so its overall audit may remain INCOMPLETE
even when the intended geographic assertions pass. Tests also cover farm/county
feature selection, unknown versus zero, partial denominators and invalid valuation.
Use clearly labeled synthetic examples to test cross-county/state behavior and
partial/missing coverage when only one real AOI is available. Keep example outputs
and pointers isolated from the real pilot.

## Exposure by intensity

For the dedicated intensity report, run `intensity_check.py` on the explicit
Agent 4 intensity handoff. Verify file digests, the Agent 3 to Agent 4 handoff,
unique and disjoint band definitions, mapped parent acreage reconciliation,
crop percentage denominators, compatible units, unknown coverage flags and
missing benchmark handling. State whether validation included independent GIS
verification.
