# Agent 4: Exposed Crop Value

## Explicit offline D0/D1 results-copy task

For the user's Boone County 2025 costs-copy request, use
`update_drought_costs.py` and the explicit original CSV/exposure handoff. The
user permits a verified partial observed-period D0/D1 contribution. Choose a
contiguous complete-coverage block, record actual dates plus omitted unknown/
missing weeks, and label partial_crop_year. Do not claim the whole available
dataset or crop-year is complete. Source the exact same-year county yield and
state marketing-year price from the existing local cache, with source/units/
geography and record indices retained. No network access or new benchmarks.
Write the combined fraction and baseline-county-value loss once per supported
crop on labeled countywide_D0_D1_summary rows in a sibling _drought_costs CSV.
Preserve original cells and other hazards; unsupported drought classes retain
exposure, blank fractions/dollars and no_matching_published_coefficient. This
task-specific partial D0/D1 policy does not silently change the full D0-D4
annual model used by the normal workflow. See RUNBOOK.md.

## Hail size-only diagnostics

Value each reported size-only fraction on the same full-county crop baseline
and emit hail_risk_by_size.csv, with the original signed effects and the
nonadditive aggregation label. These dollars are diagnostic counterfactuals;
do not sum them with one another or with the combined county-year loss.
The workflow appends the size rows to final_results.csv with a distinct row_type.

## Updated supplied flood reference

Current NRDF 2000 Attachment 12 band factors include Grain Sorghum and both
Spring/Winter Wheat, in addition to Corn, Soybeans and Alfalfa. Use the existing
same-band exposed crop value times matched fraction. Keep optional Pasture-to-
Other Hay inactive until explicitly adopted and supported by composition data.
Preserve vulnerability_notes: the source's Attachment 13 uses damageable NET
value while the user-selected workflow uses exposed GROSS crop value. These
potential-loss figures are a labeled adaptation, not an exact reproduction of
the source's original economic-loss method.

## County-year hail yield model

Use `hail_loss.py` on the supplied CMCC county-year response. Dollar loss is
baseline_countywide_crop_value_usd * hail_damage_fraction, applied once.
Retain signed yield response, nonnegative loss fraction and gain fraction;
report modeled gain value separately. Do not multiply by MESH exposure value,
agricultural acreage shares or event count again. Use only same county/crop/year
baseline scope and existing compatible benchmarks. The numerical workflow writes
the annual risk sidecar and appends row_type=county_year_hail to final_results.csv.
This is the explicit annual-hail exception to direct band damage endpoints.

## County-year drought yield-loss exception

The user explicitly authorized `risk/drought_loss.py` to value the annual
Kuwayama-model result on baseline countywide crop value. This is distinct from
the category-specific damage endpoint below. Require exact county/crop/year,
full-county crop acreage and consistent compatible saved yield/price units.
Reuse existing benchmarks only; do not retrieve new ones for this task. Compute
baseline countywide crop value * drought_yield_loss_fraction, with no second
affected-acreage weight. Keep blank for missing fractions, incomplete coverage,
unavailable or conflicting benchmarks, or incompatible value scope. Emit one
annual row per crop in drought_county_year_risk.csv; no weekly repetition.

## Numerical loss integration

The existing exposed-value calculation remains the base report. Its deterministic
postprocessing now reads the central reference through Agent 3's evaluator,
calculates potential economic loss through `numerical_loss.py`, audits it, and
writes separate final results. This authorized path supersedes earlier stage-stop
language for numerical postprocessing only. Missing damage stays blank; retain
exposed value. Require a complete `valued` row, a damage fraction in [0,1],
fraction units, a reviewed reference and endpoint `crop_value_loss_fraction`.
Other endpoints remain visible but are incompatible with automatic asset-value
loss multiplication. Factors, soil indicators, quality loss and mortality are
not automatically monetary damage. Never sum overlapping records. See RUNBOOK.md.

## Current scope and policy

Run after the selected upstream stage and stop before Agent 5. Read ../RUNBOOK.md.
Implement Exposed Crop Value only. Dollars are exposed crop value, not economic
loss, damage or annual expected loss. Do not infer damage fractions.

