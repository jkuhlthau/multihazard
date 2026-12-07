# Sequential MultiHazard run

Heat source references now carry an optional `reference_display_only=true`
column in the central `vulnerability/vulnerability_reference.csv`. Future
numerical runs automatically display a single exact-crop source value in
`vulnerability_factor`, together with citation, required study conditions and
`reference_only_conditions_unverified` status. This does not enable a damage
calculation. Corn/Soybeans full-day temperature comparisons, Alfalfa leaf dry
weight and Orchardgrass regrowth remain distinct endpoints/treatments. An
enabled, reviewed and compatible calculation takes precedence over reference
display. Historical snapshots without this optional column remain readable.
No generic hay or pasture mapping is made for Orchardgrass.

Future hail spatial runs default to five bands: >0 to <0.5 inch,
0.5 to <1 inch, 1 to <1.5 inches, 1.5 to <2 inches, and >=2 inches.
`vulnerability/config.json` and `vulnerability/story_2025_config.json` use
cutoffs [0,0.5,1,1.5,2]. Python reads these configured cutoffs and downstream
agents retain their labels. For the current Story run use the guarded config
below. Select matched county/year handoffs for future assessments rather than
reusing historical run pointers.

## Corrected active hail-only task: Story County 19169

The user corrected the hail rerun to Story County. Use the explicit guarded
`vulnerability/story_county_2025_hail_5bands.json`, not a Boone configuration.
It selects Story exposure 20261128T040219Z_6d35aa and follows its preparation
parent 20261128T034627Z_3ffed3. The five saved approved UTC event dates are
March 14, March 19, April 23, May 19 and June 20, 2025. All five are included
in this hail-only MESH reclassification with [0,0.5,1,1.5,2] inch cutoffs and
an open >=2-inch band. These are the available approved events, not a claim of
complete year-round radar/event coverage. No new retrieval or other stage runs.

```powershell
.\.venv-agentic-geoai\Scripts\python.exe individual_project/Multihazard/vulnerability/hail_indicator.py --config individual_project/Multihazard/vulnerability/story_county_2025_hail_5bands.json --output-root individual_project/outputs/multihazard
```

`expected_county_geoid=19169` is checked before calculation so a Boone handoff
cannot silently replace Story. Prior reports are preserved in their old folders.
The five-band split exposed a projection-topology issue in the older contour
method: independently dissolved geographic band masks and the known-coverage
mask used different boundary vertices, creating thin projected slivers. The
runner now projects a common set of native raster cell footprints, then unions
them into bands and known coverage. Source pixels/resolution/units are unchanged
and the existing acreage consistency checks remain strict. The handoff records
this geometry method. Small acreage differences from older reports may reflect
this corrected cell-footprint projection rather than a change in hail data.

## Offline Boone County D0/D1 costs copy

The user separately requested an update to the completed Boone County (19015)
2025 CSV, allowing a verified **partial crop-year D0/D1 contribution**. This is
an explicit exception to the ordinary full-window D0-D4 model's withholding
policy; it does not change the Story County default or relabel a partial result
as a complete crop-year estimate.

`risk/update_drought_costs.py` reads the selected CSV and its exact exposure
handoff. Original rows are crop/hazard/date/threshold detail. All original cells
are preserved. The output is a new sibling with `_drought_costs` before `.csv`,
with two appended row_type=countywide_D0_D1_summary rows, one each for Corn and
Soybeans. Only these rows carry drought_yield_loss_fraction and
potential_drought_loss_usd; detail rows retain exposure and cannot double-count
the combined economic loss. Unsupported drought classes, including Sweet Corn,
receive no_matching_published_coefficient in drought_cost_status and blank
fractions/losses. Other-hazard rows retain all original values.

Weekly all-crop agricultural acreages are summed and cumulative D0+/D1+/D2+
are differenced to exclusive D0 and D1 using all five available categories for
consistency checks. One countywide agricultural denominator is shared by both
crops. As in the original project, this inventory excludes pasture/fallow and
non-crop land. Missing coverage is never assigned to no drought.

The selection rule chooses the longest **contiguous complete-coverage weekly
block** within October(previous year)-September(crop year), earliest on ties.
It never bridges unknown or missing weeks. Full available-dataset dates and
every missing/unknown week are recorded separately from the selected verified
period. For Boone 2025, the complete block is January 7-April 15 (15 weeks);
the available calendar-2025 handoff extends beyond that block. Later incomplete
coverage is excluded and disclosed, not treated as zero. This partial observed-
period contribution is not a full Jan-September or full crop-year result.

The user-supplied D0/D1 coefficients are Corn -0.00142/-0.00318 and Soybeans
-0.00184/-0.00602, Kuwayama et al. (2019), DOI 10.1093/ajae/aay037, Tables 3/4,
column (1), national dryland Drought monitor only. No other categories' response
coefficients enter this D0/D1-only contribution. The existing local cache is
searched offline for exact same-year/product/unit annual USDA Survey records:
county yield preferred, compatible state yield fallback if documented; state
marketing-year price preferred. No other county's yield, forecast, monthly
price, different crop product or incompatible unit is substituted. Conflicting
or suppressed matches stay unavailable.

Baseline county crop value = countywide acres of that crop * yield per acre *
matching price. Modeled D0/D1 drought loss = baseline county crop value * the
combined D0/D1 fraction, once; never use exposed acres for that multiplication.
Cache paths, hashes, original retrieval timestamps and record indices, source
series/geography/units, actual dates, weights, status and missing reasons remain
in the CSV and its `.audit.json` sidecar. Local cache loading is not retrieval.

Reproduce the update from its original inputs (the tool refuses to overwrite
an existing costs copy):

```powershell
.\.venv-agentic-geoai\Scripts\python.exe individual_project/Multihazard/risk/update_drought_costs.py --results individual_project/outputs/multihazard/boone_county_2025/04_risk/20261123T045452Z_199f7e/exposed_crop_value.csv --exposure-handoff individual_project/outputs/multihazard/boone_county_2025/02_exposure/20261123T034359Z_40dc03/handoff.json --nass-cache individual_project/outputs/multihazard/nass_cache --county-geoid 19015 --crop-year 2025
```

