"""Original publication diagram of the reviewed MultiHazard methods.

Run with the project's .venv-agentic-geoai Python. This file only draws the
diagram and writes its review report; it never imports or runs the assessment.
Labels, layout, colours, and the review findings below are editable.
"""
from __future__ import annotations

import argparse
import hashlib
import json
from pathlib import Path

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
from matplotlib.patches import Rectangle, FancyArrowPatch
from matplotlib.path import Path as MplPath


REVIEW_DATE = "2026-12-06"
INSPIRATION = "https://www.nature.com/articles/s41467-026-76197-w/figures/7"
ARTICLE = "https://doi.org/10.1038/s41467-026-76197-w"
BASE_NAME = "MultiHazard_Methodology"
FONT = "Times New Roman"
COLORS = {
    "ink": "#28343C", "line": "#5F6D76", "boundary": "#9BA4AA",
    "input": "#F6F7F8", "prep": "#ECF2F6", "exposure": "#EDF4F0",
    "vulnerability": "#F9F3E5", "risk": "#F7EEE7", "validation": "#F0EDF5",
    "conditional": "#FBF1E1", "warning": "#97692D", "output": "#F1F3F4",
}
COL_X = [2.04, 5.79, 9.54, 13.29]
COL_W = 3.38
CENTERS = [x + COL_W / 2 for x in COL_X]

# Evidence paths are relative to the repository. Lines are included in the
# review findings; snapshots and status values describe this reviewed case.
M = "individual_project/Multihazard/"
O = "individual_project/outputs/multihazard/"
P = O + "01_data_prep/20261128T034627Z_3ffed3/handoff.json"
E = O + "02_exposure/20261128T040219Z_6d35aa/handoff.json"
N = "20261205T004813Z_numerical_64e381"
V = O + "03_vulnerability/" + N + "/"
R = O + "04_risk/20261128T173209Z_5b1164/"
F = O + "06_final_results/" + N + "/"
Q = O + "05_validation/" + N + "/"
CLEAN = O + "06_final_results/Story_County_2025_Risk.csv"
NOTEBOOK = O + "06_final_results/Story_County_2025_Figures.ipynb"

EVIDENCE_PATHS = [
    M + "AGENTS.md", M + "RUNBOOK.md", M + "numerical_workflow.py",
    M + "completed_run_numerical.json",
    *[M + s + "/" + f for s in ["data_prep", "exposure", "vulnerability", "risk", "validation"]
      for f in ["agent.md", "AGENTS.md", "config.json", "run.py"]],
    M + "data_prep/readiness.py", M + "data_prep/prepare.py",
    M + "data_prep/hail.py", M + "data_prep/hail_frequency.py",
    M + "data_prep/crops.py", M + "data_prep/soil_attributes.py",
    M + "data_prep/iowa_draftble_07080105_01pct_encoding.json",
    M + "vulnerability/reference.py", M + "vulnerability/vulnerability_reference.csv",
    M + "vulnerability/flood_indicator.py", M + "vulnerability/drought_indicator.py",
    M + "vulnerability/heat_indicator.py", M + "vulnerability/hail_indicator.py",
    M + "vulnerability/intensity_exposure.py", M + "vulnerability/drought_yield_loss.py",
    M + "vulnerability/hail_yield_loss.py", M + "vulnerability/drought_yield_model.json",
    M + "vulnerability/hail_massetti_2015_model.json",
    M + "vulnerability/nrdf2000_flood_source_review.json",
    M + "vulnerability/story_county_2025_hail_5bands.json",
    M + "risk/exposed_value.py", M + "risk/intensity_value.py",
    M + "risk/numerical_loss.py", M + "risk/drought_loss.py",
    M + "risk/hail_loss.py", M + "risk/update_drought_costs.py",
    M + "validation/numerical.py", M + "validation/drought_yield.py",
    M + "validation/hail_yield.py",
    P, E, O + "03_vulnerability/20261128T035716Z_e04f70/handoff.json",
    O + "03_vulnerability/20261205T011653Z_d343dc/handoff.json",
    O + "03_vulnerability/story_2025_intensity/handoff.json",
    R + "exposed_crop_value_by_intensity.handoff.json",
    R + "exposed_crop_value_by_intensity.csv", R + "handoff.json",
    V + "handoff.json", V + "vulnerability_reference.csv",
    V + "drought_yield_loss.csv", V + "drought_yield_loss.handoff.json",
    V + "drought_weekly_agricultural_shares.csv",
    V + "hail_county_year_vulnerability.csv", V + "hail_county_event_audit.json",
    Q + "handoff.json", Q + "drought_yield_validation.json", Q + "hail_yield_validation.json",
    F + "handoff.json", F + "final_results.csv", F + "hail_county_year_results.csv",
    F + "drought_county_year_results.csv", CLEAN, NOTEBOOK,
    O + "06_final_results/Story_County_2025_Figures/Figure_3_Potential_Economic_Loss_plot_data.csv",
]