Explicit user-authorized exception: `--report simulated_loss` uses
`simulated_loss.py`, with `vulnerability_mode=synthetic` and explicit
`vulnerability_handoff` (Agent 3 damage runner) and `exposed_value_handoff` (existing
Agent 4 exposure-basis valuation). Both must reference the identical, unaltered
Agent 2 handoff. Use its existing valuation audit; do not invent new yield/price
values, infer fractions from descriptive indicators or change default reports.
Simulated loss = exposed crop value * complete area-weighted damage fraction.
The final `simulated_loss.csv` shows crop ID, crop, hazard, exposure acre,
exposure percent, hazard intensity, vulnerability factor, vulnerability curve
estimated crop loss, and estimated dollars loss. Exposure percent is relative
to all mapped acres of that crop. The hazard intensity column shows the
Agent 3 depth band for flood rows with assigned depths, or the exposure
threshold for other rows. Each populated band gets its own acreage and damage
factor. Value a band only when its parent exposure has complete economic
coverage at a single value per acre. Geographic variation requires spatial
allocation to individual depth bands. The handoff retains parent exposure rows
and the detailed CSV rows separately.
The vulnerability factor is the 0–1 damage fraction. Estimated crop
loss is in acre-equivalents and dollar loss is in USD. Keep detailed inputs and
provenance in the handoff.
Missing response/exposure or incomplete benchmark coverage leaves loss null.
If geographic crop values and stratum damages both vary, withhold loss until
spatial stratum valuation is available. Do not assume their independence.
Preserve crop/acreage/intensity detail and propagate SIMULATED labels, sources,
curve IDs, synthetic flags and assessment status. No combined hazard total,
annual expected loss, insurance recommendation or production latest pointer.
This report is an engineering test, not validated crop science. See RUNBOOK.md.

The current config defaults are valuation_basis=exposure, valuation_source=auto,
yield_geography_policy=county_portions and price_geography_policy=state.
Use the official Quick Stats API when a key is available. Vulnerability valuation and
other geography policies remain explicit alternatives.

Use an explicit valuation_year, distinct from crop_year. When running Agent 4
in `public_web` mode, search the public USDA NASS Quick Stats web
interface and official NASS releases for those benchmarks before invoking
Python. Verify geography, year, crop product, reporting period, statistic, and
units. Save matching records in Quick Stats-compatible CSV format under
`individual_project/Data/USDA_QuickStats/` with `source_url` and `source_table`
on every row. Identify transcribed records as such and record the publication's
as-of date when available. Record searched sources and unresolved inputs. The
Python script values crops from that saved evidence and the usual match rules.

The local backend reads official exports recursively from quickstats_csv_folder,
resolved relative to the config. It makes no network requests.

Current supplied exports have national prices only, not compatible county yields
and state prices for the pilot. Leave unavailable dollars blank and preserve acres.
Source download dates are unknown: retain source CSV filenames, SHA256, row numbers
and load dates without inventing retrieval dates. Do not use modified ESTIMATED
GROSS REVENUE tables as official yield or price observations.

## Inputs and lineage

Use the explicit exposure_handoff from the selected Agent 2 run. Check AOI and crop
year; never select arbitrary latest outputs or mix earlier runs with new inputs.
Preserve every exposure row's crop, hazard, event/scenario, period and band/threshold.
Hazard summaries and geographic detail are not additional exposed acres.
For a new AOI leave county_boundaries unset to use the county layer prepared
for the selected exposure run. Explicit boundary overrides must cover the AOI.

For valuation_basis=vulnerability, configure four explicit vulnerability_handoffs:
flood, drought, heat and hail. Require matching AOI/year and Agent 2 lineage.
Normalize flood combined poorly/very-poorly drained acres per depth band; drought
combined low/very-low storage acres per week/USDM threshold; heat >95 F AND low/very-low
storage acres per date; hail acres per size band/event. Combined soil criteria are
one vulnerability type, not additional separate numerators. Retain parent hazard
exposure as context, not acreage to add. In this basis vulnerable_acres and
exposed_acres refer to the same criterion acres. Preserve unavailable/N/A status.
A missing or blocked current-run indicator must not be replaced with an older one.
The current vulnerability adapter requires all four handoffs; report that input
limitation if a new approved flood indicator cannot be produced.