Tests: `python -m unittest discover -s individual_project/Multihazard/risk -p test_update_drought_costs.py -v`.
Checks include both half-D1-week examples, D0/D1 exclusivity, zero versus
unknown, contiguous coverage selection, county/year/product/unit matching,
original-cell preservation, unique summaries and independent dollar arithmetic.

## Hail size breakdown in the final table

The requested five source categories are now displayed separately for Corn and
Soybeans: <0.5 in, 0.5-<1 in, 1-<1.5 in, 1.5-<2 in and >=2 in. The annual
source handoff adds size_rows and hail_vulnerability_by_size.csv; Agent 4 adds
hail_risk_by_size.csv; the final folder adds hail_results_by_size.csv. The same
ten rows are appended to final_results.csv as row_type=county_year_hail_size.
The combined annual hail result remains row_type=county_year_hail.

Each size row shows hail_size_event_count, hail_size_event_frequency,
published_coefficient, regression_beta, standard error/significance, the
size_log_yield_contribution, size_only_damage_fraction, generic damage_fraction,
signed effects, gain, baseline value and potential_economic_loss_usd. The row
evaluates the supplied regression with the actual count for that size and zero
counts in the other four categories. This is a derived size-only diagnostic,
not a new published acreage damage factor and not an allocated portion of total
loss. A ready inventory with zero events in a category has a model zero for
that category; missing inventory is not converted to zero.

**Do not sum size-only fractions or dollars.** Their aggregation_role is
nonadditive_size_diagnostic_do_not_sum. Only size log contributions add exactly
to the joint annual log effect; the exponential conversion is nonlinear. The
combined county-year loss is still the appropriate result for the full observed
mix of sizes. Existing MESH size-band exposure rows remain unchanged.

The existing completed_run_numerical.json command regenerates both the combined
and size-specific results from saved inputs. Future normal numerical runs do
this automatically; no new weather data, exposure calculation or coefficients
are required. Tests/validation check all ten size rows, source coefficients,
zero versus missing, log reconciliation, size-only arithmetic and dollar labels.

## Updated supplied flood reference: NRDF 2000 Attachment 12

The user's new table was checked against Nebraska Resources Development Fund
Guidelines, January 2000, Attachment No.12 (PDF p.54):
https://govdocs.nebraska.gov/epubs/N1000/H008-2000.pdf#page=54 .
`vulnerability/nrdf2000_flood_source_review.json` records the citation, mapping,
source credit to NRCS guidelines and economic-context distinction. Underlying
NRCS guidelines are not independently retrieved or given an invented citation.

The active editable reference now contains 30 rows: five depth bands for each
of Corn (1), Grain Sorghum (project Sorghum 4), Soybeans (5), Spring Wheat (23),
Winter Wheat (24) and Alfalfa (36). The shared Wheat row is explicitly applied
to both wheat types as supplied by the user. Corn is not Sweet Corn. Existing
Sorghum's approved grain mapping is used; no forage/sweet-sorghum transfer.
The former NRCS Table 27 entries are inactive to prevent duplicate matches.
The original erroneous image transcription remains inactive for audit.

Depth mapping: source 0-1 ft -> (0,1]; 1-3 ft -> (1,2] and (2,3]; 3+ ft ->
(3,6] and >6 ft. Preserve the existing positive-depth, lower-exclusive/
upper-inclusive convention and zero exclusion. No interpolation is used.
No new data, coefficients or flood calculations are needed to apply the table.

Pasture factors are retained as five **inactive optional proxy** entries for
Other Hay/Non Alfalfa (37). This class is not automatically grass-dominant;
applicability requires explicit user adoption and verified crop_composition=
grass_dominant context. Do not label these as published Other Hay factors.
Enabling a row without that condition/applicability review does not calculate
an unsupported hay loss.

Valuation caveat retained in each matched output's vulnerability_notes:
Attachment 13 applies these factors to damageable NET value. The user-selected
workflow instead applies the fractions to the existing exposed GROSS crop value.
The calculation is preserved as an explicit operational adaptation, not claimed
as exact replication of the original economic method or a pure yield-response
experiment. Geographic transfer to Iowa is not independently validated.

Run the existing completed_run_numerical.json command below to create a new
result version. Future numerical runs automatically read the new active rows.
Earlier outputs and reference snapshots remain unchanged. The current Story
results have mapped Sorghum/Winter Wheat flood acreage; Spring Wheat has no
positive mapped depth-band rows in this saved table, but its relationship is
ready for future qualifying exposure.

## Active hail model: county-year fractions in final_results.csv

`vulnerability/hail_massetti_2015_model.json` records the supplied Figure 3
coefficients, bracketed standard errors, significance marks and exact size
categories from Massetti and Mendelsohn (2015), CMCC Research Paper RP0271,
printed/PDF p.21. The report's methods use county-year log yield and reported
April-September hail-event frequency per 100 square miles. Reported coefficients
are scaled by 100; they are not pixel/acre damage percentages. The source URL,
method sections, sample scope and interpretation are preserved in that file.

The user explicitly authorized implementation. The model is active in
`vulnerability/hail_yield_loss.py`, using the local readiness helper
`data_prep/hail_frequency.py`. The helper reads only the explicit annual NCEI
report file(s) and hashes linked to Agent 1. It counts unique EVENT_ID values
assigned to the county by CZ_TYPE=C and STATE_FIPS+CZ_FIPS, using local event
dates from April through September. This separate county assignment does not
alter the point-in-AOI rule used to select MESH clips. NCEI's bulk-format metadata
defines hail MAGNITUDE in inches. Missing/invalid sizes, conflicting duplicates,
missing files or insufficient annual inventory evidence withhold modeled values.
No datasets or additional crop-response coefficients are downloaded.

