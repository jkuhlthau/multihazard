# MultiHazard workflow

## Current county correction for the hail rerun

The user corrected the active hail task to Story County, Iowa (19169). Use
vulnerability/story_county_2025_hail_5bands.json, which pins the Story exposure
20261128T040219Z_6d35aa and follows its exact preparation parent. Its expected
county guard must reject another county's handoff. Include every approved saved
Story event, not the single Boone event. Boone-specific files remain historical
and must not be selected for this task. Preserve existing other-hazard results.

## Hail results by individual size

Future spatial MESH runs also use the five inch cutoffs [0,0.5,1,1.5,2]
in vulnerability/config.json. Preserve these bands through Agent 4 and final
CSV generation; historical three-band configs are not current defaults.

The user requires the five published hail size categories to appear separately,
not only combined county-year results. `hail_yield_loss.size_breakdown` emits
five size-only effects per supported crop, preserving event counts, frequency,
printed coefficient/beta, uncertainty and signed effect. The normal workflow
writes hail_results_by_size.csv and appends row_type=county_year_hail_size in
final_results.csv. Size-only effects set other size regressors to zero; their
fractions/dollars are nonadditive diagnostics, not allocated pieces of total loss.
Retain aggregation_role=nonadditive_size_diagnostic_do_not_sum. Only the size
log contributions sum to the combined log effect. Keep the combined annual row
and all original MESH exposure rows; do not substitute MESH band acres for counts.

## Current supplied flood-depth fractions

The user supplied NRDF January 2000 Attachment 12 (PDF p.54). The editable
reference now has active exact five-band mappings for Corn (1), Grain Sorghum
(project Sorghum 4), Soybeans (5), Spring Wheat (23), Winter Wheat (24) and
Alfalfa (36). These new Wheat values supersede the earlier hold tied to a
different NRCS table that lacked Wheat. No Sweet Corn substitution. Pasture
is recorded only as an inactive optional proxy for grass-dominant Other Hay
(37), requiring explicit adoption and composition evidence. Preserve the prior
inactive records/snapshots without duplicate active matches. Source note:
Attachment 13 uses damageable NET value; this user-selected workflow applies
the fractions to exposed GROSS crop value. Carry that adaptation and citation
through vulnerability_notes in the results; do not claim exact source-economic
method replication. See vulnerability/nrdf2000_flood_source_review.json.

## Active supplied county-year hail model

The user explicitly authorized implementing the supplied CMCC RP0271 Figure 3
hail coefficients, not leaving the candidate inactive. Agent 1's local helper
`data_prep/hail_frequency.py` owns report-size/count readiness. Agent 3 uses
`vulnerability/hail_yield_loss.py`: April-September county EVENT_ID counts by
reported inch-diameter band, normalized per 100 square miles of full county area,
with published coefficients divided by 100. Preserve signed yield changes and
separate nonnegative damage/gain components explicitly. Agent 4 applies the
county-year damage fraction to baseline full-county crop value once. Do not apply
it to MESH exposed-band value. The normal numerical workflow appends labeled
county_year_hail rows to final_results.csv and preserves original detail records.
Only Corn/Soybeans have coefficients; Sweet Corn stays separate. Preserve missing
or malformed report data as unavailable; reported-event estimates do not verify
actual field injury or absence of unreported hail. See RUNBOOK.md.

## User-supplied county-year drought yield model

The current assessment is Story County (19169), not Boone County. Agent 3 now
includes `vulnerability/drought_yield_loss.py` and its explicit user-supplied
Kuwayama et al. (2019), DOI 10.1093/ajae/aay037 model file. No coefficient or
dataset retrieval is authorized for this task. See RUNBOOK.md's county-year
drought section. Use October(previous year)-September(crop year), exclusive
categories and one all-crop county agricultural denominator. Do not multiply
the modeled county-year fraction by affected acreage a second time. Corn and
Soybeans only; Sweet Corn and the other unsupported classes retain exposures
and blank fractions. Missing weeks, coverage or acreage withhold the fraction.
Keep this annual response separate from weekly exposure and flood damage rows.

## Source tracking for the user's future paper

Preserve citation/provenance details as work proceeds; the user does not need a
bibliography or citation export now. For every new dataset, benchmark, numerical
response or methodological rule, retain the source title/provider, supplied URL
or DOI, publication/version/year when known, table/page/section, applicable
crop/hazard/units/conditions, and the exact local input/handoff that uses it.
Record original retrieval dates only when evidenced; distinguish a later source
consultation or local load from the original download. Keep unknown metadata
explicitly unavailable. Preserve recorded hashes and run-specific reference
snapshots. Distinguish primary sources from secondary citations (e.g. NRCS
Table 27 credits NRDF 2000, which has not been independently retrieved).
Document user decisions, source discrepancies, transformations and applicability
limits beside the relevant reference or handoff. Do not silently replace source
values. Use the existing vulnerability reference, source-review JSON and stage
handoffs/audits; do not research new vulnerability relationships or generate a
paper bibliography unless requested. These records should support a later
citation export without treating missing metadata as verified facts.

## Numerical vulnerability integration (current workflow)