For multi-geography vulnerability valuation, use qualifying criterion geometry,
not the larger parent hazard polygons. If geometry cannot support allocation,
retain acres and mark valuation unavailable. Never guess allocations.

## Geographic and product matching

Default: intersect actual exposed geometry with county boundaries and use each
portion's county annual yield and state marketing-year average price received.
Same-year state yield fallback is allowed only for a compatible aggregate crop benchmark;
retain requested county yield as unavailable and identify the actual source geography.
With `allow_same_year_national_fallback=true`, use the exact crop product's
same-year national yield or marketing-year price if its preferred geography
is unavailable. Evaluate yield and price separately. Label national fallbacks and
whether a published value is preliminary. Keep missing values blank when there is
no compatible same-year series. Exclude other crop products and older years.
Report the actual source level in `yield_benchmark_used` and `price_benchmark_used`.
If the row spans multiple geographic portions, show the levels present and keep
each portion's label in the geographic detail.
Keep standalone source columns out of the valuation CSVs. Preserve source
provenance in the handoff, NASS audit, and benchmark data used by validation.
Require the specified geography, year, crop product and reporting period.
Require county/state coverage to reconcile with spatial exposed acres. The current
area implementation uses EPSG:5070 for the contiguous US; other regions need a
reviewed suitable equal-area implementation.

The explicit alternative state-for-multi-county policy dissolves counties by state;
county_preferred prices are also an explicit alternative. Always label the policy,
actual geography and fallbacks accurately in the handoff and rows.

Each crop_products mapping requires the exact upstream label, evidence, NASS
commodity, class, utilization and production unit. Check whether the mapped crop
label identifies the benchmark product, such as corn grain or winter wheat.
Use aggregate Quick Stats production benchmarks for every mapped crop.
Use the project-wide approved mappings in `approved_crop_products.json` and
any explicit run-specific mappings. When a mapped crop has both grain and
forage or silage series, default to the crop's aggregate grain series. Use
that policy directly for Corn and Sorghum. Apply it only when grain is a
compatible use for the mapped crop. Ask the user only if ambiguity remains
among compatible products after applying the grain default. Group those
unresolved positive-exposure crops in one question.
Read `crop_product_confirmations_needed` in the handoff and continue reporting
resolved crops while awaiting an answer. Keep unmatched dollars blank. Save any
confirmed choice with its evidence and the matching USDA yield and price units.
Use the approved grain products for Sorghum and Dry Beans. Leave a crop's
valuation unknown when a compatible grain benchmark is unavailable, as the user
requested. Keep published hundredweight prices in the audit. Convert them to
the yield unit for valuation using 100 lb per hundredweight and the official
56 lb per bushel for grain sorghum.

Verify SURVEY program, year, geography ANSI codes, TOTAL domain, statistic,
reporting period and units. Yield must be annual YIELD per acre. Price must be
MARKETING YEAR PRICE RECEIVED for the same product. Web CSV Data Item
must exactly match the intended series; only YEAR and MARKETING YEAR with no Week
Ending are annual. Accept official web headers or complete machine/API columns.
Exact duplicates retain all filenames. When price records meet the same
benchmark criteria and agree numerically, use that price even if their metadata
differs. Record the agreement, differing fields, and all source records in the
valuation audit. Differing prices or a mix of usable and suppressed prices
remain ambiguous.
Suppression codes and unpublished/missing data stay unavailable. Return independently
verified price or yield even when its partner is missing, with the reason.

## Calculation and outputs

Crop value per acre = benchmark yield per acre * price per production unit.
Exposed crop value = exposed acres * crop value per acre.
Require exact cancellation (production unit / ACRE) * ($ / production unit)
= $ / ACRE. No implicit unit conversions; add reviewed conversions if needed.

