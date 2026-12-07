"""Crop inventory from native CDL pixel footprints inside the selected AOI."""
import csv
import hashlib
from pathlib import Path
import re
import xml.etree.ElementTree as ET

import geopandas as gpd
import numpy as np
import pyproj
import rasterio
from rasterio.features import shapes
from shapely.geometry import shape

M2_PER_ACRE = 4046.8564224


def class_names(metadata):
    text = ' '.join(ET.parse(metadata).getroot().itertext())
    dictionary = text[text.index('Entity and Attribute Detail Citation:'):]
    return {int(k): v.replace('\\n','\n').strip().splitlines()[0].strip()
            for k, v in re.findall(r'"(\d+)"\s+([^>]+)', dictionary)}


def summarize(crop_path, metadata, aoi, folder, crop_year, area_crs='EPSG:5070', *, source_citation=None):
    crs = pyproj.CRS(area_crs)
    method = crs.coordinate_operation.method_name.lower() if crs.coordinate_operation else ''
    if not crs.is_projected or 'equal area' not in method or any(a.unit_name not in {'metre','meter'} for a in crs.axis_info):
        raise ValueError('Crop acreage requires a suitable equal-area CRS in metres')
    names = class_names(metadata)
    selected = {k for k in names if 1 <= k <= 60 or 66 <= k <= 80 or 196 <= k <= 255}
    with rasterio.open(crop_path) as src:
        if src.crs is None:
            raise ValueError('Crop CRS missing')
        data = src.read(1, masked=True)
        valid = ~np.ma.getmaskarray(data) & np.isfinite(data.data)
        features = [{'crop_code':int(value), 'geometry':shape(geom)}
                    for geom, value in shapes(data.data, mask=valid, transform=src.transform)]
        if not features:
            raise ValueError('No valid crop-map coverage; acreage is unavailable, not zero')
        mapped = gpd.GeoDataFrame(features, crs=src.crs).to_crs(crs)
    boundary = aoi.to_crs(crs)
    mapped = gpd.clip(mapped, boundary, keep_geom_type=True)
    mapped = mapped.loc[~mapped.is_empty & (mapped.area > 0)].copy()
    if mapped.empty:
        raise ValueError('No valid crop-map footprint intersects AOI')
    areas = mapped.assign(area_m2=mapped.area).groupby('crop_code').area_m2.sum()
    crops = mapped.loc[mapped.crop_code.isin(selected)].copy()
    if not crops.empty:
        crops = crops.dissolve(by='crop_code').reset_index()
    crops['crop_name'] = crops.crop_code.map(names)
    crops['area_m2'] = crops.area
    crops['area_ha'] = crops.area_m2/10000
    crops['area_acres'] = crops.area_m2/M2_PER_ACRE
    crops['crop_year'] = crop_year
    aoi_area = float(boundary.area.sum())
    valid_area, crop_area = float(areas.sum()), float(crops.area_m2.sum())
    if valid_area > aoi_area + .01 or crop_area > valid_area + .01:
        raise ValueError('Area inventory does not reconcile to the AOI')
    folder.mkdir(parents=True, exist_ok=True)
    table = folder/'crop_summary.csv'
    fields = ['crop_code','crop_name','crop_year','area_acres','pct_of_crops']
    if isinstance(source_citation, dict):
        provider = source_citation.get('provider') or source_citation.get('name')
        reference = next((source_citation[key] for key in
                          ('download_url','direct_download_url','user_supplied_origin_page','local_file')
                          if source_citation.get(key)), None)
        source_label = ' | '.join(str(value) for value in (provider, reference) if value)
    else:
        source_label = source_citation.strip() if isinstance(source_citation, str) else ''
    if source_label:
        fields.append('source')
    records = []
    for _, row in crops.sort_values('area_m2',ascending=False).iterrows():
        records.append({'crop_code':int(row.crop_code),'crop_name':row.crop_name,'crop_year':crop_year,
            'area_m2':float(row.area_m2),'area_ha':float(row.area_ha),'area_acres':float(row.area_acres),
            'pct_aoi':float(row.area_m2)/aoi_area*100,
            'pct_mapped_crop_area':float(row.area_m2)/crop_area*100,
            'raster_source':str(crop_path),'classification_source':str(metadata)})
    with table.open('w',encoding='utf-8',newline='') as stream:
        writer = csv.DictWriter(stream,fieldnames=fields,extrasaction='ignore')
        writer.writeheader()
        writer.writerows({**record, 'pct_of_crops':record['pct_mapped_crop_area'],
                          'source':source_label} for record in records)
    spatial = folder/'crop_areas.gpkg'
    crops.to_file(spatial,layer='crop_areas',driver='GPKG')
    unknown_codes = [int(k) for k in areas.index if k not in names or k in {0,81,88}]
    return {'status':'computed_from_mapped_crop_footprints','crop_types':records,'crop_type_count':len(records),
        'total_crop_area_m2':crop_area,'total_crop_acres':crop_area/M2_PER_ACRE,
        'aoi_area_m2':aoi_area,'valid_raster_footprint_m2':valid_area,
        'outside_valid_raster_footprint_m2':max(0,aoi_area-valid_area),
        'unknown_or_unclassified_codes':unknown_codes,
        'unknown_or_unclassified_m2':float(areas.reindex(unknown_codes,fill_value=0).sum()),
        'landcover_area_m2_by_code':{str(k):float(v) for k,v in areas.items()},
        'measurement_crs':crs.to_string(),'m2_per_acre':M2_PER_ACRE,
        'crop_selection':'Planted crops, hay, seed crops, orchards and double crops; excludes fallow, pasture, background and non-crop land',
        'method':'Native valid CDL pixel polygons; exact AOI intersection. Pixel footprints are not surveyed field boundaries.',
        'sources':{'prepared_raster':str(crop_path),'classification_metadata':str(metadata),
                   'raster_sha256':hashlib.sha256(Path(crop_path).read_bytes()).hexdigest(),
                   'metadata_sha256':hashlib.sha256(Path(metadata).read_bytes()).hexdigest(),
                   'retrieval_note':'Existing local files reused; no new download. Original download URL/time unavailable unless recorded in parent handoff.'},
        'outputs':{'table':str(table),'spatial':str(spatial)}}