The user has authorized numerical infrastructure and sequential enrichment through
validation and final results. Use `vulnerability/vulnerability_reference.csv` as
the central user-owned source. Do not research, download, generate or assume
numerical vulnerability factors, curves or damage fractions. Template values stay
blank. Existing synthetic tools remain opt-in and are not used by this path.
Follow RUNBOOK.md's numerical integration section. Reuse explicit exposure/value
handoffs, preserve original outputs, and never select arbitrary latest pointers.
Agent 3 reads the reference; Agent 4's normal valuation automatically runs the
numerical enrichment/audit/final-results tools unless explicitly disabled. This
authorized deterministic postprocessing supersedes earlier stop-before-Agent-5
wording for this path only; it does not launch LLM agents or spatial upstream runs.
Missing/incompatible parameters leave loss blank and do not stop other rows.
Vulnerability factors and descriptive indicators are never damage fractions.

The user's workflow is sequential: data prep, exposure, vulnerability, risk,
then validation. Work on one authorized stage at a time. Do not start later
stages or spawn agents automatically.

Check the selected stage's final handoff and surface any consequential
blocker or missing input in the user conversation. If a decision is needed
to retry, supply data, or continue with partial coverage, ask explicitly and
wait before taking the affected next action. Preserve progress on work that
does not depend on that decision. A Python exit code or a status in JSON alone
does not notify the user.

Read `RUNBOOK.md` for fresh-run handoff wiring before execution. Each stage's
`AGENTS.md` loads its detailed `agent.md`. Existing config handoffs identify
historical pilot runs, not results from a future run. Update explicit paths only
after the selected preceding stage completes; never select arbitrary latest pointers.
Use `.venv-agentic-geoai/Scripts/python.exe` from the repository root.
Report area in acres in all agent CSV outputs. Keep square-meter measurements
in handoffs and GIS data for calculation and audit.
Use feet for physical flood depths, exposure thresholds and depth bands.

For data preparation, read and follow `data_prep/agent.md` before invoking tools.
Agent 1 owns flood units/encoding/background normalization and local hail-date
matching against MESH product/time metadata. It publishes canonical physical
rasters and preparation_readiness evidence; Agents 2/3 consume that contract
and check AOI/year/lineage/artifact integrity rather than repeating source analysis.
Use `data_prep/config.json` for source paths and the supplied AOI. Keep original data and
the older Insurance workflows unchanged. Write new results to separate run
folders under `../outputs/multihazard/01_data_prep/`.

An agent instruction file defines the Codex role; the Python runner provides
deterministic tools. Do not claim the runner launches five autonomous LLM agents.

For Agent 2, read `exposure/agent.md`; use `exposure/config.json` and an explicit
Agent 1 handoff. Keep all Agent 2 code/tests in `exposure/` and outputs under
`../outputs/multihazard/02_exposure/`. Do not start Agent 3 automatically.

For Agent 3, read `vulnerability/agent.md`. The requested flood indicator is
crop acreage on poorly or very poorly drained soil within each flood-depth band,
and its percentage of that crop's flooded acreage in the same band. This descriptive
indicator needs no damage curve. Drought susceptibility uses gNATSGO upper-100-cm
available water storage within each weekly crop/USDM threshold overlap, with
documented descriptive storage classes; follow its source and caveats in agent.md.
Heat vulnerability is the user-defined intersection of crop area, daily Tmax
strictly above 95 F, and low/very-low soil-water storage. Implement and test
positive heat cases even if the current AOI has no qualifying heat; use explicit
matching handoffs for new AOIs. See vulnerability/agent.md for denominators.
Hail uses crop acreage/percentage by user-selected MESH size bands and local-report
event dates only. Follow vulnerability/agent.md for report-driven N/A, missing-data
handling, exact-date raster verification and synthetic positive-event tests.
Damage estimates, if separately requested, require
intensity information and sourced crop-specific response models; never invent damage fractions.
The user has explicitly authorized an opt-in synthetic damage testing exception:
follow vulnerability/agent.md and RUNBOOK.md. Use measured intensity strata with
the labeled synthetic square library; never present its assumptions as crop science
or use results for insurance recommendations. Default descriptive workflows stay unchanged.
Keep files in `vulnerability/` and outputs under `../outputs/multihazard/03_vulnerability/`.
Use an explicit Agent 2 handoff and do not start Agent 4 automatically.

For Agent 4, read `risk/agent.md`. The user has authorized starting risk setup.
The first implemented report is Exposed Crop Value, consuming Agent 2 exposure
rows and county geometry with official NASS benchmarks. Follow risk/agent.md;
do not require damage fractions for this report or equate it with economic loss.
The earlier readiness tool remains optional. Keep Agent 4
code/instructions/config in `risk/` and outputs in `../outputs/multihazard/04_risk/`.
Preserve N/A and unknown values; do not start Agent 5 automatically.

Agent 5 is now authorized by the user. Follow `validation/agent.md`; audit explicit
run IDs and actual AOI geometry, preserve unknown coverage, and separate internal
recalculation from independent GIS spot-checks. Do not alter upstream results.

For the explicitly requested offline Agents 1-4 regression, run
`python individual_project/Multihazard/synthetic_pipeline.py`. It creates isolated
synthetic inputs and nested output roots under outputs/multihazard/synthetic_pipeline,
runs the actual tools sequentially for two AOIs, and mocks only external API I/O.
The internal runners accept an optional output_root for isolation; CLI production
defaults remain unchanged. Agent 1 output roots must remain inside the normal
multihazard output tree. Preserve live latest pointers and label all examples.
The fixture does not validate live GRIB encoding or real USDA series availability.

Agent 4 uses Agent 2 exposure acres and retrieves benchmarks from the official
USDA Quick Stats API when a local credential is available. Follow risk/agent.md
for public-source evidence and offline CSV alternatives.
