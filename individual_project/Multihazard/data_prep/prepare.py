"""Deterministic inspection and AOI preparation tools for the data-prep agent."""
import json
import hashlib
from importlib.metadata import version
import os
import re
import xml.etree.ElementTree as ET
from datetime import datetime, timezone, timedelta
from pathlib import Path
from uuid import uuid4

import pyproj
os.environ["PROJ_DATA"] = pyproj.datadir.get_data_dir()
os.environ["PROJ_LIB"] = pyproj.datadir.get_data_dir()
import geopandas as gpd
import numpy as np
import pandas as pd
import pyogrio
import rasterio
from rasterio.features import geometry_mask
from rasterio.mask import mask
from shapely.geometry import box
import rioxarray  # registers .rio
import xarray as xr
if __package__:
    from .hail import discover, retrieve
    from .crops import summarize as summarize_crops
    from .soils import prepare_soils
else:
    from hail import discover, retrieve
    from crops import summarize as summarize_crops
    from soils import prepare_soils


def write_json(path, obj):
    def clean(value):
        if isinstance(value, dict):
            return {str(k): clean(v) for k, v in value.items()}
        if isinstance(value, (list, tuple)):
            return [clean(v) for v in value]
        if isinstance(value, np.generic):
            return clean(value.item())
        if isinstance(value, float) and not np.isfinite(value):
            return None
        return value
    path.write_text(json.dumps(clean(obj), indent=2, allow_nan=False, default=str) + "\n", encoding="utf-8")


def apply_depth_unit_metadata(target, record, unit_info):
    """Attach cited physical units without altering raster values or scaling."""
    if unit_info['units'] not in ['ft', 'm'] or not unit_info.get('source_url'):
        raise ValueError('A supported physical unit and documentary citation are required')
    with rasterio.open(target,'r+') as dst:
        dst.units = tuple(unit_info['units'] for _ in dst.indexes)
        dst.update_tags(depth_unit_source=unit_info['source_url'],
            depth_unit_basis=unit_info['basis'],
            depth_encoding_status=unit_info['encoding_status'],
            unit_assignment_method='Metadata only; pixel values, scale, offset and masks unchanged')
        for i in dst.indexes:
            dst.update_tags(i,physical_depth_units=unit_info['units'])
    with rasterio.open(target) as check:
        assert all(u == unit_info['units'] for u in check.units)
        assert list(check.scales) == record['scales'] and list(check.offsets) == record['offsets']
    record['depth_unit_metadata'] = unit_info
    record['prepared_units'] = [unit_info['units']]
    record['issues'].append('Physical unit documented at product level. Agent 1 preparation_readiness separately determines exact-file encoding/background readiness; unit annotation alone is not approval.')


