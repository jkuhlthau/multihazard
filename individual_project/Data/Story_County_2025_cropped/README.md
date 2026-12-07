# Story County cropped data (GEOID 19169)

These small publication copies use only existing project inputs and the saved
Story County AOI. Native grids, crop/soil class codes, physical flood-depth feet,
and NoData are preserved. No resampling, vulnerability modelling, new source data,
or alteration of the original local files was performed.

- `cropland_2025_10m.tif`: 2025 USDA NASS CDL, county crop clip.
- Flood exposure/depth information is retained in the saved county-clipped
  flood GeoPackage subsets in `flood_depth_bands/`, catalogued at repository level; the very large
  native-resolution flood raster is omitted.
- `soil_mapunits_30m.tif`: native gNATSGO map-unit raster; join using saved soil tables.
- `story_county_boundary.gpkg`: original saved Story County AOI.

Other county clips, including weekly USDM, three summer heat NetCDFs, radar hail,
and crop polygons, retain their existing paths under `../../outputs/multihazard/`.
See the repository-level `CROPPED_DATA_CATALOG.csv` for source paths, hashes, and
losslessly archived county GeoPackages. The new GeoTIFF hashes differ from source
files because they are newly masked/compressed copies; historical handoff hashes
continue to describe the original source artifacts, not these publication copies.

Flood subsets partition the existing county crop-overlap layer by its five depth-band IDs. Native geometries and attributes are preserved without simplification or new vulnerability calculations; gzip is used where necessary to keep each file under 25 MB. They are publication copies, not byte-identical replacements for the historical GeoPackage.