For category b, frequency[b]=count[b]*100/county_area_sqmi. Use full mapped county
area, including water, measured in EPSG:5070 and converted with
2589988.110336 square metres per square mile. Agricultural acreage and MESH
footprint acreage are not this denominator. The full-county AOI is verified
against the original county boundary before calculation. This operational area
basis and county assignment rule are retained in the audit rather than claimed
as an independently reproduced original-author implementation.

Compute log_yield_effect=sum((printed_coefficient[b]/100)*frequency[b]), then
signed_yield_change_fraction=exp(log_yield_effect)-1 and
signed_hail_loss_fraction=1-exp(log_yield_effect). Retain both signed quantities.
For reporting, hail_damage_fraction=max(0,signed_hail_loss_fraction) and
hail_yield_gain_fraction=max(0,signed_yield_change_fraction). The generic
damage_fraction field on annual hail rows equals hail_damage_fraction. This
explicit loss/gain decomposition does not reverse coefficient signs or discard
the positive smallest-hail estimate. All coefficients in the supplied figure are
used, with significance marks/standard errors preserved in the model snapshot.
Sweet Corn and the other unsupported classes remain separate with blank fractions.

Dollar loss uses baseline full-county value of the same crop/year times the
annual damage fraction once. Modeled gain value is a separate field. No loss is
repeated on individual MESH bands and no affected-acreage weight is added.
The estimate is conditional on reported events; parsing a complete annual
report inventory does not prove complete detection of physical hail.

The normal numerical Agent 3 run creates the annual hail handoff automatically.
The normal saved-value/numerical workflow values and validates it automatically.
Standalone Agent 3 command for the current Story County assessment:

```powershell
.\.venv-agentic-geoai\Scripts\python.exe individual_project/Multihazard/vulnerability/hail_yield_loss.py --handoff individual_project/outputs/multihazard/02_exposure/20261128T040219Z_6d35aa/handoff.json
```

For another county/year provide its explicit matching handoff and local annual
report inventory; no county code is hardcoded. Counties outside the model's
eastern-US scope or without full county geometry remain unavailable.

Use the existing saved-run command to update final results without rerunning
preparation, raster extraction, exposure or benchmark retrieval:

```powershell
.\.venv-agentic-geoai\Scripts\python.exe individual_project/Multihazard/numerical_workflow.py --config individual_project/Multihazard/completed_run_numerical.json
```

Outputs include the model snapshot, hail_county_event_audit.json and annual
vulnerability handoff under 03_vulnerability; hail_county_year_risk.csv and its
handoff under 04_risk; hail_yield_checks.csv and hail_yield_validation.json under
05_validation; and hail_county_year_results.csv under 06_final_results. The same
22 annual rows are appended directly to **final_results.csv**, identified by
**row_type=county_year_hail**. Original detail rows retain their order/values.
Filter by that row_type to see hail_damage_fraction, damage_fraction,
baseline_countywide_crop_value_usd and potential_economic_loss_usd together.
An annual baseline value is not labeled as exposed MESH-band value. Do not sum
these annual rows with repeated event/detail records as a unique seasonal total.

The current Story County source has 8 April-September events in size-bin counts
0, 1, 6, 1, 0. The separate March reports remain in the event audit but are not
counted in this source's seasonal model. Existing MESH exposed-acre results are
preserved and are not relabeled as individual-acre damage fractions.

Audit only, with a new output folder:

```powershell
.\.venv-agentic-geoai\Scripts\python.exe individual_project/Multihazard/validation/run.py --report hail_yield_loss --vulnerability-handoff "<hail_county_year_vulnerability.handoff.json>" --output "<new audit folder>"
```

Regression tests:

```powershell
.\.venv-agentic-geoai\Scripts\python.exe -m unittest discover -s individual_project/Multihazard/vulnerability -p test_hail_yield_loss.py -v
```

Tests verify the supplied coefficients, /100 scaling, exact size boundaries,
county area normalization, season/county selection, unique events, malformed
sizes, conflicting duplicates, positive-response gain preservation, valid
reported-model zero, Sweet Corn separation and no second dollar weighting.
The source URL, metadata URL, raw CSV row numbers, hashes, event IDs, model
snapshot and reporting conventions remain available for the user's future paper.

## County-year drought yield loss (Story County and future county runs)

Agent 3 uses the user-supplied Kuwayama et al. (2019), DOI
10.1093/ajae/aay037 national dryland **Drought monitor only**, column (1),
Corn Table 3 p.204 and Soybeans Table 4 p.205. Exact coefficients and provenance
are in `vulnerability/drought_yield_model.json`. No paper, coefficients or new
datasets were retrieved. This is separate from the descriptive soil-storage
indicator and the per-category flood damage reference.

For each county/crop year, every Tuesday USDM valid date from October 1 of the
previous year through September 30 of the crop year is required. The 2025
window has 53 required dates, not a fixed assumption of 52 weeks. Sum acreage
across ALL agricultural crop classes before dividing by the shared countywide
agricultural total. Difference cumulative D0+ through D4+ into exclusive D0-D4;
native exclusive categories are also accepted. Each acre can contribute to only
one category in a week. D0 is abnormally dry and is not no drought.
Weighted weeks are summed shares, then log_yield_effect=sum(beta*W) and
drought_yield_loss_fraction=1-exp(log_yield_effect). The implementation uses
the mathematically equivalent -expm1(log_yield_effect) for numerical precision.

The agricultural denominator is the existing project all-crop acreage inventory,
including unsupported crop classes in that total. It excludes pasture, fallow
and non-crop land, as documented in crop_selection. It is not claimed to be a
broader farmland or irrigated/dryland inventory. Original full county geometry
is checked to reject a farm-sized AOI. Corn and Soybeans have the same W values
and denominator, with their own coefficients. Sweet Corn remains separate.

