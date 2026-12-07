# Individual project: AOI data preparation

Open `01_clip_datasets.ipynb` and select **Python (Agentic GeoAI root venv)**.
Run cells from top to bottom. The notebook checks its interpreter and locates the
project from either the repository root or this folder.

## Environment

From the `Agentic-GeoAI` repository root in PowerShell:

```powershell
.\.venv-agentic-geoai\Scripts\Activate.ps1
python -m pip install -r individual_project/requirements.txt
python -m ipykernel install --prefix .venv-agentic-geoai --name agentic-geoai --display-name "Python (Agentic GeoAI root venv)"
```

`geopandas` is imported as `gpd`; `gpd` is not a separate package. The requirements
include xarray, rioxarray, Rasterio, NetCDF4, Dask, plotting, and notebook tools.
The clipping helper selects the venv's PROJ database to avoid the system PostGIS
PROJ database conflict found during setup.

## Inputs and outputs

| Input | Output in `outputs/clipped/` |
| --- | --- |
| `Data/AreaofInterest/area_of_interest.shp` | `area_of_interest.gpkg` |
| `NCLIMGRID_DAILY-speih-90d.tif` | `drought_speih_90d.tif` |
| `tmax.2025.nc` | `tmax_2025.nc` |
| `Data/IAFloodLayer/NFHL_19_20260927.gdb`, layer `S_FLD_HAZ_AR` | `flood_zones.gpkg` |
| `Data/2025_10m_cdls/2025_10m_cdls.tif` | `crops_2025.tif` |

The notebook also saves `manifest.json` and `output_summary.csv`. Generated
outputs are ignored by Git. Re-running regenerates the named output products.
Original inputs and the earlier notebooks remain in place. Keep shapefile
companion files together, and preserve the complete FEMA `.gdb` directory.

## Interpretation

- AOI bounds in EPSG:4326: west -93.785, south 41.976, east -93.704, north 42.057.
- Rasterio reads the crop window instead of loading the 15 GB national CDL.
  The crop CRS is assigned EPSG:5070 based on the accompanying ISO XML metadata;
  the source TIFF itself has incomplete CRS metadata. Class codes are preserved.
- Temperature is a coarse 0.5-degree daily grid in degrees Celsius. Intersecting
  cells are retained even when their centers fall outside the small AOI.
  It is not downscaled, and no extreme-heat threshold is assumed.
- Confirm the drought observation date before comparison with 2025 data.
- Flood output includes all mapped categories. No feature overlap can indicate
  missing mapping or coverage and does not prove absence of flood risk.
- Clipping preserves native grids and CRSs. Resampling, common-grid alignment,
  crop selection, event definitions, and temporal matching require later choices.
  Use nearest-neighbor resampling for categorical crop classes if aligning grids.

The clipping helper functions are in `clip_datasets.py`; edit the notebook's path cell if
you replace a source dataset.

## Setup validation

All notebook cells completed using the root venv, producing the four clipped
datasets. The saved temperature clip contains 365 days and two intersecting
native grid cells; the crop clip contains 603,627 valid pixels; the flood clip
contains 2,594 features. The drought clip contains four valid pixel centers.
FEMA polygon loading emits a performance warning for multipart geometries.

`pip check` also reports unsupported-platform metadata for five existing
packages: cffi, debugpy, MarkupSafe, pywinpty, and PyYAML. These did not prevent
notebook execution; the shared environment was not rebuilt or those packages
replaced during this setup.

## Cropland–flood overlay

Section 9 of `01_clip_datasets.ipynb` runs independently once the clips exist.
It uses the root venv and the `cropland_flood_overlay` helper in the separate
`flood_overlay.py` module. Edit `CROP_CODES`
in that section to change the analyzed crop classes. Default classes include
planted crops, hay, and orchards; exclude fallow, pasture, and non-agricultural
land. Individual field boundaries are not supplied, so results describe the
AOI's selected cropland, with a breakdown by crop class.

The analysis polygonizes the valid native crop pixels, trims to the AOI,
transforms flood geometries to EPSG:5070, dissolves overlapping flood polygons,
and intersects footprints. Percentage = overlap area / selected crop area × 100.
This preserves partial-pixel overlap areas and avoids duplicate hazard counting.
The valid footprint comes from the existing center-selected crop clip.

Primary hazard selection uses FEMA `SFHA_TF = T`. A second cumulative measure
adds `ZONE_SUBTY = 0.2 PCT ANNUAL CHANCE FLOOD HAZARD`; minimal-hazard Zone X
is excluded. The two measures are nested and must not be added together.
Flood mapping coverage is calculated separately; unmapped land is not assumed safe.
See the notebook for source definition links and interpretation limits.

Current default results:

| Measure | Area (ha) | Percentage of selected cropland |
| --- | ---: | ---: |
| Selected cropland | 4,894.65 | 100.00% |
| SFHA overlap | 144.88 | 2.96% |
| SFHA plus mapped 0.2% zone | 168.12 | 3.43% |

Results are saved under `outputs/overlay/`:

- `cropland_flood_exposure.csv`: total and per-crop areas and percentages.
- `cropland_flood_overlay.gpkg`: selected crop polygons, hazards, and intersections.
- `cropland_flood_exposure.png`: exposure map.
- `overlay_manifest.json`: inputs, crop selection, methods, and versions.

Both added notebook cells executed without errors or warnings. Synthetic checks
confirmed fractional overlap, duplicate polygon handling, exclusion of non-crop
classes, nested hazard unions, mapping coverage, and zero-SFHA behavior.

## Crop revenue exposed to flood hazards

Section 10 of the notebook uses the separate `crop_flood_value.py` module.
It multiplies each crop's exposed square meters / 4,046.8564224 by its estimated
gross revenue per acre calculated from `Data/complete commedy per price.csv`.
The original file stays unchanged; unit prices are converted in memory using
the approved 2025 national yields. It selects the
2025 national MARKETING YEAR prices consistently, excluding alternative YEAR
prices to avoid counting a crop twice. Revenue rates already include yields.

The estimated exposed gross revenue subtotal is $229,449.18 in the SFHA, or
$266,357.06 when the mapped 0.2% annual-chance zone is included. These scenarios
are nested alternatives and must not be added together. This is gross annual
revenue associated with exposed land, not expected annual flood loss, profit,
land value, or an assumption of complete destruction.

Sod/grass seed and triticale have no matching price in the supplied file.
Sorghum is now included at $266.70/acre: $6.56/cwt x 40.656 cwt/acre
(72.6 bu/acre x 56 lb/bu / 100 lb/cwt). Their dollar amounts remain unavailable. The unpriced exposed area is
0.042 acres in the SFHA and 0.072 acres in the broader zone. Priced crops cover
more than 99.95% of the exposed area. Applying national harvested/bearing-acre
rates to CDL crop footprints is an approximation.

Results and source references are saved in `outputs/valuation/crop_flood_value.json`;
the notebook displays the per-crop breakdown. Checks cover acre conversion,
period filtering, missing prices, duplicate-price rejection, and subtotal reconciliation.

The overlay map and study-area map include Boone County boundaries from Data/US_County_Boundaries.geojson and a county locator inset. Section 9 also writes county_boundaries to the overlay GeoPackage. County context does not change exposure calculations.