def raster(source, target, aoi, record):
    sidecar = Path(str(source) + '.xml')
    if sidecar.exists():
        try:
            metadata = ET.parse(sidecar).getroot()
            record['raster_sidecar'] = {'path':str(sidecar),
                'sha256':hashlib.sha256(sidecar.read_bytes()).hexdigest(),
                'band_unit_statements':[e.text for e in metadata.findall('.//contInfo//Band//unitSymbol')],
                'metadata_dates':[e.text for e in metadata.findall('.//mdDateSt')],
                'interpretation':'Sidecar statements retained as evidence; not silently used to convert raw values.'}
        except ET.ParseError as exc:
            record['issues'].append(f'Raster sidecar XML parse failure: {exc}')
    package = source.parent/'19153C_FRD_metadata.xml'
    if package.exists():
        raw = package.read_text(errors='replace')
        record['package_metadata'] = {'path':str(package),
            'sha256':hashlib.sha256(package.read_bytes()).hexdigest(),
            'publication_date_labels':re.findall(r'<pubdate>([^<]+)</pubdate>',raw),
            'vertical_reference_unit_statements':re.findall(r'<altunits>([^<]+)</altunits>',raw),
            'provider_links':re.findall(r'<onlink>([^<]+)</onlink>',raw),
            'depth_scenario_descriptions':re.findall(r'<enttypd>(Raster dataset of the flood depths[^<]+)</enttypd>',raw)}
        try:
            ET.fromstring(raw)
            record['package_metadata']['xml_valid'] = True
        except ET.ParseError as exc:
            record['package_metadata'].update(xml_valid=False,parse_error=str(exc),
                extraction_method='Literal field text only; original malformed XML preserved')
            record['issues'].append('Package metadata is malformed XML; extracted text requires review')
        band_units=record.get('raster_sidecar',{}).get('band_unit_statements',[])
        package_units=record['package_metadata']['vertical_reference_unit_statements']
        if band_units and package_units:
            record['issues'].append('Review depth units: sidecar band unit and package vertical-reference unit statements require reconciliation; no conversion applied')
    with rasterio.open(source) as s:
        if not s.crs:
            raise ValueError("Source CRS missing; no override authorized")
        boundary = aoi.to_crs(s.crs)
        region = boundary.geometry.union_all()
        extent = box(*s.bounds)
        record.update(crs=str(s.crs), crs_axis_units=[x.unit_name for x in pyproj.CRS(s.crs).axis_info],
                      resolution=list(s.res), source_nodata=s.nodata, source_bounds=list(s.bounds),
                      units=list(s.units), band_descriptions=list(s.descriptions),
                      scales=list(s.scales), offsets=list(s.offsets),
                      source_extent_covers_aoi=extent.covers(region),
                      band_metadata=[{k: v for k, v in s.tags(i).items() if k.startswith("GRIB_")} for i in s.indexes])
        tags = s.tags(1)
        if tags.get("GRIB_VALID_TIME"):
            valid_time = datetime.fromtimestamp(int(tags["GRIB_VALID_TIME"]), timezone.utc)
            record["dates"] = {"valid_time_utc": valid_time.isoformat(), "evidence": "GRIB_VALID_TIME"}
            if tags.get("GRIB_ELEMENT") == "MESHMax1440min":
                record["dates"]["window_start_utc"] = (valid_time - timedelta(days=1)).isoformat()
        if not extent.intersects(region):
            record['preparation_result'] = 'no_aoi_overlap'
            record['clipping_status'] = 'not_performed_no_geographic_intersection'
            record['depth_exposure_m2'] = None
            record['aoi_bounds_in_source_crs'] = list(region.bounds)
            record["issues"].append("Source extent does not intersect AOI")
            return
        if not extent.covers(region):
            record["issues"].append("Source extent does not cover entire AOI")
        data, transform = mask(s, boundary.geometry, crop=True, filled=False, all_touched=True)
        selected = geometry_mask(boundary.geometry, out_shape=data.shape[1:], transform=transform,
                                 invert=True, all_touched=True)
        invalid = np.ma.getmaskarray(data) | ~np.isfinite(data.data)
        data = np.ma.array(data.data, mask=invalid)
        record["bands"] = []
        for i, band in enumerate(data):
            values = band.compressed()
            record["bands"].append({"band": i + 1, "aoi_selected_cells": int(selected.sum()),
                "source_mask_valid_cells": int(band.count()),
                "source_missing_or_nonfinite_inside_aoi": int((invalid[i] & selected).sum()),
                "outside_aoi_cells": int((~selected).sum()),
                "negative_values": int((values < 0).sum()),
                "zero_values": int((values == 0).sum()),
                "minimum": float(values.min()) if values.size else None,
                "maximum": float(values.max()) if values.size else None})
            if record["dataset"] == "crops":
                codes, counts = np.unique(values, return_counts=True)
                record["crop_code_pixel_counts"] = {str(int(k)): int(n) for k, n in zip(codes, counts)}
            if not values.size or (invalid[i] & selected).any():
                record["issues"].append(f"Band {i+1}: missing/nonfinite cells in AOI")
        if all(u is None for u in s.units) and not any(s.tags(i).get("GRIB_UNIT") for i in s.indexes):
            if record["dataset"] != "crops" and record.get('value_semantics') != 'categorical_identifier':
                record["issues"].append("Value units absent from raster metadata")
        profile = s.profile.copy()
        for k in ["blockxsize", "blockysize", "tiled"]:
            profile.pop(k, None)
        profile.update(driver="GTiff", width=data.shape[2], height=data.shape[1],
                       transform=transform, compress="deflate")
        with rasterio.open(target, "w", **profile) as out:
            out.write(data.filled(s.nodata if s.nodata is not None else 0))
            out.write_mask((~invalid).all(axis=0).astype("uint8") * 255)
            out.update_tags(**s.tags())
            out.update_tags(source=str(source), all_touched="True", clipping="Native grid; no resampling")
            out.scales, out.offsets, out.units = s.scales, s.offsets, s.units
            for i in s.indexes:
                out.update_tags(i, **s.tags(i))
                if s.descriptions[i-1]:
                    out.set_band_description(i, s.descriptions[i-1])
                try:
                    out.write_colormap(i, s.colormap(i))
                except ValueError:
                    pass
        with rasterio.open(target) as check:
            assert check.crs == s.crs and np.allclose(check.res, s.res)
            assert np.array_equal(check.read_masks(1) > 0, (~invalid).all(axis=0))
        record["output"] = str(target)