All 22 requested crop classes are emitted. The unsupported 20 have
`no_matching_published_coefficient`, blank fractions and preserved drought
exposure. Supported fractions stay blank if weeks, agricultural acreage,
crop acreage or coverage are unavailable. Partial weighted-week sums are
explicitly marked incomplete; do not cite them as a complete seasonal response.
Empty drought polygons do not establish no drought. Coverage can be established
by mapped county agricultural coverage, explicit assignment of all agricultural
acres to known categories, or existing documented local coverage evidence.

Run Agent 3 only on the saved Story County exposure:

```powershell
.\.venv-agentic-geoai\Scripts\python.exe individual_project/Multihazard/vulnerability/drought_yield_loss.py --handoff individual_project/outputs/multihazard/02_exposure/20261128T040219Z_6d35aa/handoff.json
```

Outputs are a new `03_vulnerability/<run>/` folder with drought_yield_loss.csv,
drought_weekly_agricultural_shares.csv, drought_exposure_preserved.csv, the model
snapshot, drought_yield_summary.txt and drought_yield_loss.handoff.json. CSVs
report acres; handoffs retain input hashes, county/year, model DOI/table/column,
the agricultural acreage definition and the exact missing/unknown weekly dates.

The current Story 2025 inputs cover calendar 2025 only. Within the requested
window, 14 October-December 2024 dates are missing, 15 weeks have complete
positive-category agricultural coverage and 24 weeks have unresolved remaining
coverage. Corn/Soybeans therefore have `incomplete_drought_inputs`; no complete
fraction or corresponding drought dollar loss is published. This is not zero.
Original results are unchanged. No downloads were performed to fill the gap.

The normal numerical Agent 3 entry point now links this annual handoff as well.
To apply it alongside the existing saved value/intensity report without rerunning
data preparation or exposure:

```powershell
.\.venv-agentic-geoai\Scripts\python.exe individual_project/Multihazard/numerical_workflow.py --config individual_project/Multihazard/completed_run_numerical.json
```

The annual sidecars are `04_risk/<run>/drought_county_year_risk.csv`,
`05_validation/<run>/drought_yield_checks.csv` and
`06_final_results/<run>/drought_county_year_results.csv`. The main final_results.csv
preserves the existing weekly/category detail and flood losses. Annual drought
fractions are not pasted into repeated weekly rows.

Agent 4 reuses consistent, compatible same-year saved yield/price benchmarks to
value the entire county's acreage of the crop. Dollar loss is **baseline
countywide crop value * drought_yield_loss_fraction**. Never multiply by drought
exposed value or the affected acreage share again. Missing, conflicting or
incompatible benchmarks leave baseline value/loss blank. No API is used by this
annual sidecar. The retained baseline source table and zero-based source rows
identify exactly which saved benchmark records were used.

For future runs use the new county/year's explicit exposure handoff, containing
the full October-September window calculated on that crop-year's agricultural
inventory. Configure the existing preparation inputs to include the prior-year
October-December local USDM files when available. This tool does not search
arbitrary output folders, borrow another AOI/crop-year's crop acreage, or obtain
missing releases. The existing drought soil-storage indicator retains the crop
calendar-year subset when a wider handoff is supplied; the annual yield response
specifically uses the October-September window. The existing calendar-2025
descriptive calculations are unchanged.

An optional `--coverage-evidence <local JSON>` accepts an existing reviewed record
with exposure_handoff_sha256 and a weeks object keyed by ISO valid date, each
entry containing complete=true and nonempty evidence. It must establish actual
agricultural coverage; it cannot replace a missing week or missing category file.
The original Agent 2 handoff can alternatively carry weekly_agricultural_coverage
with the same weeks mapping. No coverage is declared by default.

Audit only, using a new audit output folder:

```powershell
.\.venv-agentic-geoai\Scripts\python.exe individual_project/Multihazard/validation/run.py --report drought_yield_loss --vulnerability-handoff "<drought_yield_loss.handoff.json>" --output "<new audit folder>"
```

Regression tests use the supplied coefficients and explicitly fabricated test
acreages, never invented crop-response coefficients:

```powershell
.\.venv-agentic-geoai\Scripts\python.exe -m unittest discover -s individual_project/Multihazard/vulnerability -p test_drought_yield_loss.py -v
```

The requested 0.5 weighted D1-week Corn check is 0.001588736620, equivalent to
0.158873662% modeled yield loss. Tests cover missing weeks/acreage/coverage,
exclusive conversion, denominator consistency, D0, Sweet Corn separation,
all crop classes, valid zero response and no double economic weighting.

## Numerical vulnerability integration — December 4, 2026

The existing stages remain in place. Their numerical extension is:
data preparation -> exposure -> descriptive/numerical vulnerability -> exposed
crop value and potential economic loss -> validation -> final results.
The numerical postprocessor is authorized to run these deterministic final steps
sequentially; it does not launch autonomous agents or rerun preparation/exposure.
Do not research, download, generate or assume vulnerability numbers. The central
reference retains disabled blank placeholders and the original twelve inactive
image transcriptions. The user supplied the official NRCS Little Indian Creek
Appendix D and chose its Table 27 soybean values over the conflicting image.
Those earlier fifteen entries are now inactive; the updated NRDF Attachment 12
entries described above supersede them. That source contains Wheat and Grain
Sorghum, so the newer user-supplied mappings supersede the earlier Wheat hold.
No interpolation is assumed.
Soybean fractions are 0.212, 0.430 and 0.527 in source category order. The image's
conflicting values remain inactive for audit. See
`vulnerability/nrcs_table27_source_review.json` for citation, source discrepancy,
category mapping and geographic transfer limitations. The supplied source does
not establish Iowa-specific validation or stage/duration-specific responses.

### Central editable input

Edit `vulnerability/vulnerability_reference.csv` in a CSV-aware editor. Add one
row per applicable relationship; keep unavailable cells empty, never enter zero
to represent missing. Keep the header unchanged. There are disabled placeholder
rows for flood, heat, drought and hail. Enable a completed row with `true`.