DATASETS = [
    ("Study area", "Story County, Iowa, GEOID 19169; selected US_County_Boundaries.geojson geometry; boundary vintage not verified."),
    ("Crops", "USDA NASS 2025 Cropland Data Layer, local 2025_10m_cdls.tif, 10 m; 22 mapped crop classes; not surveyed fields or proof of crop presence on every event date."),
    ("Soils", "USDA NRCS gNATSGO local 2026-10-01 package, 30 m map-unit raster plus property tables; drainage and aws0100wta (upper-100-cm available water storage). Not measured 2025 soil moisture."),
    ("Flood depth", "Iowa DNR / Iowa Geodata 07080105_DraftBLE_Depth_01pct.jp2; 1% annual-chance modeled scenario. Positive stored values *0.01 yield feet; raw zero masked as unknown background. Not observed 2025 inundation."),
    ("FEMA", "FEMA NFHL S_FLD_HAZ_AR, local snapshot filename 2026-09-27; SFHA_TF=T applied to 2025 crop footprints; separate exposure, not a depth-damage estimate."),
    ("Heat", "NOAA NCEI nClimGrid-Daily, ncdd-202506/07/08-grd-scaled.nc; NetCDF institution/title metadata checked; daily Tmax in degrees Celsius, native 1/24-degree grid; 92 June-August 2025 days. No downscaling or hourly exposure reconstruction."),
    ("Drought", "Weekly USDM national drought-area polygon shapefiles in Data/2025_USDM. Agent 2 uses D0+ to D4+ cumulative thresholds; county-yield model converts to exclusive categories. 2025 source releases do not supply the complete Oct 2024-Sep 2025 model window."),
    ("Mapped hail", "NOAA MRMS MESH_Max_1440min_00.50 GRIB2 rasters, mm; verified report-driven UTC event windows. Corrected Story County branch has five saved event dates and five diameter bands."),
    ("Reported hail", "NOAA NCEI Storm Events 2025 details CSV, local version c20261119; county-assigned unique EVENT_ID, reported diameter in inches; eight April-September Story County reports in the saved county-year model."),
    ("Valuation", "USDA NASS Quick Stats / saved source-cited USDA records. Existing Corn baseline: county yield 204 BU/acre, state price $4.10/BU; Soybeans: same-year state yield fallback 63.5 BU/acre, state price $10.50/BU. Crop/year/product/units and fallback geography retained."),
]

