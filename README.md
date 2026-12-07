# MultiHazard agricultural assessment

Project code, agent instructions, supplied vulnerability references, saved
handoffs, results, and figures copied from the existing `individual_project`
folder. The current paper figures concern **Story County, Iowa (GEOID 19169)**.
Historical pilot counties and synthetic test runs retain their original labels;
they are not additional Story County observations.

## Start here

- Notebook: `individual_project/outputs/multihazard/06_final_results/Story_County_2025_Figures.ipynb`
- Organized results: `individual_project/outputs/multihazard/06_final_results/Story_County_2025_Risk.csv`
- Figures: `individual_project/outputs/multihazard/06_final_results/Story_County_2025_Figures/`
- Workflow instructions: `individual_project/Multihazard/RUNBOOK.md`
- Crop/hazard response reference: `individual_project/Multihazard/vulnerability/vulnerability_reference.csv`
- Small county inputs: `individual_project/Data/Story_County_2025_cropped/`

The exposure panel figure uses one shared legend, short hazard titles, and solid
gray for affected crop areas. Exposure maps do not show damage or severity.

## Data included and omitted

Files larger than **25,000,000 bytes** are not uploaded as individual files.
National cropland, national soil data, statewide geodatabases, and oversized
intermediates remain local. File geodatabases with oversized component tables
are omitted as whole containers so a broken database is not published.

`Data/Story_County_2025_cropped/` includes small, losslessly compressed GeoTIFFs
for 2025 cropland and soil map units, along with
the saved county boundary. These are native-grid county masks, without
resampling. Existing saved USDM, summer heat, radar hail, crop polygons, and
other eligible county outputs retain their original project paths.

Some larger **already county-cropped** GeoPackages are included as small gzip
archives when the compressed result is below the same limit. Restore their
exact original bytes before opening GIS layers or running dependent notebook
cells:

```powershell
python restore_archived_spatial.py
```

See `CROPPED_DATA_CATALOG.csv` for the new clips and archives, source paths,
methods and SHA-256 hashes. `UPLOAD_MANIFEST.csv` lists the original eligible
files and size/other omissions. Read errors for historical inaccessible or
missing temporary artifacts are recorded in `UPLOAD_READ_ERRORS.json`.

The `Insurance` folder, GGS662 course documents, Space Weather example paper,
manuscript example document, and PowerPoint files are excluded, as requested. Generated `node_modules` dependencies, runtime caches,
lock files, and credential files are excluded as well.

## Reuse and reproducibility

The original scientific workflow was not rerun or changed for this upload.
Existing handoffs and configurations preserve their historical source paths
and hashes, including references to omitted large data. Newly masked/compressed
GeoTIFF copies have their own catalog hashes; they do not replace historical
artifacts under the old hashes. A clone is not a complete replica of the
roughly 99 GB local data archive. Review the omissions and update explicit
local input paths before attempting a fresh full assessment; do not assume
that missing raw inputs have been acquired automatically.

Install the packages in `individual_project/requirements.txt` in a Python
environment compatible with the geospatial libraries, then follow the runbook.
Saved results and notebook figures can be reviewed independently of a fresh run.

## Interpretation retained from the project

Flood is a single modeled depth scenario. Drought dollars cover a verified
partial period, rather than a complete crop year. Heat dollar estimates are
conditional 24-hour transfers; daily maximum temperature does not establish
that duration. The reported-event county-year hail model is distinct from
radar crop-overlap maps and illustrative event-row transfers. Missing data
remain unavailable, and losses must not be summed across overlapping hazards,
dates, or nonadditive diagnostics. Saved validation remains incomplete; see
the methodology review in the figures folder for instruction/implementation
discrepancies and assessment limits.