| Field | How to enter user-provided information |
| --- | --- |
| parameter_id | Unique stable name for the relationship. |
| enabled | `true` to use; `false` to leave inactive. |
| crop_code | Exact CDL crop code from the results; explicit `*` only if the source applies to all crops. Crop-specific matches take precedence within each output kind. |
| hazard | `flood`, `heat`, `drought`, `hail`. Existing `flood_depth` maps to flood and `USDM` to drought. `FEMA_SFHA` stays a separate zone classification; a depth response cannot match it. |
| relationship | `constant`, `curve`, or `equation`. A constant must apply to the entire exact category population, not one unobserved intensity inside a band. |
| output_kind | `vulnerability_factor` or `damage_fraction`. They are separate quantities and are never automatically converted or multiplied together. |
| output_units | Units defined by your source. A damage fraction requires literal `fraction`; percentages must be explicitly converted to fractions before entry. |
| damage_endpoint | Source endpoint. Automatic economic loss requires `crop_value_loss_fraction`, meaning fraction of the same row's exposed crop value. Yield, mortality, susceptibility and quality endpoints require a separately justified conversion before they can represent asset value loss. |
| intensity_category | Exact `intensity_band` or `intensity_band_or_threshold` text from the selected output; explicit `*` is allowed only when you reviewed applicability to every category of this hazard with these same units. Blank is incompatible. |
| intensity_metric | Exact measured/threshold metric when required. Curves and equations require an explicitly named measured metric matching the row. |
| intensity_units | Exact `intensity_unit`/`intensity_units` from the selected row. No inferred units or automatic conversions. |
| value | Your numerical constant only; otherwise blank. |
| points_json | Your curve pairs as a JSON array of [intensity, response] pairs, with ordered unique intensity coordinates. Leave blank until provided. |
| interpolation | `linear` or `lookup` for curves. No extrapolation. |
| equation | Your equation in `x`, using arithmetic and parentheses only. No Python calls, attributes or external code. Leave blank until provided. |
| intensity_min / intensity_max | Documented allowed intensity range; required for equations, optional additional limits for curves. |
| conditions_json | JSON object of exact row-field conditions, such as crop_year, date_or_scenario, crop_stage or duration_basis. Every named condition must be present and match. Equations require explicit conditions. An empty object for a constant/curve means you explicitly reviewed the relationship as applying without additional row conditions. |
| scientific_reference | Citation/link supplied by you. No references are retrieved by these tools. |
| applicability_reviewed | `true` only after you confirm crop, hazard, category, population, units and conditions against the source. |
| notes | Your qualifications; notes are retained in the frozen reference, but are not executable filters. Put enforceable conditions in conditions_json. |

A factor and a damage relationship can coexist as separate rows. Multiple
matching rows of the same output kind are ambiguous and are withheld; there is
no automatic combination or fallback to an incompatible all-crop entry.
Missing/incompatible rows are flagged and other rows continue.

Curves/equations require `intensity_value` and `intensity_metric` in the incoming
row, describing the actual intensity for its exact exposed-value population.
The saved intensity assessment contains bands, not homogeneous scalar intensity
measurements. Do not enter a midpoint, category boundary, mean raster value or
exposure threshold as a substitute. A sourced response applicable to the entire
band can be entered as a category constant. A measured curve on heterogeneous
intensity requires actual disjoint intensity subareas and geographically matched
value allocations; the existing stratum tools can supply that evidence, but this
extension does not automatically derive new real-data strata or guess a response.
Growth stage and duration are not currently known for all rows; a relationship
requiring them stays incompatible until those attributes are provided.

### Apply responses to the saved completed run

The selected latest saved assessment is Story County 2025:
`04_risk/20261128T173209Z_5b1164/exposed_crop_value_by_intensity.handoff.json`.
Its intensity table contains 709 rows. It uses the matched Agent 2 run
`20261128T040219Z_6d35aa`, existing reconciled flood/hail bands and saved benchmark
overrides. Original tables, GIS datasets, handoffs and latest pointers are preserved.
`completed_run_numerical.json` pins that explicit lineage.

From the repository root, after editing the central CSV:

```powershell
.\.venv-agentic-geoai\Scripts\python.exe individual_project/Multihazard/numerical_workflow.py --config individual_project/Multihazard/completed_run_numerical.json
```

Every invocation creates a separate timestamped run under
`individual_project/outputs/multihazard/`:

- `03_vulnerability/<run>/`: numerical_vulnerability.csv, frozen reference CSV, handoff.json.
- `04_risk/<run>/`: potential_economic_loss.csv and handoff.json.
- `05_validation/<run>/`: checks.csv and handoff.json.
- `06_final_results/<run>/`: final_results.csv, summary.txt and handoff.json.

The final CSV retains every original field and row, adding parameter IDs,
availability/reasons, factor and units, damage fraction and endpoint, citation,
potential_economic_loss_usd and loss_status. Missing fractions produce blank loss
even for zero exposure/value. Partial or unavailable valuation retains exposed
value but withholds whole-row loss. No overlapping-event/hazard total is created.
Reference and source hashes are recorded. Editing the central CSV cannot silently
change a historical result; rerun the command to create a new version.

For a different completed run, select its explicit **original** exposed-value
handoff; never feed an enriched loss report back as a base value report:

```powershell
.\.venv-agentic-geoai\Scripts\python.exe individual_project/Multihazard/numerical_workflow.py --risk-handoff "<original Agent4 handoff.json>"
```

Supported inputs are normal exposed_crop_value handoffs (complete audit rows)
and exposed_crop_value_by_intensity handoffs (saved intensity rows). The former
may lack unit/context metadata in historical runs; those parameters will be
flagged rather than guessed. The selected saved intensity table includes units.
No API, benchmark retrieval, raster processing or exposure rerun is required.

### Future runs

Use the existing stages and explicit matched handoffs documented below. Start
with the existing Agent 1 command, then Agent 2. Run descriptive indicators as
needed. Run numerical Agent 3 using the normal default config:

```powershell
.\.venv-agentic-geoai\Scripts\python.exe individual_project/Multihazard/vulnerability/run.py --handoff "<new Agent2 handoff.json>"
```

