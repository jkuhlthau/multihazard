"""Find event dates exclusively in local reports; retrieve only NOAA S3 MESH."""
import gzip
import hashlib
from datetime import timedelta, timezone as fixed_timezone
import re
from pathlib import Path
from urllib.parse import urlencode
from urllib.request import urlopen
import xml.etree.ElementTree as ET

import geopandas as gpd
import pandas as pd
import rasterio

BUCKET = "https://noaa-mrms-pds.s3.amazonaws.com/"
PREFIX = "CONUS/MESH_Max_1440min_00.50/"
STORM_DOC='https://www.ncei.noaa.gov/pub/data/swdi/stormevents/csvfiles/Storm-Data-Bulk-csv-Format.pdf'


def storm_time(value,zone):
    """NOAA LST uses the explicit fixed UTC offset, not seasonal DST rules."""
    match=re.fullmatch(r'(?:EST|CST|MST|PST|AKST|HST|AST|SST|GST|CHST|UTC)([+-]\d+(?:\.\d+)?)',str(zone).strip().upper())
    if not match:return pd.NaT
    hours=float(match.group(1))
    if not -12<=hours<=14:return pd.NaT
    for fmt in ['%m/%d/%Y %H:%M:%S','%m/%d/%Y %H:%M']:
        time=pd.to_datetime(value,format=fmt,errors='coerce')
        if pd.notna(time):return time.tz_localize(fixed_timezone(timedelta(hours=hours))).tz_convert('UTC')
    return pd.NaT


def discover(reports, aoi, year, timezone="UTC"):
    result = {"event_date_source": "Local downloaded report contents only",
              "time_zone": timezone, "time_zone_basis": "Configured report interpretation; not inferred from filenames",
              "files": [], "events": [], "issues": []}
    events = {}
    for path in reports:
        evidence = {"path": str(path), "sha256": hashlib.sha256(path.read_bytes()).hexdigest()}
        result["files"].append(evidence)
        try:
            frame = pd.read_csv(path, dtype=str)
            storm={'EVENT_TYPE','BEGIN_LAT','BEGIN_LON','BEGIN_DATE_TIME','CZ_TIMEZONE'}.issubset(frame.columns)
            required = {"LAT", "LON", "VALID", "TYPETEXT"}
            if storm:
                hail=frame.loc[frame.EVENT_TYPE.str.strip().str.upper().eq('HAIL')].copy()
                hail['LAT']=hail.BEGIN_LAT;hail['LON']=hail.BEGIN_LON
                times=pd.Series({i:storm_time(r.BEGIN_DATE_TIME,r.CZ_TIMEZONE) for i,r in hail.iterrows()},dtype='datetime64[ns, UTC]')
                ends=pd.Series({i:storm_time(r.END_DATE_TIME,r.CZ_TIMEZONE) if pd.notna(r.get('END_DATE_TIME')) else times.loc[i] for i,r in hail.iterrows()},dtype='datetime64[ns, UTC]')
                bad_end=ends.isna() | ends.lt(times)
                if bad_end.any():result['issues'].append(f'{path.name}: invalid hail end time; event-window discovery incomplete')
                evidence.update(schema='NCEI StormEvents details',date_fields=['BEGIN_DATE_TIME','END_DATE_TIME'],
                    coordinate_fields=['BEGIN_LAT','BEGIN_LON'],time_zone_basis='CZ_TIMEZONE fixed UTC offset; no daylight-saving inference',
                    metadata_source=STORM_DOC,spatial_rule='Event beginning point intersects AOI; county labels and inferred tracks are not used')
            elif required.issubset(frame.columns):
                hail = frame.loc[frame.TYPETEXT.str.strip().str.upper().eq("HAIL")].copy()
                times = pd.to_datetime(hail.VALID, format="%Y%m%d%H%M", errors="coerce")
                times = times.dt.tz_localize(timezone, ambiguous="NaT", nonexistent="NaT").dt.tz_convert("UTC")
                ends=times;bad_end=pd.Series(False,index=hail.index)
                evidence['schema']='legacy local storm-report fixture/export'
            else:
                raise ValueError('Unsupported report schema: expected StormEvents details or legacy LAT/LON/VALID/TYPETEXT')
            lat, lon = pd.to_numeric(hail.LAT, errors="coerce"), pd.to_numeric(hail.LON, errors="coerce")
            valid_coords = lat.between(-90,90) & lon.between(-180,180)
            evidence.update(hail_rows=len(hail), invalid_hail_coordinates=int((~valid_coords).sum()), invalid_hail_dates=int(times.isna().sum()))
            if (~valid_coords).any() or times.isna().any():
                result["issues"].append(f"{path.name}: invalid hail coordinates or timestamps; discovery may be incomplete")
            points = gpd.GeoDataFrame(hail.loc[valid_coords].copy(),
                geometry=gpd.points_from_xy(lon[valid_coords], lat[valid_coords]), crs=4326)
            inside = points.intersects(aoi.to_crs(4326).geometry.union_all())
            evidence["aoi_hail_rows"] = int(inside.sum())
            for index in points.index[inside]:
                time = times.loc[index]
                if pd.isna(time) or bad_end.loc[index]:
                    continue
                evidence_row={"source":str(path),"csv_row":int(index)+2,'report_time_utc':time.isoformat(),
                    'report_end_time_utc':ends.loc[index].isoformat(),"latitude":float(lat.loc[index]),"longitude":float(lon.loc[index])}
                if storm:evidence_row.update(event_id=hail.loc[index].get('EVENT_ID'),begin_date_time_local=hail.loc[index,'BEGIN_DATE_TIME'],cz_timezone=hail.loc[index,'CZ_TIMEZONE'],coordinate_basis='BEGIN_LAT/BEGIN_LON')
                for day in pd.date_range(time.floor('D'),ends.loc[index].floor('D'),freq='D'):
                    if day.year==year:events.setdefault(day.strftime('%Y-%m-%d'),[]).append(evidence_row)
        except Exception as exc:
            evidence["error"] = f"{type(exc).__name__}: {exc}"
            result["issues"].append(f"{path.name}: report inspection failed")
    for day, rows in sorted(events.items()):
        end = pd.Timestamp(day, tz="UTC") + timedelta(days=1)
        name = f"MRMS_MESH_Max_1440min_00.50_{end.strftime('%Y%m%d')}-000000.grib2.gz"
        result["events"].append({"event_utc_date": day, "reports": rows,
            "mesh_window_end_utc": end.isoformat(), "expected_filename": name,
            "s3_key": PREFIX + end.strftime("%Y%m%d") + "/" + name})
    result["status"] = ("report_inspection_incomplete" if result["issues"] else
                        "local_report_dates_found" if events else
                        "no_local_report_files" if not reports else "no_local_hail_reports_in_aoi")
    return result