def vector(source, target, aoi, record, layer=None, analysis_crs="EPSG:5070"):
    info = pyogrio.read_info(source, layer=layer)
    if not info["crs"]:
        raise ValueError("Source CRS missing")
    boundary = aoi.to_crs(info["crs"])
    frame = gpd.read_file(source, layer=layer, bbox=tuple(boundary.total_bounds))
    record.update(crs=str(frame.crs), source_feature_count=int(info["features"]),
                  crs_axis_units=[x.unit_name for x in pyproj.CRS(frame.crs).axis_info],
                  source_extent_covers_aoi=box(*info["total_bounds"]).covers(boundary.geometry.union_all()),
                  bbox_feature_count=len(frame), source_bounds=list(info["total_bounds"]),
                  null_or_empty_geometry_count=int((frame.geometry.isna() | frame.geometry.is_empty).sum()),
                  invalid_geometry_count=int((~frame.is_valid & frame.geometry.notna()).sum()),
                  attribute_missing_counts={str(c): int(frame[c].isna().sum()) for c in frame.columns if c != "geometry"})
    frame = frame.loc[frame.geometry.notna() & ~frame.geometry.is_empty].copy()
    frame.geometry = frame.geometry.make_valid()
    # Clip vector geometry in the same equal-area CRS used for downstream crop
    # measurements. Reprojecting a clipped geographic edge later changes its
    # straight-line approximation and can create apparent boundary slivers.
    frame = frame.to_crs(analysis_crs)
    boundary = aoi.to_crs(analysis_crs)
    clipped = gpd.clip(frame, boundary, keep_geom_type=False)
    clipped.to_file(target, layer="aoi_clip", driver="GPKG")
    if not clipped.empty:
        assert clipped.is_valid.all()
        assert clipped.geometry.difference(boundary.geometry.union_all()).area.sum() < 0.01
    record.update(output=str(target), clipped_features=len(clipped),
                  prepared_crs=str(analysis_crs),
                  coverage_interpretation="Feature intersections only; empty clip is not proof of complete mapping or absence of hazard.")