Default vulnerability/config.json points to the central reference. It writes
numerical availability/results and stops before valuation. Existing custom
configs with legacy curves retain their legacy behavior; add the reference-file
setting and leave curves empty to select the central backend. Explicit synthetic
configs stay separate and are not automatically selected.

Set the normal risk config's exposure_handoff to that same new Agent 2 handoff,
then use the existing Agent 4 command:

```powershell
.\.venv-agentic-geoai\Scripts\python.exe individual_project/Multihazard/risk/run.py --report exposed_crop_value --config "<matched risk config.json>"
```

The normal risk tool automatically reads the central reference, produces separate
numerical Agent 3/4 handoffs, runs the numerical Agent 5 audit, and generates final
results. `intensity_value.py` also invokes this extension after its value export.
The default central reference is used even by older risk configs; an explicit
vulnerability_reference_file is relative to the risk config. Set
numerical_vulnerability_enabled=false only to disable this normal-report
extension. Existing synthetic example runs skip automatic enrichment.
Agent 2 now preserves verified threshold units/metrics in new handoffs and Agent 4
propagates those fields; they are not measured intensities. Supplied measurements,
crop_stage and duration_basis are propagated when present, never fabricated.

The numerical audit supplements the original spatial validation. Continue the
existing full Agent 5 spatial audit on the original value report when required.
To repeat just numerical validation, use a new audit output folder:

```powershell
.\.venv-agentic-geoai\Scripts\python.exe individual_project/Multihazard/validation/run.py --report numerical_loss --risk-handoff "<new numerical Agent4 handoff.json>" --output "<new audit folder>"
```

Missing parameters/independent evidence retain INCOMPLETE. Incorrect arithmetic,
changed artifacts or altered source fields produce FAIL and block final export.
The numerical audit does not claim scientific or independent GIS validation.

### Implementation inventory and checks

Created: vulnerability/reference.py, vulnerability/vulnerability_reference.csv,
risk/numerical_loss.py, validation/numerical.py, numerical_workflow.py,
completed_run_numerical.json and test_numerical_workflow.py.
Updated: exposure/run.py, vulnerability/run.py and config.json,
risk/exposed_value.py, intensity_value.py and config.json, validation/run.py,
the root/stage AGENTS.md files, stage agent.md instructions, and this runbook.
Data preparation code, original data and historical output files are unchanged.

Run infrastructure checks without generating numerical vulnerability fixtures:

```powershell
.\.venv-agentic-geoai\Scripts\python.exe -m unittest discover -s individual_project/Multihazard -p test_numerical_workflow.py -v
```

Checks cover blank references, missing/disabled/ambiguous/incompatible inputs,
units, conditions, factor separation, safe equations, required actual intensity,
completed-run preservation, both value handoff types and tamper detection.
The remaining requirements are your sourced numerical information and review,
any required measured intensity/stage/duration/value-allocation inputs, compatible
benchmarks for unvalued crops, and separate scientific/independent GIS validation.
Positive numerical-response regression cases should be added when you supply
the first real parameters; no new numerical vulnerability fixtures are generated
for this implementation.

Run one role at a time: preparation, exposure, vulnerability, risk, validation.
All commands below start at the repository root and use the existing venv.
Copy the actual returned handoff paths; placeholders below are not real paths.
Never select an arbitrary latest file, mix AOIs, or reuse an older result because
a new calculation is blocked. The default templates leave upstream handoff paths
unset until you select the current run. Named pilot configs record specific runs.
Preserve source files and historical output folders.

## Starting a role from the agent interface

Ask the selected agent to read `individual_project/Multihazard/AGENTS.md`, this
runbook, and the selected stage's `AGENTS.md` and `agent.md`. State the stage and
explicit handoffs. Example starting prompt:

> Run Agent 1 only for the configured MultiHazard AOI. Read
> individual_project/Multihazard/AGENTS.md, RUNBOOK.md, data_prep/AGENTS.md and
> data_prep/agent.md. Refresh the crop context and prepare all configured datasets.
> Return the final handoff path and coverage. List each hail report date in UTC,
> its expected next-day 00:00 UTC MESH timestamp, and whether it was verified.
> Ask me what to do about missing inputs before proceeding. Stop before Agent 2.

The repository role instructions do not by themselves register five selectable
custom agents or start five LLM processes. Custom agent registration is a separate
client feature. These prompts also work in separate ordinary agent threads.
Official reference: https://learn.chatgpt.com/docs/agent-configuration/subagents.md .
Keep this project sequential even if the client supports parallel delegation.

## 1. Preparation

Set `data_prep/config.json`: crop_year, input_root, aoi and optional aoi_layer,
aoi_field/aoi_value selection. A file with several polygons selects their union
unless an explicit feature selection is given. Review source coverage for the AOI.

Agent 1 builds the crop inventory before the gNATSGO overlay and writes both into
the same preparation run folder. For a new configuration, run fresh:

```powershell
.\.venv-agentic-geoai\Scripts\python.exe individual_project/Multihazard/data_prep/run.py --stage data_prep
```

Use the final full preparation handoff for Agent 2. Check crop_inventory,
gnatsgo crop_soil_properties, hazard_readiness and per-dataset status. An unresolved
depth encoding stays blocked; a product unit label is insufficient. Hail dates
come only from local StormEvents contents, with exact matching MESH validated here.
Target temperature coverage is June-August; extra dates are accepted and preserved.
Record the actual analyzed period. Missing coverage is unknown, never zero.

The flood-depth config selects one DraftBLE JP2 scenario at a time. Agent 1
records its verified raw scale, offset and background handling before publishing
depths in feet. The watershed 07080105 1% grid stores positive depths in
hundredths of a foot. Agent 1 masks raw zero as unknown background. See
`data_prep/iowa_draftble_07080105_01pct_encoding.json` for the local verification.
Agent 2 reports `Depth >0 ft`. Agent 3 uses the existing feet bands directly and
assesses synthetic damage using depths in feet. Risk and validation use those
handoffs. Historical meter rasters and their linked reports remain auditable.

