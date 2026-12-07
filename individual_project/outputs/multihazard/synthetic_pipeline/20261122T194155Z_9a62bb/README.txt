SYNTHETIC EXAMPLE ONLY - NO LIVE NOAA/USDA DATA

Actual Agents 1-4 ran sequentially for two AOIs with positive flood, drought, heat and hail cases.
Wide AOI: 240,000 square meters, two crops, two states and two local hail-report dates.
Small AOI: 120,000 square meters, one crop, one county and one local hail-report date.
Each hazard acreage was checked against independent fixture dimensions; positive row values equal acres times $500/acre (50 BU/acre times $10/BU).
Mixed AOIs are rejected by Agents 3 and 4. Pilot latest pointers are unchanged.
Fixed a real single-row temperature subset bug by preserving the native cell transform and decoding NetCDF grid metadata.

LIMITS: Agent 2 standalone flood-depth/hail exposure remains blocked by its existing implementation. Agent 3 computes their supported intensity overlays from prepared rasters.
Hail fixtures emulate GRIB metadata on TIFF data: real GRIB codec and live NASS series availability remain untested here.
This is a two-day, one-week sample, not a full-season scientific validation.

See summary.csv for output paths and verification.json for all checks.