FINDINGS = [
    ("D01", "Stale factual instruction: heat overlap", "vulnerability/agent.md:254-259 states no >95 F overlap in June-August 2025. The selected exposure uses strict Tmax >35 C and the clean Story CSV has positive heat exposure for 14 crop rows on 2025-06-22 (Corn 8,056.48 acres; Soybeans 6,105.08 acres).", "Diagram shows the implemented threshold and actual saved footprint; does not repeat the stale no-heat statement. Evidence: exposure/run.py:240-265; " + CLEAN),
    ("D02", "Granularity and entry-point gap", "Agent 2 generates positive flood-depth and positive MESH footprints, not the five detailed depth/size bands. Agent 3 flood_indicator.py and hail_indicator.py create those bands; intensity_exposure.py packages them. Default vulnerability/run.py:35-39 chooses the reference backend and does not automatically run all descriptive/banding helpers.", "Detailed intensity refinement is placed in Agent 3. The diagram describes the implemented methods plus reviewed saved branches, not an automatically complete one-command fresh run. Evidence: exposure/run.py:268-296; vulnerability/agent.md:450-460; numerical_workflow.py:250-285."),
    ("D03", "Superseded Agent 4 policy text", "risk/agent.md:77-79 still says Exposed Crop Value only / stop before Agent 5. Its newer numerical section at lines 62-73 explicitly supersedes that stop for deterministic numerical postprocessing. risk/exposed_value.py:501-506 invokes numerical_workflow.automatic(), which performs enrichment, risk arithmetic and audits.", "Show valuation, supported loss and internal validation. Do not claim all five stages are autonomous LLM agents or run spatial stages automatically."),
    ("D04", "Reference configuration and inactive curves", "vulnerability/config.json retains a blanket limitation that curves/intensity data have not been supplied. The current reference contains 30 active constant flood damage-fraction entries (six crop codes x five bands). Its empty legacy curves list remains accurate; a continuous crop-response curve has not been fitted.", "Show stepwise crop/depth lookups. Generic constant/linear-curve/equation support is implemented but unpopulated curve/equation branches are labelled inactive. A factor is not a damage fraction."),
    ("D05", "Heat reference versus conditional reporting", "The central reference stores heat entries as disabled vulnerability_factor records with applicability_reviewed=false. The automatic crop-value damage evaluator does not monetize them. The clean CSV and RQ3 notebook instead contain explicitly requested conditional heat transfers; Corn/Soybeans assume 24 h at 36 C replacing 24 h at 10 C. Daily Tmax does not establish that duration.", "Use a dashed conditional/postprocessing path. Do not label these as verified event losses or an active automatic heat damage curve. Alfalfa leaf-to-whole-crop and orchardgrass treatment responses also require distinct proxy/endpoint caveats."),
    ("D06", "Drought annual availability versus partial-period estimate", "The saved annual drought_yield_loss.csv has incomplete_drought_inputs for Corn/Soybeans: 15 complete, 14 missing, 24 unknown-coverage weeks in a 53-week Oct-Sep target. Full-year fractions are correctly withheld. Later completed-run postprocessing reports only the verified 2025-01-07 to 2025-04-15 D0/D1 contribution (W_D0=13, W_D1=2).", "Distinguish the full-window implementation from the partial saved contribution. Do not depict a validated annual 2025 drought loss or allocate county mean damage across individual acres. Dryland applicability is adopted, not irrigation-screened."),
    ("D07", "Two hail economic populations in final deliverables", "The county-year implementation uses April-September NCEI report frequency and full county crop value. Story_County_2025_Risk.csv excludes the 32 combined/size-only county-year hail rows and labels event-band dollars illustrative_hail_fraction_transfer_scenario. Those are transfers of size-only county-model responses to MESH acres, not validated event losses. RQ3 correctly reads the separate combined hail_county_year_results.csv.", "Diagram's implemented hail risk follows the county-year sidecar. Event-band dollar transfers are explicitly excluded from verified hail loss; size-only diagnostic fractions/dollars are nonadditive. Evidence: final handoff derived_deliverables and postprocessing_updates; RQ3 notebook source."),
    ("D08", "Temporal and physical applicability limitations", "FEMA 2026 mapping and the gNATSGO 2026 package are used with 2025 CDL. March hail and winter drought can overlap annual crop footprints without proving standing crop presence or phenological exposure. nClimGrid native cells do not provide field-scale or hourly temperature.", "Retain source vintages and model/event periods. No invented crop-calendar adjustment, temperature downscaling, irrigation model, field injury measurement or growth-stage model is shown."),
    ("D09", "Validation status and derivative scope", "The three selected numerical, drought and hail validation JSON files are INCOMPLETE. Internal arithmetic and hash checks are not independent GIS or scientific transfer validation. Later corrected/conditional final CSV records have postprocessing checks; the original upstream audit is not a full independent validation of every later derivative.", "Agent 5 shows saved INCOMPLETE status and explicitly notes unassessed scientific/independent GIS validity. The diagram does not claim new validation was run or that results are certified."),
    ("D10", "Configuration is not a fully wired future run", "Default exposure_handoff/risk_handoff and some AOI/config inputs are null or historical. completed_run_numerical.json intentionally pins a saved value handoff. Five agent instruction roles and deterministic entry points exist; the Python runner does not launch five autonomous LLM agents.", "Use H1-H5 as explicit saved artifact flows and keep source/run identities. No analytical/configuration edits or production reruns were made for this diagram."),
    ("D11", "Other available inputs are not active model branches", "A local NCLIMGRID_DAILY-speih-90d.tif is prepared with unresolved date/definition review. Agent 2 does not use it in the active USDM exposure path. Synthetic square curves and optional legacy curve tools are separate opt-in testing infrastructure.", "Exclude SPEI and synthetic engineering relationships from the implemented crop-damage flow. No planned relationship is silently presented as active."),
    ("D12", "Flood economic transfer and aggregation", "The adopted NRDF 2000 crop/depth fractions are applied to gross exposed crop value in this project; source economic bases are not replicated exactly. County-yield effects and flood crop-value fractions have different endpoints. No annual expected-loss or probability integration is implemented; overlapping hazards/dates cannot be summed as a unique loss.", "Label flood scenario and value basis, retain county model scopes, and keep conditional dollars separate. Do not introduce a generic hazard x exposure x vulnerability score or cross-hazard total."),
]