## 2. Exposure

```powershell
.\.venv-agentic-geoai\Scripts\python.exe individual_project/Multihazard/exposure/run.py --handoff "<full-Agent1-handoff.json>"
```

Review each hazard's status and return the new Agent 2 handoff. Preserve blocked
depth/hail statuses and valid zero heat separately. Do not sum dates/thresholds.

## 3. Vulnerability

Set `exposure_handoff` in vulnerability/config.json to the new Agent 2 handoff.
The four indicators follow that handoff to the exact Agent 1 inputs.

Run these commands sequentially, recording each new handoff separately:

```powershell
.\.venv-agentic-geoai\Scripts\python.exe individual_project/Multihazard/vulnerability/flood_indicator.py
.\.venv-agentic-geoai\Scripts\python.exe individual_project/Multihazard/vulnerability/drought_indicator.py
.\.venv-agentic-geoai\Scripts\python.exe individual_project/Multihazard/vulnerability/heat_indicator.py
.\.venv-agentic-geoai\Scripts\python.exe individual_project/Multihazard/vulnerability/hail_indicator.py
```

If approved flood-depth readiness is missing, the flood tool refuses calculation.
Record the reason and continue the remaining applicable indicators; never relax
the contract or reuse an old provisional flood handoff. Missing soil coverage may
also block soil indicators. Report this honestly. The generic vulnerability/run.py
is the optional damage-model tool, NOT this descriptive indicator workflow.

## 4. Exposed Crop Value

The default is `valuation_source=auto`. Agent 4 retrieves official benchmarks
directly from USDA Quick Stats when `NASS_API_KEY` or the local Git-ignored
credential file is available. For any query the API cannot resolve, it checks
saved records for the same product, year, units and geography. With no key it
reads source-cited records gathered
from USDA Quick Stats and official NASS releases. Set `valuation_source=api`
to require the API or `valuation_source=local_csv` for offline use.
Set risk/config.json exposure_handoff to the new Agent 2 handoff. With
county_boundaries unset, the script uses counties prepared by that run's Agent 1.
Review valuation_year, crop_products
and quickstats_csv_folder. Current policy is county-portion yield and state price.
Use labeled same-year national values for the identical USDA product when
`allow_same_year_national_fallback` is enabled and local benchmarks are missing.

```powershell
.\.venv-agentic-geoai\Scripts\python.exe individual_project/Multihazard/risk/run.py --report exposed_crop_value
```

Missing benchmarks retain acres and blank dollars. Put new official exports in
individual_project/Data/USDA_QuickStats. No key/network is required in local mode.
Agent 4 final CSVs omit rows with exactly zero exposed acres by default. Set
`"include_zero_exposure": true` in the selected risk config to include them.
The full audit and handoff keep these rows for downstream checks.
For explicitly selected vulnerability valuation, set valuation_basis=vulnerability
and all four matching new vulnerability_handoffs. The current adapter requires
four handoffs; if an indicator cannot be produced, report this limitation rather
than inserting an old run. This alternative may therefore remain blocked.

## 5. Validation

Update validation/config.json to the new risk_handoff and its exact parent-folder
risk_run_id. Set data_prep_config to the AOI config used. Set risk_config only
to compare against the exact valuation config used. Validation follows the run
lineage to prepared soils by default. Include only matching new
vulnerability_handoffs, reporting any unavailable ones; omit stale historical ones.
For a nondefault configuration, paths are relative to that config's folder.

```powershell
.\.venv-agentic-geoai\Scripts\python.exe individual_project/Multihazard/validation/run.py
```

Review summary.txt, checks.csv, coverage_by_crop_period.csv and dataset_coverage.csv.
INCOMPLETE is expected when coverage, benchmarks or independent GIS evidence is
missing. An internal acreage recomputation is not independent GIS verification.

## Another AOI

Change geometry/selection through configuration and repeat stages 1-5 with new
explicit handoffs. No Python edits are required for farm, county or cross-boundary
AOIs within the supported contiguous-US equal-area implementation. Availability
of source data is a separate constraint; Iowa flood inputs do not cover the nation.
Use --config with each entry point for isolated copies; keep relative paths valid.

## Offline checks

Each stage supports unittest discovery from its own folder. End-to-end examples:

```powershell
.\.venv-agentic-geoai\Scripts\python.exe individual_project/Multihazard/synthetic_pipeline.py
.\.venv-agentic-geoai\Scripts\python.exe individual_project/Multihazard/risk/synthetic_demo.py --local-csv
.\.venv-agentic-geoai\Scripts\python.exe individual_project/Multihazard/validation/examples.py --exposure-handoff "<explicit-wide-synthetic-Agent2-handoff.json>"
```

Examples are isolated and labeled synthetic. They do not establish real GRIB
encoding, live USDA availability or independent GIS verification for the pilot.

## Opt-in synthetic damage testing

This user-authorized mode reuses the optional Agent 3 damage runner and the existing
Agent 4 crop valuation. It does not replace the four descriptive indicators or
create new orchestration. Run each stage sequentially with explicit handoffs.

1. Finish Agents 1-2 normally. Preserve actual crop identification, exposed acres,
   event keys and source intensity data. Unresolved source readiness stays blocked.
2. Copy `vulnerability/synthetic_config.json` to a run-specific config. Resolve its
   `curve_library_file` to `vulnerability/curve_library_feet.json`. Set
   `intensity_strata_file` to a JSON list of spatially disjoint intensity subareas
   matching the chosen Agent 2 crop/year/hazard/period/threshold keys. Use the
   existing stratum contract described in vulnerability/agent.md, including actual
   `area_m2`, `intensity`, `metric`, `units`, `source`, `nonoverlap_verified=true`,
   and `curve_id`. Synthetic mode does not require fabricated crop stage/duration.
   The synthetic config can derive flood strata from approved native flood depths
   and Agent 2 flood footprints by setting `derive_flood_intensity_strata: true`.
   Set that option to false when supplying an explicit file. Other hazards need
   supplied strata. Missing measurements remain null. Exposure thresholds and
   band midpoints do not replace measurements.