def validate_mesh(path, event):
    with rasterio.open(path) as ds:
        tags = ds.tags(1)
        expected = int(pd.Timestamp(event["mesh_window_end_utc"]).timestamp())
        if tags.get("GRIB_ELEMENT") != "MESHMax1440min" or int(tags.get("GRIB_VALID_TIME", -1)) != expected:
            raise ValueError("GRIB product or embedded valid time does not match the requested local-report event")


def retrieve(event, folder, local_files=(), opener=urlopen):
    record = {"event_utc_date": event["event_utc_date"], "s3_key": event["s3_key"], "url": BUCKET+event["s3_key"]}
    name = event["expected_filename"][:-3]
    for local in local_files:
        if local.name == name:
            try:
                validate_mesh(local, event)
                return {**record, "status": "verified_existing_local_mesh", "path": str(local)}
            except Exception as exc:
                record.setdefault("rejected_local_files", []).append({"path": str(local), "reason": str(exc)})
    try:
        listing_url = BUCKET + "?" + urlencode({"list-type": "2", "prefix": event["s3_key"], "max-keys": "10"})
        record["listing_url"] = listing_url
        with opener(listing_url, timeout=30) as response:
            listing = ET.fromstring(response.read())
        keys = [node.text for node in listing.findall("{*}Contents/{*}Key")]
        if event["s3_key"] not in keys:
            return {**record, "status": "mesh_not_available", "reason": "S3 listing returned no exact matching object; no substitute selected"}
        folder.mkdir(parents=True, exist_ok=True)
        target = folder / name
        partial = folder / (name + ".partial")
        count = 0
        with opener(record["url"], timeout=30) as response, gzip.GzipFile(fileobj=response) as stream, partial.open("wb") as out:
            while chunk := stream.read(1024*1024):
                count += len(chunk)
                if count > 512*1024*1024:
                    raise ValueError("Downloaded object exceeds 512 MiB decompressed size limit")
                out.write(chunk)
        validate_mesh(partial, event)
        partial.replace(target)
        return {**record, "status": "downloaded_and_verified", "path": str(target),
                "bytes": count, "sha256": hashlib.sha256(target.read_bytes()).hexdigest()}
    except Exception as exc:
        return {**record, "status": "retrieval_failed", "reason": f"{type(exc).__name__}: {exc}"}