CAPTION = (
    "Scientific methodology for the Story County multi-hazard agricultural assessment. "
    "Five analyst-directed agent roles use deterministic Python tools and saved run-bound handoffs. "
    "Native hazard layers are intersected with mapped crop footprints; detailed flood/hail intensity "
    "bands and soil susceptibility indicators are produced by Agent 3 helpers. Reviewed crop-depth "
    "lookups support flood scenario losses, whereas county drought and hail models estimate yield "
    "responses at their original aggregation scale. The saved drought contribution covers only "
    "January 7-April 15, 2025. Dashed arrows denote the separate conditional 24-hour heat reporting "
    "transfer; daily maximum temperature does not establish its required duration. Internal validation "
    "preserves missingness and reports incomplete scientific/independent GIS validation. "
    "The diagram is original; organizational inspiration is Oughton et al. (2026), Fig. 7, "
    "doi:10.1038/s41467-026-76197-w. No telecommunications datasets, damage curves or equations "
    "from that study are used in the agricultural assessment."
)


def find_root() -> Path | None:
    for location in [Path.cwd(), Path(__file__).resolve().parent]:
        for candidate in [location, *location.parents]:
            if (candidate / "individual_project/Multihazard").is_dir():
                return candidate
    return None


def sha(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def make_diagram():
    plt.rcParams.update({
        "font.family": FONT, "font.size": 11.2,
        "mathtext.fontset": "stix", "svg.fonttype": "none",
        "pdf.fonttype": 42, "ps.fonttype": 42,
        "figure.facecolor": "white", "savefig.facecolor": "white",
    })
    fig, ax = plt.subplots(figsize=(17.5, 15.6))
    fig.subplots_adjust(left=.008, right=.992, bottom=.008, top=.992)
    ax.set(xlim=(0, 17.5), ylim=(0, 15.6))
    ax.axis("off")
    nodes, texts, arrows, stage_rects = [], [], [], []

    def stage(y, h, title, lines, tag):
        rect = Rectangle((1.85, y), 15.12, h, facecolor="white",
                         edgecolor=COLORS["boundary"], linewidth=1.0,
                         linestyle=(0, (5, 3)), zorder=0)
        ax.add_patch(rect)
        stage_rects.append(rect)
        texts.append(ax.text(.14, y+h*.70, title, fontsize=13, fontweight="bold",
                             va="center", ha="left", color=COLORS["ink"]))
        texts.append(ax.text(.14, y+h*.43, lines, fontsize=11.7,
                             va="center", ha="left", linespacing=1.35, color=COLORS["ink"]))
        if tag:
            texts.append(ax.text(.14, y+h*.17, tag, fontsize=10.8,
                                 va="center", ha="left", color=COLORS["line"]))

    def box(x, y, w, h, title, lines, fill, conditional=False, title_size=12.4, body_size=11.1):
        rect = Rectangle((x, y), w, h, facecolor=fill,
                         edgecolor=COLORS["warning"] if conditional else COLORS["line"],
                         linewidth=1.05, zorder=3)
        ax.add_patch(rect)
        head = ax.text(x+w/2, y+h-.20, title, ha="center", va="center",
                       fontsize=title_size, fontweight="bold", color=COLORS["ink"], zorder=4)
        body = ax.text(x+w/2, y+(h-.31)/2, "\n".join(lines), ha="center", va="center",
                       fontsize=body_size, linespacing=1.27, color=COLORS["ink"], zorder=4)
        nodes.append((title, rect, head, body))
        texts.extend([head, body])
        return rect

    def arrow(x, y0, y1, conditional=False):
        patch = FancyArrowPatch((x, y0), (x, y1), arrowstyle="-|>", mutation_scale=14,
                                linewidth=1.05, color=COLORS["warning"] if conditional else COLORS["line"],
                                linestyle=(0, (4, 3)) if conditional else "-", zorder=2)
        ax.add_patch(patch)
        arrows.append(patch)

    stage(12.61, 2.70, "Input data", "Sources and\nstudy assets", "Local, saved inputs")
    box(2.04, 14.56, 14.63, .57, "Shared spatial inputs",
        ["County AOI: Story, GEOID 19169  |  USDA NASS CDL 2025 (10 m)  |  USDA NRCS gNATSGO (30 m; 2026 snapshot)"],
        COLORS["input"], title_size=12.5, body_size=11.4)
    source_data = [
        ("Flood", ["Iowa DNR / Iowa Geodata DraftBLE", "1% annual-chance depth (ft)",
                   "FEMA NFHL special flood-hazard areas", "2026 mapping applied to 2025 crops"]),
        ("Extreme heat", ["NOAA NCEI nClimGrid-Daily", "Native 1/24-degree daily Tmax (°C)",
                          "June-August 2025 (92 supplied days)", "No hourly exposure or downscaling"]),
        ("Drought", ["Weekly US Drought Monitor polygons", "D0-D4 categories; calendar-2025 files",
                    "County agricultural crop acreage", "Missing weeks/coverage remain unknown"]),
        ("Hail", ["NOAA MRMS 24-h maximum MESH (mm)", "NCEI Storm Events: sizes and dates",
                 "Mapped events: five saved UTC dates", "County model: April-September reports"]),
    ]
    for x, (title, lines) in zip(COL_X, source_data):
        box(x, 12.84, COL_W, 1.31, title, lines, COLORS["input"])

    stage(11.02, 1.27, "Agent 1", "Data\nPreparation", "H1: ready inputs")
    box(2.04, 11.22, 14.63, .88, "Prepare and qualify source layers",
        ["Clip to the selected AOI; verify dates, units, masks and source coverage; measure areas in EPSG:5070.",
         "Decode flood depth; verify MESH/report UTC windows; preserve native grids; join soil MUKEY and property tables."],
        COLORS["prep"], title_size=13, body_size=11.5)
    for x in CENTERS:
        arrow(x, 12.81, 12.12)
    # Spatial asset inputs have a separate outside route, avoiding hazard boxes.
    vertices = [(16.70, 14.83), (17.22, 14.83), (17.22, 11.66), (16.70, 11.66)]
    path = MplPath(vertices, [MplPath.MOVETO, MplPath.LINETO, MplPath.LINETO, MplPath.LINETO])
    shared_arrow = FancyArrowPatch(path=path, arrowstyle="-|>", mutation_scale=14,
                                  linewidth=1.0, color=COLORS["line"], zorder=1)
    ax.add_patch(shared_arrow)
    arrows.append(shared_arrow)

    stage(9.22, 1.48, "Agent 2", "Exposure\nAssessment", "H2: crop overlaps")
    exposure = [
        ("Flood exposure", ["Crop polygons intersect depth >0", "FEMA SFHA intersection kept separate",
                            "Acres, crop percentages and coverage"]),
        ("Heat exposure", ["Crop polygons intersect native cells", "Daily Tmax >95 °F (>35 °C)",
                           "Acres per date; valid/unknown coverage"]),
        ("Drought exposure", ["Crop polygons intersect weekly USDM", "Keep cumulative thresholds D0+ to D4+",
                              "Acres by crop, threshold and week"]),
        ("Hail exposure", ["Crop polygons intersect MESH >0", "Retain source size and UTC event date",
                           "Mapped acres are not reported-event counts"]),
    ]
    for x, (title, lines) in zip(COL_X, exposure):
        box(x, 9.43, COL_W, 1.06, title, lines, COLORS["exposure"])
    for x in CENTERS:
        arrow(x, 11.19, 10.52)

    stage(6.55, 2.36, "Agent 3", "Vulnerability\nAssessment", "H3: indicators,\nbands and responses")
    vulnerability = [
        ("Flood | active lookups", ["Refine five depth bands (ft):",
            ">0-1, >1-2, >2-3, >3-6, >6",
            "NRDF (2000) crop-depth damage table",
            "Six crop classes; matched fraction d",
            "Poor-drainage share: descriptive",
            "FEMA zones: exposure only"]),
        ("Heat | factors / conditions", ["Hot crop area + low soil-water storage",
            "Literature factors: reference inputs",
            "Corn/Soy: 24 h at 36 °C vs 10 °C",
            "Daily Tmax does not establish duration",
            "Automatic heat loss remains unavailable",
            "Conditional reporting transfer below*"]),
        ("Drought | county-yield model", ["Soil-water storage: descriptive",
            "Kuwayama et al. (2019), dryland",
            r"$W_k=\Sigma_t A_{k,t}/A_{ag}$; exclusive D0-D4",
            r"$f=1-\exp(\Sigma_k\beta_{c,k}W_k)$",
            "Corn/Soy; Oct-Sep target window",
            "Saved contribution: 7 Jan-15 Apr 2025"]),
        ("Hail | county-yield model", ["Refine five MESH diameter bands**",
            "Massetti & Mendelsohn (2015)",
            r"$F_k=100N_k/S$; reported events per 100 mi$^2$",
            r"$f=\max[0,1-\exp(\Sigma_k(b_{c,k}/100)F_k)]$",
            "Corn/Soy; April-September counts",
            "Signed yield effects and gains retained"]),
    ]
    for index, (x, (title, lines)) in enumerate(zip(COL_X, vulnerability)):
        box(x, 6.80, COL_W, 1.85, title, lines, COLORS["vulnerability"],
            conditional=index == 1, body_size=11.1)
    for x in CENTERS:
        arrow(x, 9.40, 8.68)

    stage(3.95, 2.30, "Agent 4", "Economic Risk\nAssessment", "H4: valued records")
    box(2.04, 5.56, 14.63, .58, "USDA NASS Quick Stats / saved USDA yield and price records",
        [r"$v_c=Y_cP_c$; $V_{exposed}=A_{exposed}v_c$; $V_{county}=A_{county,c}v_c$  |  Match crop, year, units and benchmark geography"],
        COLORS["risk"], title_size=12.1, body_size=11.2)
    risk = [
        ("Flood scenario loss", [r"$L=\Sigma_b V_{exposed,b}\,d_b$",
            "Disjoint bands within one scenario", "Gross-value adaptation is retained"]),
        ("Heat | conditional reporting*", [r"$L^*=V_{exposed}\,f_{reference}$",
            "Assumed 24-hour exposure transfer", "Not verified event loss; not automatic"]),
        ("Drought | partial-period loss", [r"$L=V_{county}\,f_{drought}$",
            "Verified partial contribution only", "Full-year fraction unavailable",
            "No second exposed-acre adjustment"]),
        ("Hail | county-year loss", [r"$L=V_{county}\,f_{hail}$",
            "Combined report-based response", "Not a MESH-band acreage loss",
            "Size-only diagnostics are nonadditive"]),
    ]
    for index, (x, (title, lines)) in enumerate(zip(COL_X, risk)):
        box(x, 4.18, COL_W, 1.18, title, lines,
            COLORS["conditional"] if index == 1 else COLORS["risk"],
            conditional=index == 1, body_size=11.1)
    for index, x in enumerate(CENTERS):
        arrow(x, 6.77, 6.17, conditional=index == 1)
        arrow(x, 5.53, 5.39, conditional=index == 1)

    stage(2.23, 1.40, "Agent 5", "Validation", "H5: audit status")
    box(2.04, 2.43, 14.63, 1.00, "Run-bound internal validation | saved status: INCOMPLETE",
        ["Check AOI/year and source hashes; masks, coverage, units, fraction bounds, acreage partitions and dollar arithmetic.",
         "Missing or incompatible inputs remain blank; failed numerical checks withhold final results.",
         "Internal checks do not establish independent GIS accuracy, local crop-model validity or observed damage."],
        COLORS["validation"], title_size=13.0, body_size=11.5)
    for x in CENTERS:
        arrow(x, 4.15, 3.46)

    stage(.65, 1.28, "Final", "Outputs", "Separate model scopes")
    for x, title, lines in [
        (2.04, "Exposure outputs", ["Crop and hazard-overlap GIS layers", "Acres / percentages by crop and date", "Intensity, coverage and source records"]),
        (7.09, "Vulnerability outputs", ["Soil indicators and intensity tables", "Matched damage / yield-loss fractions", "Parameters, conditions and missingness"]),
        (12.14, "Economic outputs", ["Final CSV + county-year sidecars", "Modeled and conditional dollars separate", "Story County tables, figures and maps"]),
    ]:
        box(x, .78, 4.53, 1.04, title, lines, COLORS["output"], title_size=12.6, body_size=11.1)
    for x in [4.305, 9.355, 14.405]:
        arrow(x, 2.40, 1.85)

    # Legend/caveats are outside the data-flow lanes. No extra scientific models.
    ax.plot([2.04, 2.43], [.39, .39], color=COLORS["line"], linewidth=1.15)
    ax.text(2.52, .39, "Implemented or saved processing", fontsize=10.7, va="center", color=COLORS["ink"])
    ax.plot([6.77, 7.16], [.39, .39], color=COLORS["warning"], linewidth=1.15, linestyle=(0, (4, 3)))
    ax.text(7.25, .39, "Conditional reporting transfer*", fontsize=10.7, va="center", color=COLORS["ink"])
    ax.text(11.70, .39, "** Hail cutoffs: 0, 0.5, 1, 1.5, 2 in", fontsize=10.7, va="center", color=COLORS["ink"])
    ax.text(2.04, .12, "Editable vulnerability_reference.csv + model files: constants active; curves/equations supported, not populated here. Factors are not damage fractions.",
            fontsize=10.7, va="center", color=COLORS["ink"])

    fig.canvas.draw()
    renderer = fig.canvas.get_renderer()
    # Check label containment and collisions at export layout. Stage labels and
    # caveats sit outside dataset/process rectangles and are checked visually.
    failures = []
    for title, rect, head, body in nodes:
        limits = rect.get_window_extent(renderer)
        for kind, text in [("heading", head), ("body", body)]:
            bounds = text.get_window_extent(renderer)
            if bounds.x0 < limits.x0+2 or bounds.x1 > limits.x1-2 or bounds.y0 < limits.y0+2 or bounds.y1 > limits.y1-2:
                failures.append(f"{title}: {kind} exceeds its box")
        if head.get_window_extent(renderer).overlaps(body.get_window_extent(renderer)):
            failures.append(f"{title}: heading/body overlap")
    for i, (name, rect, _, _) in enumerate(nodes):
        a = rect.get_bbox()
        for other_name, other, _, _ in nodes[i+1:]:
            b = other.get_bbox()
            if a.x0 < b.x1 and a.x1 > b.x0 and a.y0 < b.y1 and a.y1 > b.y0:
                failures.append(f"Boxes overlap: {name} / {other_name}")
    for arrow_patch in arrows:
        display_path = arrow_patch.get_path().transformed(arrow_patch.get_transform())
        # CLOSEPOLY vertices are dummy points (often the display origin), not
        # real arrow segments. Give them their subpath origin for geometry QA.
        vertices = display_path.vertices.copy()
        subpath_start = None
        for j, code in enumerate(display_path.codes):
            if code == MplPath.MOVETO:
                subpath_start = vertices[j].copy()
            elif code == MplPath.CLOSEPOLY:
                vertices[j] = subpath_start
        display_path = MplPath(vertices, display_path.codes)
        for name, rect, _, _ in nodes:
            if display_path.intersects_bbox(rect.get_window_extent(renderer), filled=False):
                failures.append(f"Arrow intersects dataset/process box: {name}")
    if failures:
        raise ValueError("Layout check failed:\n" + "\n".join(failures))
    return fig, {"dataset_process_boxes": len(nodes), "stage_boundaries": len(stage_rects),
                 "label_containment": "PASS", "box_collisions": "NONE", "arrow_box_collisions": "NONE"}


def review_report(root: Path | None, layout: dict) -> str:
    lines = ["MULTIHAZARD SCIENTIFIC METHODOLOGY REVIEW", "Review date: " + REVIEW_DATE,
             "Scope: existing implementation and selected Story County 2025 saved branches.",
             "No analytical code/configuration, source data, handoffs, final tables or notebook cells were modified.",
             "No assessment workflow was rerun; no new crop vulnerability data were retrieved.",
             "", "EDITABLE SOURCE AND REPRODUCTION",
             "Edit MultiHazard_Methodology.py (COLORS, COL_X, stage/box text and geometry). The SVG also retains editable text.",
             "From the repository root: .\\.venv-agentic-geoai\\Scripts\\python.exe individual_project/outputs/multihazard/06_final_results/Story_County_2025_Figures/MultiHazard_Methodology.py",
             "Default export is 600 DPI PNG plus vector SVG/PDF and this report. --output-dir selects another destination. Only these diagram deliverables are written.",
             "", "VISUAL INSPIRATION", INSPIRATION,
             "Figure 7 image and article method organization were inspected. This is an original crop-specific diagram.",
             "No third-party figure elements or telecommunications response values are copied.",
             "", "FIGURE CAPTION", CAPTION,
             "", "SYMBOLS", "A: area; c: crop; b: intensity band; k: category; t: week; d: matched flood damage fraction; f: relative yield-loss fraction; Y: baseline yield per acre; P: compatible price per unit; v: value per acre; V: crop value; L: potential dollar loss; N: unique county-reported hail count; S: full county area in square miles; F: reported events per 100 square miles; W: county agricultural-acreage-weighted weeks. Sigma denotes summation. Denominators and populations differ across models.",
             "", "INPUT DATA AND SOURCES"]
    for name, description in DATASETS:
        lines.extend([name + ":", "  " + description])
    lines.extend(["", "EXISTING RESPONSE / DESCRIPTIVE SOURCES (NO NEW RESPONSE VALUES ACQUIRED)",
        "Flood: NRDF (January 2000), Attachment 12, supplied Nebraska PDF p.54: https://govdocs.nebraska.gov/epubs/N1000/H008-2000.pdf#page=54 ; exact review and mappings in vulnerability/nrdf2000_flood_source_review.json and vulnerability_reference.csv.",
        "Drought: Kuwayama et al. (2019), DOI 10.1093/ajae/aay037, Tables 3 and 4, national dryland Drought monitor only model, column (1); coefficients already supplied in drought_yield_model.json. Source has not been newly retrieved or independently scientifically validated in this task.",
        "Hail: Massetti and Mendelsohn (2015), How do heat waves, cold waves, droughts, hail and tornadoes affect US agriculture?, CMCC RP0271, Figure 3, p.21: https://www.cmcc.it/wp-content/uploads/2016/06/rp0271-ecip-12-2015.pdf#page=21 ; existing coefficients/model definitions retained.",
        "Heat: Hogan and Schlenker (2024), DOI 10.1038/s41467-024-48388-w, Table 1 PRISM column, existing 36 C response points and 24-hour comparison. Bula (1972) alfalfa leaf dry-weight and Jones et al. (2017), DOI 10.3389/fpls.2017.00805 orchardgrass treatments remain separate reference/proxy entries; no automatic cross-crop transfer is implied.",
        "Soil storage classes: existing NRCS Wisconsin Statewide Aggregated Soil Attributes documentation, pp.6-7 and aws0100wta classification; Wisconsin descriptive storage classes applied in Iowa are not a calibrated crop yield-loss curve: https://efotg.sc.egov.usda.gov/references/Delete/2017-2-4/Statewide_Aggregated_Soil_Attributes_for_Wisconsin.pdf",
    ])
    lines.extend(["", "SAVED HANDOFF IDENTITIES / DATA FLOW",
        "H1: " + P,
        "H2: " + E,
        "H3 flood: " + O + "03_vulnerability/20261128T035716Z_e04f70/handoff.json",
        "H3 corrected hail: " + O + "03_vulnerability/20261205T011653Z_d343dc/handoff.json",
        "H3 intensity packaging: " + O + "03_vulnerability/story_2025_intensity/handoff.json",
        "H3 numerical and county models: " + V,
        "H4 saved value/intensity basis: " + R + "exposed_crop_value_by_intensity.handoff.json",
        "H4 numerical county losses: " + O + "04_risk/" + N + "/",
        "H5 numerical audit: " + Q + "handoff.json",
        "H5 county audits: drought_yield_validation.json and hail_yield_validation.json in the same folder.",
        "Final stage: " + F + "handoff.json",
        "Derived clean presentation table: " + CLEAN,
        "These are explicit related branches, including corrected hail and later reporting derivatives; not a guessed latest run.",
        "Source paths, run IDs, source hashes, AOI geometry and year are retained in these handoffs.",
        "", "IMPLEMENTATION / INSTRUCTION / OUTPUT DISCREPANCIES AND LIMITATIONS"])
    for identifier, title, finding, treatment in FINDINGS:
        lines.extend(["", identifier + " - " + title, "Finding: " + finding, "Diagram treatment: " + treatment])
    lines.extend(["", "LAYOUT VERIFICATION", json.dumps(layout, indent=2),
                  "The final PNG and native-rendered PDF must also be visually inspected.",
                  "", "READ-ONLY EVIDENCE MANIFEST (SHA-256)"])
    if root is not None:
        for relative in dict.fromkeys(EVIDENCE_PATHS):
            path = root / relative
            lines.append((sha(path) if path.is_file() else "UNAVAILABLE") + "  " + relative)
    else:
        lines.append("Repository not present; fixed review provenance above retained. Diagram can still be edited/exported.")
    return "\n".join(lines) + "\n"


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output-dir", type=Path, default=Path(__file__).resolve().parent)
    parser.add_argument("--dpi", type=int, default=600)
    args = parser.parse_args()
    args.output_dir.mkdir(parents=True, exist_ok=True)
    root = find_root()
    before = {s: sha(root/s) for s in dict.fromkeys(EVIDENCE_PATHS) if root is not None and (root/s).is_file()}
    fig, checks = make_diagram()
    description = "Original crop-specific diagram; Oughton et al. 2026 Fig.7 organizational inspiration. " + CAPTION
    fig.savefig(args.output_dir/(BASE_NAME+".svg"), bbox_inches="tight", facecolor="white",
                metadata={"Title":"MultiHazard scientific methodology", "Creator":"Matplotlib",
                          "Description":description, "Date":REVIEW_DATE})
    fig.savefig(args.output_dir/(BASE_NAME+".pdf"), bbox_inches="tight", facecolor="white",
                metadata={"Title":"MultiHazard scientific methodology", "Author":"",
                          "Subject":description, "Keywords":"crop exposure; vulnerability; economic loss; GeoAI"})
    fig.savefig(args.output_dir/(BASE_NAME+".png"), dpi=args.dpi, bbox_inches="tight", facecolor="white")
    (args.output_dir/(BASE_NAME+"_review.txt")).write_text(review_report(root, checks), encoding="utf-8")
    after = {s: sha(root/s) for s in before}
    assert before == after, "A protected evidence file changed during export"
    plt.close(fig)
    print(json.dumps({"layout":checks, "protected_files_unchanged":len(before), "png_dpi":args.dpi,
                      "output_dir":str(args.output_dir.resolve())}, indent=2))


if __name__ == "__main__":
    main()