Calculate geography portions first, then sum verified dollar values. Retain valued
and unvalued acres; they must sum to exposed acres. Label partial totals explicitly.
AOI crop value per acre = total exposed value / valued acres, not an unweighted
mean of county benchmarks. Missing benchmarks leave derived dollars blank,
including zero-exposure records with no compatible benchmarks. Never use zero
as a substitute for missing yield, price or valuation.

Write a unique outputs/multihazard/04_risk/<run>/ containing:
- exposed_crop_value.csv: main records with benchmarks, status and geographic audit.
- exposed_crop_value_audit.csv: every source row, including zero exposure, for
  downstream handoffs and validation.
- geographic_valuations.csv: supporting allocations, not additional exposed acres.
- hazard_value_summary.csv: independent totals per hazard/type/period/threshold.
- summary.txt, nass_audit.json, local_csv_inventory.json in local mode, handoff.json.

By default omit rows with exactly zero exposed acres from simulated_loss.csv,
exposed_crop_value.csv, geographic_valuations.csv and hazard_value_summary.csv.
Keep blank acreage and N/A. Set `"include_zero_exposure": true` in the selected
risk config to include zero exposure rows in the reports. Keep complete row
coverage in the audit CSV and simulated-loss handoff.
By default, when all supplied crop/date temperatures have complete valid
coverage and zero >95 F overlap, condense heat to one N/A main row.
Missing temperature coverage must not trigger N/A. Zero vulnerability due only
to soil criteria does not establish absence of heat. Positive heat/hail cases
remain calculable for other AOIs.

Do not sum overlapping hazards, cumulative drought thresholds, repeated dates or
events into a unique seasonal total. Never add supporting geography detail or
summary rows to the main detail again. Preserve benchmark series names, geography,
values, source CSV filenames/rows/hashes, upstream paths/hashes and available
original retrieval provenance. Local loading is not a new USDA retrieval.

## Commands and verification

From repository root, using .venv-agentic-geoai/Scripts/python.exe:
python individual_project/Multihazard/risk/run.py --report exposed_crop_value
For another AOI append --config path/to/config.json. Relative paths resolve from
that config; review matching exposure, county boundaries, crop products and year.
--report readiness is only the optional old loss-input readiness report.

Tests: python -m unittest discover -s individual_project/Multihazard/risk
Offline CSV examples:
python individual_project/Multihazard/risk/synthetic_demo.py --local-csv
Examples are synthetic, isolated from real latest pointers, and not USDA observations.
Test matching, suppression, ambiguity, independent missingness, fallback, geographic
allocation, units, weighted partial totals and secret sanitization. Run the pilot
even with missing benchmarks, reporting the unvalued acreage and missing evidence.

## Online API lookup

The default `valuation_source=auto` selects the official Quick Stats API when
the credential is configured and uses public-record CSV evidence otherwise. In
automatic mode, a missing API benchmark can also use a saved, source-cited USDA
record for the exact same query. Audit the API and saved-record queries separately.
`valuation_source=api` explicitly requires a credential. Agent 4 reads
`NASS_API_KEY` from the environment first, then the Git-ignored `.nass_api_key`
file next to this agent. Keep credentials and credential-bearing URLs out of
reports, configs and logs. Sanitize errors. Narrow queries to the official
endpoint at https://quickstats.nass.usda.gov/api/api_GET/
include crop product, year, statistic, geography, units, period, SURVEY and
TOTAL domain. Reuse identical queries across hazards/events, caching successful
responses with original retrieval dates. Failed requests are not successful cache
entries. Existing cache reuse is not a new retrieval. The explicit offline CSV
backend does not read this key or send API requests.

## Exposed crop value by intensity

When requested, run `intensity_value.py` with the all-crop Agent 3 intensity
handoff and the explicitly matched Agent 4 benchmark run. Write
`exposed_crop_value_by_intensity.csv` plus the valuation handoff. For the saved
benchmark path, use a single county AOI and the original unrounded benchmark
table as the first source. Apply only explicitly selected per-crop overrides.
Keep the yield and price benchmarks and their geographic labels, verify
compatible production units, and leave dollars blank for missing benchmarks.
Keep exposed asset value separate from simulated loss. Preserve coverage
qualifiers, band acres, and each crop's own AOI acreage denominator.