3. Run Agent 3 using that config and the explicit Agent 2 handoff:

   `.\.venv-agentic-geoai\Scripts\python.exe individual_project/Multihazard/vulnerability/run.py --handoff "<Agent2-handoff.json>" --config "<synthetic-vulnerability-config.json>"`

4. Produce the existing exposure-basis crop valuation using that same Agent 2 run
   and matched official benchmarks (`risk/run.py --report exposed_crop_value`).
   Create a separate risk config with `vulnerability_mode: "synthetic"`,
   `vulnerability_handoff: "<new-Agent3-handoff.json>"` and
   `exposed_value_handoff: "<matching-Agent4-value-handoff.json>"`. Then run:

   `.\.venv-agentic-geoai\Scripts\python.exe individual_project/Multihazard/risk/run.py --report simulated_loss --config "<synthetic-risk-config.json>"`

5. Create a validation config with `risk_handoff: "<new-simulated-loss-handoff.json>"`
   and `risk_run_id: "<its-exact-parent-folder-name>"`. Optional `aoi_geometry`
   plus `aoi_layer`, `aoi_field`, `aoi_value` checks a selected external AOI.
   Otherwise the actual Agent 2 AOI geometry is used. Then run:

   `.\.venv-agentic-geoai\Scripts\python.exe individual_project/Multihazard/validation/run.py --report simulated_loss --config "<synthetic-validation-config.json>"`

Paths in configs resolve relative to the config file. CLI outputs identify the new
handoffs; do not use historical/latest pointers to select them. The new synthetic
damage reports never update production latest pointers. A separate normal
exposure-value report retains its existing pointer behavior.

Library test assumptions (all configurable, NOT scientific damage thresholds):

| Hazard | Metric / units | S=0 threshold | S=1 threshold | Curve ID |
|---|---|---:|---:|---|
| Flood (`flood` or `flood_depth`) | depth / ft | 0 | 6.56168 | synthetic-flood-square-v2 |
| Extreme heat (`heat` or `extreme_heat`) | daily_tmax / C | 35 | 45 | synthetic-heat-square-v1 |
| Drought | USDM_category / D0-D4 ordinal index | 0 | 4 | synthetic-drought-square-v1 |
| Hail | MESH_hail_size / mm | 0 | 100 | synthetic-hail-square-v1 |
| Hurricane | one_minute_sustained_wind / mph | 74 | 157 | synthetic-hurricane-square-v1 |

S=clamp((intensity-low)/(high-low),0,1); D=S^2, separately for each intensity
stratum before area weighting. D0=0 is only an arbitrary test encoding, not a claim
of no drought effects. A valid physical zero is distinct from missing coverage.
The flood ceiling is the feet equivalent of the original 2 m assumption. Supply
external strata in the configured curve units. Honor source masks/NoData and use `nodata_values` for additional
source sentinels. Do not apply hurricane curves to thunderstorm/strong/high wind;
the current spatial preparation/exposure workflow does not derive hurricane wind
footprints automatically. If no qualifying intensity/footprint is supplied, it
remains unavailable. Synthetic mode adds no hurricane evidence.

Outputs retain actual crop/acreage, original intensities in
`intensity_assessments.json` and risk `intensity_strata_json`, response provenance,
curve ID, synthetic_data and assessment_status. Risk writes `simulated_loss.csv`
and handoff.json. Loss = compatible complete exposed crop value * D; partial
damage or economic coverage remains null. Varying geographic values combined with
varying damage need spatial stratum valuation. No nested-threshold, repeated-event
or multi-hazard loss total is produced. No simulation output may support real-world
insurance recommendations. Fractions are engineering assumptions, not crop science.

The library adapter preserves the existing sourced-curve interface. Later use
`vulnerability_mode: "validated"` and applicable crop-specific `curves` entries
with published evidence, matching metric/units/stage/duration and reviewed
applicability. Keep the same intensity-strata and area-weighted handoff contract;
the explicitly synthetic risk report continues to require synthetic inputs.

Repeatable new damage-path smoke test (all five hazards; fabricated Agent 2-compatible
inputs and benchmark responses, not a new real-data run):

`.\.venv-agentic-geoai\Scripts\python.exe individual_project/Multihazard/vulnerability/synthetic_demo.py`

It runs the actual Agent 3 runner, existing Agent 4 valuation, simulated-loss report
and Agent 5 audit, including missing/wrong-unit/partial/zero/unavailable cases.
Outputs are isolated under `outputs/multihazard/synthetic_damage/<run>/`.
Run the existing `synthetic_pipeline.py` separately for the established Agents 1-4
spatial regression on two AOIs. Neither test validates real source availability,
crop-specific science or independent GIS accuracy. Agent 5 retains INCOMPLETE even
when all internal arithmetic checks pass; failures remain FAIL.

## Resume for an all-crop intensity report

Use explicit paths for the selected county and crop year. Run these stages in
sequence. Rerun only an affected indicator if it fails lineage reconciliation.

```powershell
python individual_project/Multihazard/vulnerability/intensity_exposure.py --exposure "<Agent2 JSON>" --flood "<flood indicator JSON>" --hail "<hail indicator JSON>" --heat-split 100 --output "<new Agent3 directory>"
python individual_project/Multihazard/risk/intensity_value.py --handoff "<Agent3 intensity JSON>" --benchmark-handoff "<saved Agent4 JSON>" --benchmarks "<original benchmark CSV>" --output "<risk directory>/exposed_crop_value_by_intensity.csv"
python individual_project/Multihazard/validation/intensity_check.py --handoff "<risk directory>/exposed_crop_value_by_intensity.handoff.json" --output "<risk directory>/exposed_crop_value_by_intensity.validation.json"
```

For reviewed crop overrides, append the editable benchmark CSV to the
`--benchmarks` list and supply `--override-crops` followed by the relevant crop IDs.