def netcdf(source, target, aoi, record):
    with xr.open_dataset(source) as ds:
        lat, lon = ds.lat.values, ds.lon.values
        if lat.ndim != 1 or lon.ndim != 1:
            raise ValueError("Expected one-dimensional regular latitude/longitude axes")
        dx, dy = abs(float(np.median(np.diff(lon)))), abs(float(np.median(np.diff(lat))))
        # Float32 lat/lon rounding creates small step differences without making
        # this grid irregular. Tolerance follows coordinate representation precision.
        tol_x = 2 * np.finfo(lon.dtype).eps * max(1, float(abs(lon).max()))
        tol_y = 2 * np.finfo(lat.dtype).eps * max(1, float(abs(lat).max()))
        if not np.allclose(abs(np.diff(lon)), dx, atol=tol_x) or not np.allclose(abs(np.diff(lat)), dy, atol=tol_y):
            raise ValueError("Irregular coordinate spacing")
        if not (np.all(np.diff(lon) > 0) or np.all(np.diff(lon) < 0)) or not (np.all(np.diff(lat) > 0) or np.all(np.diff(lat) < 0)):
            raise ValueError("Non-monotonic coordinate axes")
        if ds.lat.attrs.get("units") != "degrees_north" or ds.lon.attrs.get("units") != "degrees_east":
            raise ValueError("Latitude/longitude coordinate units not confirmed")
        boundary = aoi.to_crs(4326)
        west, south, east, north = boundary.total_bounds
        sub = ds.where((ds.lon >= west-dx/2) & (ds.lon <= east+dx/2), drop=True)
        sub = sub.where((sub.lat >= south-dy/2) & (sub.lat <= north+dy/2), drop=True)
        variables = {}
        result = xr.Dataset(attrs=ds.attrs)
        metadata = {}
        for name in ["tmax", "tmin", "tavg", "prcp"]:
            da = sub[name].rio.set_spatial_dims(x_dim="lon", y_dim="lat").rio.write_crs(4326)
            # Small AOIs can select only one row/column: retain native spacing
            # rather than asking the subset to infer it from a single coordinate.
            signed_dx=dx if lon[-1]>lon[0] else -dx
            signed_dy=dy if lat[-1]>lat[0] else -dy
            da=da.rio.write_transform(rasterio.Affine(signed_dx,0,float(sub.lon.values[0])-signed_dx/2,
                0,signed_dy,float(sub.lat.values[0])-signed_dy/2))
            clipped = da.rio.clip(boundary.geometry, boundary.crs, all_touched=True).load()
            selected = geometry_mask(boundary.geometry, transform=clipped.rio.transform(),
                out_shape=(clipped.sizes["lat"], clipped.sizes["lon"]), invert=True, all_touched=True)
            bad = (~np.isfinite(clipped.values)) & selected[None, :, :]
            metadata[name] = {"units": da.attrs.get("units"), "source_fill_value": ds[name].encoding.get("_FillValue"),
                              "source_fill_value_representation": str(ds[name].encoding.get("_FillValue")),
                              "missing_or_nonfinite_in_selected_cells": int(bad.sum())}
            if bad.any():
                record["issues"].append(f"{name}: missing/nonfinite cells in AOI")
            variables[name] = clipped
        result = result.assign(variables)
        result.attrs["clipping_method"] = "Native intersecting cells; all_touched=True; no downscaling"
        result.to_netcdf(target)
        times = pd.DatetimeIndex(ds.time.values)
        record.update(crs="EPSG:4326 (latitude/longitude coordinate units)", resolution_degrees=[dx, dy],
                      source_extent_covers_aoi=box(float(lon.min()-dx/2), float(lat.min()-dy/2), float(lon.max()+dx/2), float(lat.max()+dy/2)).covers(boundary.geometry.union_all()),
                      dates={"start": str(times.min()), "end": str(times.max()), "days": len(times),
                             "duplicates": int(times.duplicated().sum()),
                             "missing_daily_dates": len(pd.date_range(times.min(), times.max()).difference(times))},
                      variables=metadata, output=str(target))
        if times.duplicated().any() or len(pd.date_range(times.min(), times.max()).difference(times)):
            record["issues"].append("Temperature dates have gaps or duplicates")
        with xr.open_dataset(target) as check:
            assert check.sizes["time"] == len(times) and all(n in check for n in variables)


def points(source, target, aoi, record):
    frame = pd.read_csv(source)
    lat = pd.to_numeric(frame.LAT, errors="coerce")
    lon = pd.to_numeric(frame.LON, errors="coerce")
    valid = lat.between(-90, 90) & lon.between(-180, 180)
    times = pd.to_datetime(frame.VALID.astype(str), format="%Y%m%d%H%M", errors="coerce", utc=True)
    g = gpd.GeoDataFrame(frame.loc[valid], geometry=gpd.points_from_xy(lon[valid], lat[valid]), crs=4326)
    clipped = g.loc[g.intersects(aoi.to_crs(4326).geometry.union_all())]
    clipped.to_file(target, layer="reports", driver="GPKG")
    record.update(output=str(target), source_rows=len(frame), invalid_coordinates=int((~valid).sum()),
                  attribute_missing_counts={str(c): int(frame[c].isna().sum()) for c in frame.columns},
                  invalid_dates=int(times.isna().sum()), dates={"start": str(times.min()), "end": str(times.max())},
                  aoi_reports=len(clipped), aoi_event_types=clipped.TYPETEXT.value_counts().to_dict(),
                  coverage_interpretation="Reported points only; no inferred hail footprint or absence.")


def load_aoi(path, layer=None, field=None, value=None):
    """Select an explicit supplied boundary; never infer one from a county name."""
    if (field is None) != (value is None):
        raise ValueError("AOI selection requires both aoi_field and aoi_value")
    frame = gpd.read_file(path, layer=layer)
    if field is not None:
        if field not in frame:
            raise ValueError(f"AOI field not found: {field}")
        frame = frame.loc[frame[field].astype("string").eq(str(value))].copy()
    if frame.crs is None or frame.empty or frame.geometry.isna().any():
        raise ValueError("AOI selection must contain geometry and a documented CRS")
    return frame


def run(config_path, only=None, resume=None, overrides=None):
    config_path = Path(config_path).resolve()
    cfg = json.loads(config_path.read_text(encoding="utf-8"))
    cfg.update(overrides or {})
    for spec in cfg["datasets"]:
        if spec["kind"] == "soil_mapunits":
            spec.pop("crop_handoff", None)  # Older configs pinned a previous crop run.
    root = (config_path.parent / cfg["input_root"]).resolve()
    output_root = (config_path.parent / cfg["output_root"]).resolve()
    permitted = (Path(__file__).resolve().parents[2] / "outputs/multihazard").resolve()
    if output_root != permitted and permitted not in output_root.parents:
        raise ValueError("Output root must stay within individual_project/outputs/multihazard")
    selected = set(only.split(",")) if only else {s["id"] for s in cfg["datasets"]}
    if selected - {s["id"] for s in cfg["datasets"]}:
        raise ValueError("Unrecognized --only dataset ID")
    if any(spec["id"] in selected and spec["kind"] == "soil_mapunits" for spec in cfg["datasets"]):
        selected.update(spec["id"] for spec in cfg["datasets"] if spec["id"] == "crops")
    out = output_root / "01_data_prep" / (datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ") + "_" + uuid4().hex[:6])
    out.mkdir(parents=True)
    raw_aoi = load_aoi(root / cfg["aoi"], cfg.get("aoi_layer"), cfg.get("aoi_field"), cfg.get("aoi_value"))
    if raw_aoi.crs is None or raw_aoi.empty or raw_aoi.geometry.isna().any():
        raise ValueError("AOI requires non-null geometry and documented CRS")
    aoi = raw_aoi.copy()
    aoi.geometry = aoi.geometry.make_valid()
    if aoi.geometry.is_empty.any() or not aoi.geom_type.isin(["Polygon", "MultiPolygon"]).all():
        raise ValueError("AOI must contain nonempty polygons")
    aoi = aoi.dissolve()
    analysis_crs = pyproj.CRS(cfg.get("analysis_crs", "EPSG:5070"))
    if not analysis_crs.is_projected or any(axis.unit_name not in {"metre", "meter"} for axis in analysis_crs.axis_info):
        raise ValueError("Choose a projected analysis_crs in metres appropriate to the selected AOI")
    aoi_fingerprint = hashlib.sha256((aoi.crs.to_wkt() + aoi.geometry.iloc[0].wkb_hex).encode()).hexdigest()
    aoi.to_file(out / "aoi.gpkg", layer="aoi", driver="GPKG")
    report = {"agent": "data_prep", "execution": "Sequential; no downstream agents executed",
              "tool_sha256": hashlib.sha256(Path(__file__).read_bytes()).hexdigest(),
              "package_versions": {name: version(name) for name in ["rasterio", "geopandas", "pyogrio", "xarray", "rioxarray"]},
              "crop_year": cfg["crop_year"], "config": cfg,
              "aoi": {"source": str(root / cfg["aoi"]), "crs": str(raw_aoi.crs),
                      "geometry_sha256": aoi_fingerprint,
                      "selection": {"layer": cfg.get("aoi_layer"), "field": cfg.get("aoi_field"), "value": cfg.get("aoi_value")},
                      "repaired_geometries": int((~raw_aoi.is_valid).sum()),
                      "geodesic_area_km2": abs(pyproj.Geod(ellps="WGS84").geometry_area_perimeter(aoi.to_crs(4326).geometry.iloc[0])[0])/1e6,
                      "analysis_crs": analysis_crs.to_string(), "output": str(out / "aoi.gpkg")},
              "methods": {"raster": "Native grids; all_touched=True; edge footprints require later exact AOI trimming",
                          "vector": f"Source CRS recorded; {analysis_crs.to_string()} exact geometry intersection; invalid geometry repaired",
                          "readiness": "Preparation checks only, not independent validation"},
              "records": []}
    handoff = out / "handoff.json"
    reusable = {}
    if resume:
        previous = json.loads(Path(resume).read_text(encoding="utf-8"))
        if previous["config"] != cfg:
            raise ValueError("Resume configuration differs")
        if previous.get("aoi", {}).get("geometry_sha256") != aoi_fingerprint:
            raise ValueError("Resume AOI geometry differs or prior handoff has no AOI fingerprint; start a fresh run")
        for old in previous["records"]:
            depth_contract = old.get("preparation_readiness", {})
            if old.get("dataset") == "flood_depth" and depth_contract.get("status") == "ready" and depth_contract.get("canonical_units") != "ft":
                continue  # Reclip the source into this run before publishing a new feet raster.
            source = Path(old.get("source", ""))
            artifact = Path(old.get("output", ""))
            if old.get("dataset") in {"flood_depth", "heat", "hail", "spei", "storms"} and old.get("status") != "failed" and source.is_file() and artifact.is_file():
                if source.stat().st_size == old.get("file_bytes") and source.stat().st_mtime <= artifact.stat().st_mtime:
                    reusable[str(source)] = old
    for spec in sorted(cfg["datasets"], key=lambda spec: spec["id"] != "crops"):
        if spec["id"] not in selected:
            continue
        sources = sorted(root.glob(spec["pattern"]))
        if spec["id"] == "hail":
            settings = cfg.get("hail_reports", {"patterns": ["Storms*.csv", "lsr*.csv"], "timezone": "UTC"})
            reports = sorted({p for pattern in settings["patterns"] for p in root.glob(pattern) if p.is_file()})
            discovery = discover(reports, aoi, cfg["crop_year"], settings["timezone"])
            print(f"Hail report discovery: {discovery['status']} ({len(discovery['events'])} UTC event dates)", flush=True)
            discovery["retrieved_at_utc"] = datetime.now(timezone.utc).isoformat()
            discovery["retrievals"] = []
            for event in discovery["events"]:
                print(f"Hail event {event['event_utc_date']} UTC requires {event['expected_filename']}", flush=True)
                result = retrieve(event, out/"hail_downloads", sources)
                discovery["retrievals"].append(result)
                reason = f" ({result['reason']})" if result.get("reason") else ""
                print(f"Hail event {event['event_utc_date']}: {result['status']}{reason}", flush=True)
            report["hail_discovery"] = discovery
            sources = [Path(item["path"]) for item in discovery["retrievals"] if "path" in item]
            if not sources:
                report["records"].append({"dataset": "hail", "status": "needs_review",
                    "issues": [discovery["status"], "No verified matching MESH input; no hail exposure inferred"]})
            for item in discovery["retrievals"]:
                if "path" not in item:
                    report["records"].append({"dataset": "hail", "status": "needs_review", "issues": [item]})
            if discovery["issues"]:
                report["records"].append({"dataset": "hail", "status": "needs_review", "issues": discovery["issues"]})
        if not sources:
            if spec["id"] != "hail":
                report["records"].append({"dataset": spec["id"], "status": "failed", "issues": ["No matching inputs"]})
        for index, source in enumerate(sources):
            print(f"{spec['id']}: {source.name}", flush=True)
            if str(source) in reusable:
                old = reusable[str(source)].copy()
                old["reused_from_handoff"] = str(Path(resume).resolve())
                report["records"].append(old)
                continue
            record = {"dataset": spec["id"], "source": str(source), "issues": [],
                      "date_label": spec.get("date_label"), "date_label_evidence": "Configuration/source filename; see embedded metadata where available",
                      "units_label": spec.get("units_label"),
                      "crop_year": cfg['crop_year'],
                      "analysis_months": spec.get('analysis_months'),
                      "depth_unit_metadata": spec.get("depth_unit_metadata"),
                      "source_citation": spec.get("source_citation"),
                      "file_bytes": source.stat().st_size if source.is_file() else None}
            if spec.get("review"):
                record["issues"].append(spec["review"])
            if spec.get("metadata"):
                record["metadata_source"] = str(root / spec["metadata"])
                if not (root / spec["metadata"]).exists():
                    record["issues"].append("Accompanying metadata missing")
                else:
                    text = " ".join(ET.parse(root / spec["metadata"]).getroot().itertext())
                    record["metadata_checks"] = {"mentions_crop_year": str(cfg["crop_year"]) in text,
                                                 "mentions_EPSG_5070": "EPSG:5070" in text}
                    if not record["metadata_checks"]["mentions_crop_year"]:
                        record["issues"].append("Configured crop year not confirmed in metadata")
            record["source_date_tokens"] = re.findall(r"202[0-9][01][0-9][0-3][0-9]", source.name)
            if spec["id"] == "drought":
                record["date_label"] = source.parent.name
            folder = out / spec["id"]
            folder.mkdir(exist_ok=True)
            suffix = ".tif" if spec["kind"] in ['raster','soil_mapunits'] else ".nc" if spec["kind"] == "netcdf" else ".gpkg"
            target = folder / (f"{index:03d}_" + source.stem + suffix)
            try:
                if spec['kind'] == 'soil_mapunits':
                    crop_layer=report.get('crop_inventory', {}).get('outputs', {}).get('spatial')
                    attributes=(config_path.parent/spec['attribute_database']).resolve() if spec.get('attribute_database') else None
                    if 'crops' in selected and not crop_layer:
                        record['issues'].append('No crop inventory was prepared for this run; crop-soil overlay unavailable.')
                    prepare_soils(source,target,aoi,record,raster,write_json,crop_layer,attributes)
                elif spec["kind"] == "raster":
                    raster(source, target, aoi, record)
                    if record.get('output') and spec.get('depth_unit_metadata'):
                        apply_depth_unit_metadata(target, record, spec['depth_unit_metadata'])
                elif spec["kind"] == "vector":
                    vector(source, target, aoi, record, spec.get("layer"), analysis_crs)
                elif spec["kind"] == "netcdf":
                    netcdf(source, target, aoi, record)
                else:
                    points(source, target, aoi, record)
                record["status"] = "needs_review" if record["issues"] else "prepared"
                if record.get('preparation_result') == 'no_aoi_overlap':
                    record['status'] = 'not_applicable_to_aoi'
                if record.get('preparation_result') == 'outside_analysis_period':record['status']='not_applicable_to_period'
                if spec['id'] == 'crops' and record.get('output'):
                    inventory = summarize_crops(Path(record["output"]), Path(record["metadata_source"]),
                        aoi, out/"crop_inventory", cfg["crop_year"], cfg.get("crop_area_crs", "EPSG:5070"),
                        source_citation=record.get("source_citation"))
                    inventory["sources"]["original_raster"] = record["source"]
                    if record.get("source_citation"):
                        inventory["sources"]["source_citation"] = record["source_citation"]
                    write_json(out/"crop_inventory/crop_summary.json", inventory)
                    report["crop_inventory"] = inventory
            except Exception as exc:
                record.update(status="failed", error=f"{type(exc).__name__}: {exc}")
            report["records"].append(record)
            report["status"] = "running"
            write_json(handoff, report)
    if __package__:
        from .readiness import finalize, hail_decision_request
    else:
        from readiness import finalize, hail_decision_request
    finalize(report)
    decision = hail_decision_request(report.get('hail_discovery'), report['hazard_readiness'].get('hail', {}))
    report['human_decisions'] = [decision] if decision else []
    write_json(out/'hazard_readiness.json',report['hazard_readiness'])
    states = [r["status"] for r in report["records"]]
    report["status"] = "partial" if only else "failed" if "failed" in states else "needs_review" if any(s in states for s in ["needs_review", "not_applicable_to_aoi"]) else "completed"
    report["partial_selection"] = sorted(selected) if only else None
    report["dataset_summaries"] = {}
    heat_spec=next((s for s in cfg['datasets'] if s['id']=='heat'),{})
    if heat_spec.get('analysis_months') and 'heat' in selected:
        observed=[]
        for record in report['records']:
            if record['dataset']=='heat' and record.get('output'):
                with xr.open_dataset(record['output']) as ds:observed.extend(pd.DatetimeIndex(ds.time.values).strftime('%Y-%m-%d'))
        months=heat_spec['analysis_months']
        expected=pd.date_range(f"{cfg['crop_year']}-01-01",f"{cfg['crop_year']}-12-31")
        expected=set(expected[expected.month.isin(months)].strftime('%Y-%m-%d'))
        missing=sorted(expected-set(observed));duplicates=len(observed)-len(set(observed))
        report['dataset_summaries']['heat']={'analysis_months':months,'decision_source':heat_spec.get('analysis_period_basis'),
            'expected_days':len(expected),'observed_days':len(set(observed)),'missing_dates':missing,'duplicate_dates':duplicates,
            'additional_dates_preserved':sorted(set(observed)-expected),
            'first_supplied_date':min(observed) if observed else None,'last_supplied_date':max(observed) if observed else None,
            'coverage_policy':'June-August target coverage; additional supplied dates are accepted and preserved; no full-year requirement.',
            'status':'complete_for_selected_period' if not missing and not duplicates else 'needs_review'}
        if missing or duplicates:
            report['status']='needs_review' if report['status']!='failed' else 'failed'
    drought_dates = sorted({r.get("date_label") for r in report["records"] if r["dataset"] == "drought"})
    if drought_dates:
        expected = {"USDM_" + d.strftime("%Y%m%d") for d in pd.date_range(f"{cfg['crop_year']}-01-01", f"{cfg['crop_year']}-12-31", freq="W-TUE")}
        missing_weeks = sorted(expected - set(drought_dates))
        report["dataset_summaries"]["drought"] = {"weekly_releases": len(drought_dates), "missing_week_labels": missing_weeks,
            "interpretation": "Folder dates, not independent confirmation of publication dates"}
        if missing_weeks and not only:
            report["status"] = "needs_review" if report["status"] != "failed" else "failed"
    report["next_stage_authorized"] = False
    report["completed_at_utc"] = datetime.now(timezone.utc).isoformat()
    write_json(handoff, report)
    write_json(output_root / "latest_data_prep.json", {"status": report["status"], "handoff": str(handoff)})
    print(f"Status: {report['status']}\nHandoff: {handoff}", flush=True)
    for record in report['records']:
        soil = record.get('soil_readiness', {})
        join = soil.get('property_join')
        if not join:
            continue
        print(f"Soil database: {join['matched_mapunits']}/{join['expected_mapunit_keys']} map-unit keys matched.", flush=True)
        for field, coverage in soil.get('crop_rating_coverage', {}).get('ratings', {}).items():
            print(f"  {field}: {coverage['matched_without_rating_crop_acres']:.2f} crop acres with a matched record and a blank rating.", flush=True)
    if decision:
        print(f"USER DECISION REQUIRED — hail ({decision['discovery_status']})", flush=True)
        for event in decision['unresolved_events']:
            print(f"  {event['event_utc_date']} UTC: {event['expected_filename']} — {event['reason']}", flush=True)
        for issue in decision['report_issues']:
            print(f"  {issue}", flush=True)
        print(decision['question'], flush=True)
    return 1 if "failed" in states else 0
