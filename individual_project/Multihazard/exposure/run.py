"""Agent 2 first version: crop base, mapped SFHA, weekly drought overlap."""
import argparse
import csv
from datetime import datetime, timezone
import hashlib
import json
import os
from pathlib import Path
import re
from uuid import uuid4
import xml.etree.ElementTree as ET

import pyproj
os.environ['PROJ_DATA'] = pyproj.datadir.get_data_dir()
os.environ['PROJ_LIB'] = pyproj.datadir.get_data_dir()
import geopandas as gpd
import numpy as np
import rasterio
import rioxarray
import xarray as xr
from rasterio.features import shapes
from shapely.geometry import shape, GeometryCollection

ACRE = 4046.8564224
CROP_EXPOSURE_COLUMNS = (
    'crop_code', 'crop_name', 'crop_year', 'hazard', 'period', 'threshold',
    'crop_acres', 'exposed_acres', 'exposed_pct', 'pct_crop_type_exposed',
    'total_crop_acres', 'pct_total_crop_area_exposed', 'unmapped_acres',
)
HAZARD_SUMMARY_COLUMNS = (
    'hazard', 'period', 'threshold', 'total_crop_acres', 'exposed_acres',
    'pct_total_crop_area_exposed', 'unmapped_acres', 'status',
)


def unmapped_acres(row):
    area = row.get('unmapped_m2')
    return None if area is None else area / ACRE


def write_crop_exposure(path, rows, prep):
    references = {}
    for record in prep['records']:
        citation = record.get('source_citation')
        if isinstance(citation, dict):
            provider = citation.get('provider') or citation.get('name')
            reference = next((citation[key] for key in ('download_url', 'direct_download_url',
                              'user_supplied_origin_page', 'documentation_url', 'local_file')
                              if citation.get(key)), None)
            citation = ' | '.join(str(value) for value in (provider, reference) if value)
        if isinstance(citation, str) and citation.strip() and record.get('source'):
            references[record['source']] = citation.strip()
    for retrieval in prep.get('hail_discovery', {}).get('retrievals', []):
        if retrieval.get('status') == 'downloaded_and_verified' and retrieval.get('path') and retrieval.get('url'):
            references[retrieval['path']] = retrieval['url']

    exported = []
    for row in rows:
        sources = json.loads(row['source_reference'])
        citations = dict.fromkeys(references[source] for source in sources if source in references)
        report_row = {**row, 'unmapped_acres': unmapped_acres(row)}
        clean = {column: report_row[column] for column in CROP_EXPOSURE_COLUMNS}
        if citations:
            clean['source_reference'] = ' | '.join(citations)
        exported.append(clean)
    columns = list(CROP_EXPOSURE_COLUMNS)
    if any('source_reference' in row for row in exported):
        columns.append('source_reference')
    with path.open('w', newline='', encoding='utf-8') as stream:
        writer = csv.DictWriter(stream, fieldnames=columns)
        writer.writeheader()
        writer.writerows(exported)


def exposure_metrics(exposed_m2, crop_m2, total_crop_m2):
    if not 0 < crop_m2 <= total_crop_m2 + .01 or not 0 <= exposed_m2 <= crop_m2 + .01:
        raise ValueError('Invalid crop exposure denominator or overlap')
    return {'pct_crop_type_exposed': exposed_m2/crop_m2*100,
            'total_crop_area_m2': total_crop_m2,
            'total_crop_acres': total_crop_m2/ACRE,
            'pct_total_crop_area_exposed': exposed_m2/total_crop_m2*100}


def summarize_exposure(rows, total_crop_m2):
    groups = {}
    for row in rows:
        key = (row['hazard'],row['period'],row['threshold'])
        groups.setdefault(key,[]).append(row)
    results = []
    for (hazard,period,threshold), group in groups.items():
        exposed = sum(row['exposed_m2'] for row in group)
        if exposed > total_crop_m2 + .01:
            raise ValueError('Hazard overlap exceeds total crop area')
        coverage = sum(row['mapped_coverage_m2'] for row in group) if all(row['mapped_coverage_m2'] is not None for row in group) else None
        refs = sorted({ref for row in group for ref in json.loads(row['source_reference'])})
        results.append({'hazard':hazard,'period':period,'threshold':threshold,
            'total_crop_area_m2':total_crop_m2,'total_crop_acres':total_crop_m2/ACRE,
            'exposed_m2':exposed,'exposed_acres':exposed/ACRE,
            'pct_total_crop_area_exposed':exposed/total_crop_m2*100,
            'mapped_coverage_m2':coverage,'unmapped_m2':max(0,total_crop_m2-coverage) if coverage is not None else None,
            'status':'mapped_overlap_only','source_reference':json.dumps(refs)})
    return results


def overlap(crops, geometry):
    """Exact intersection; callers union hazards before measuring."""
    result = crops.copy()
    result.geometry = result.geometry.intersection(geometry)
    result['exposed_m2'] = result.area
    if (result.exposed_m2 > crops.crop_area_m2 + .01).any():
        raise ValueError('Exposure exceeds crop area')
    return result


def threshold_union(layers, minimum):
    pieces = [g for level, g in layers.items() if level >= minimum and not g.is_empty]
    return gpd.GeoSeries(pieces, crs=5070).union_all() if pieces else GeometryCollection()


def heat_masks(values, threshold_c):
    valid = np.isfinite(values)
    return valid, valid & (values > threshold_c)


def grid_union(mask, transform, source_crs, target_crs):
    polygons = [shape(geom) for geom, value in shapes(mask.astype('uint8'), mask=mask, transform=transform) if value == 1]
    return gpd.GeoSeries(polygons, crs=source_crs).to_crs(target_crs).union_all() if polygons else GeometryCollection()


def crop_base(path, metadata, aoi, crs):
    text = ' '.join(ET.parse(metadata).getroot().itertext())
    dictionary = text[text.index('Entity and Attribute Detail Citation:'):]
    names = {int(k): v.replace('\\n','\n').strip().splitlines()[0].strip() for k, v in re.findall(r'"(\d+)"\s+([^>]+)', dictionary)}
    selected_codes = {code for code in names if 1 <= code <= 60 or 66 <= code <= 80 or 196 <= code <= 255}
    with rasterio.open(path) as src:
        if src.crs is None:
            raise ValueError('Crop CRS missing')
        data = src.read(1, masked=True)
        valid = ~np.ma.getmaskarray(data)
        selected = valid & np.isin(data.data, list(selected_codes))
        records = [{'crop_code': int(value), 'geometry': shape(geom)} for geom, value in shapes(data.data, mask=selected, transform=src.transform)]
        if not records:
            raise ValueError('No selected crop pixels; no exposure denominator available')
        crops = gpd.GeoDataFrame(records, crs=src.crs).to_crs(crs)
    crops = gpd.clip(crops, aoi.to_crs(crs), keep_geom_type=True)
    crops = crops.loc[~crops.is_empty & (crops.area > 0)].dissolve(by='crop_code').reset_index()
    crops['crop_name'] = crops.crop_code.map(names)
    crops['crop_area_m2'] = crops.area
    crops['crop_acres'] = crops.crop_area_m2 / ACRE
    return crops, {'metadata': str(metadata), 'selected_codes': sorted(selected_codes),
                   'excluded': 'Background, fallow/idle, pasture, water, developed and other non-crop classes',
                   'mask_rule': 'Source crop mask retained; native pixel footprints trimmed exactly to AOI'}


def execute(handoff_path, config_path, output_root=None):
    handoff_path = Path(handoff_path).resolve()
    prep = json.loads(handoff_path.read_text())
    config = json.loads(Path(config_path).read_text())
    if prep.get('agent') != 'data_prep' or prep['status'] in ['failed', 'interrupted', 'running']:
        raise ValueError('An inspectable, finished Agent 1 handoff is required')
    crs = pyproj.CRS(config['measurement_crs'])
    if crs.to_epsg() != 5070:
        raise ValueError('This first exposure version supports EPSG:5070 for the contiguous US; configure an appropriate equal-area implementation before using another region')
    records = prep['records']
    def find(dataset):
        return [r for r in records if r['dataset'] == dataset and r.get('status') != 'failed' and r.get('output')]
    crop_records = find('crops')
    if len(crop_records) != 1:
        raise ValueError('Handoff must contain exactly one prepared crop base; latest hail-only runs are insufficient')
    aoi = gpd.read_file(prep['aoi']['output']).to_crs(crs)
    crop = crop_records[0]
    crops, selection = crop_base(crop['output'], crop['metadata_source'], aoi, crs)
    root = Path(output_root) if output_root is not None else Path(__file__).resolve().parents[2]/'outputs/multihazard'
    out = root/'02_exposure'/(datetime.now(timezone.utc).strftime('%Y%m%dT%H%M%SZ')+'_'+uuid4().hex[:6])
    out.mkdir(parents=True)
    crops.to_file(out/'crop_areas.gpkg', layer='crop_areas', driver='GPKG')
    aoi.to_file(out/'crop_areas.gpkg', layer='aoi', driver='GPKG')
    rows, spatial, stages = [], [], {}
    total_crop_m2 = float(crops.crop_area_m2.sum())
    def add(hazard, period, threshold, geometry, refs, coverage=None, intensity_units='', intensity_metric=''):
        result = overlap(crops, geometry)
        for _, row in result.iterrows():
            code = int(row.crop_code)
            base = float(row.crop_area_m2)
            entry = {'crop_code': code, 'crop_name': row.crop_name, 'crop_year': prep['crop_year'],
                'hazard': hazard, 'period': period, 'threshold': threshold,
                'intensity_units': intensity_units, 'intensity_metric': intensity_metric,
                'crop_area_m2': base, 'crop_acres': base/ACRE,
                'exposed_m2': float(row.exposed_m2), 'exposed_acres': float(row.exposed_m2)/ACRE,
                'exposed_pct': float(row.exposed_m2)/base*100,
                'mapped_coverage_m2': float(crops.loc[crops.crop_code.eq(code)].geometry.iloc[0].intersection(coverage).area) if coverage is not None else None,
                'status': 'mapped_overlap_only', 'source_reference': json.dumps(refs)}
            entry.update(exposure_metrics(float(row.exposed_m2),base,total_crop_m2))
            entry['unmapped_m2'] = max(0, base-entry['mapped_coverage_m2']) if coverage is not None else None
            rows.append(entry)
            if row.exposed_m2 > 0:
                spatial.append({**entry, 'geometry': row.geometry})
    fema = find('fema')
    try:
        if len(fema) != 1:
            raise ValueError('FEMA input missing or ambiguous')
        f = gpd.read_file(fema[0]['output']).to_crs(crs)
        flag = f.SFHA_TF.astype('string').str.strip().str.upper()
        if flag.isna().any() or not flag.isin(['T','F']).all():
            raise ValueError('Unknown SFHA_TF attributes')
        mapped = f.geometry.union_all()
        hazard = f.loc[flag.eq('T')].geometry.union_all()
        add('FEMA_SFHA', '2026 mapping / 2025 crops', 'SFHA_TF=T', hazard, [fema[0]['source']], mapped,
            intensity_units='zone designation', intensity_metric='SFHA_TF')
        stages['fema'] = {'status':'computed_with_limitations', 'note':'Unmapped acreage is unknown; mapped SFHA is not an observed flood.'}
    except Exception as exc:
        stages['fema'] = {'status':'blocked', 'reason':str(exc), 'exposed_acres':None}
    weekly = {}
    for record in find('drought'):
        source = Path(record['source'])
        match = re.fullmatch(r'Drought_Areas_US_D([0-4])', source.stem)
        if match:
            weekly.setdefault(record['date_label'], {})[int(match[1])] = record
    try:
        if not weekly:
            raise ValueError('No weekly USDM inputs in handoff')
        for week, layers in sorted(weekly.items()):
            if set(layers) != set(range(5)):
                raise ValueError(f'{week}: missing severity layer; no zero substitution')
            geometries = {}
            for level, record in layers.items():
                layer = gpd.read_file(record['output']).to_crs(crs)
                if not layer.empty and ('DM' not in layer or not layer.DM.eq(level).all()):
                    raise ValueError(f'{week}: severity field conflicts with source layer')
                geometries[level] = layer.geometry.union_all()
            for minimum in range(5):
                add('USDM', week, f'D{minimum}+', threshold_union(geometries, minimum), [layers[k]['source'] for k in range(minimum,5)],
                    intensity_units='USDM category', intensity_metric='cumulative_USDM_threshold')
        stages['drought'] = {'status':'computed_with_limitations','weekly_releases':len(weekly),
            'note':'Cumulative category overlap only; D0 is abnormally dry. Do not sum thresholds or weekly acreage. Source mapping completeness is not established by empty clips.'}
    except Exception as exc:
        stages['drought'] = {'status':'blocked_or_incomplete','reason':str(exc),'exposed_acres':None}
    try:
        definition = config.get('heat_definition')
        if not definition or definition['comparison'] != '>' or definition['duration'] != 'individual days':
            raise ValueError('An explicit strict daily Tmax threshold is required')
        threshold_c = (definition['tmax_threshold_f']-32)*5/9
        heat_sources = find('heat')
        if not heat_sources:
            raise ValueError('Prepared temperature inputs missing')
        dates = set()
        for record in heat_sources:
            with xr.open_dataset(record['output'],decode_coords='all') as ds:
                da = ds.tmax.rio.set_spatial_dims(x_dim='lon',y_dim='lat')
                if da.attrs.get('units') not in ['degree_Celsius','degC','degrees_Celsius']:
                    raise ValueError('Temperature units not verified as Celsius')
                transform = da.rio.transform()
                for index, date in enumerate(ds.time.values):
                    day = str(date)[:10]
                    if day in dates or not day.startswith(str(prep['crop_year'])):
                        raise ValueError('Duplicate heat date or conflicting crop year')
                    dates.add(day)
                    valid, hot = heat_masks(da.isel(time=index).values,threshold_c)
                    hazard = grid_union(hot, transform, 4326, crs)
                    coverage = grid_union(valid, transform, 4326, crs)
                    add('heat',day,f'Tmax > {definition["tmax_threshold_f"]} F ({threshold_c:g} C)',hazard,[record['source']],coverage,
                        intensity_units='degF', intensity_metric='daily_tmax_threshold')
        stages['heat'] = {'status':'computed_with_limitations','definition':definition,'threshold_c':threshold_c,
            'days':len(dates),'first_date':min(dates),'last_date':max(dates),
            'note':'Native grid footprints; no downscaling. Daily crop-location overlap, not field-scale temperature or crop damage. Only supplied dates analyzed; daily acreage must not be summed as unique land area.'}
    except Exception as exc:
        stages['heat'] = {'status':'blocked_or_incomplete','reason':str(exc),'exposed_acres':None}
    for name in ['flood_depth','hail']:
        try:
            selected=find(name)
            if name=='flood_depth' and len(selected)!=1:
                raise ValueError('Require exactly one prepared Agent 1 flood_depth scenario')
            if name=='hail':
                ready=prep.get('hazard_readiness',{}).get('hail',{})
                if ready.get('status')=='no_local_hail_reports_in_aoi':
                    stages[name]={'status':'not_applicable','reason':'Agent 1 found no local hail reports in AOI; no absence-of-hail inference.'};continue
                if ready.get('status')!='ready':raise ValueError('Agent 1 hail event readiness required')
            if not selected:raise ValueError('No prepared Agent 1 raster')
            for record in selected:
                contract=record.get('preparation_readiness',{})
                if contract.get('status')!='ready':raise ValueError('Agent 1 has not approved units/encoding/event readiness')
                if name=='flood_depth' and contract.get('canonical_units') not in ('m','ft'):
                    raise ValueError('Agent 1 must publish verified physical depth units')
                digest=hashlib.sha256(Path(record['output']).read_bytes()).hexdigest()
                if digest!=contract['output_sha256']:raise ValueError('Prepared artifact changed since Agent 1 validation')
                with rasterio.open(record['output']) as src:
                    if src.units != (contract['canonical_units'],) or src.scales != (1.,) or src.offsets != (0.,):
                        raise ValueError('Raster units or scaling differ from Agent 1 readiness')
                    data=src.read(1,masked=True);known=~np.ma.getmaskarray(data)&np.isfinite(data.data)
                    geometry=grid_union(known&(data.data>0),src.transform,src.crs,crs)
                    coverage=grid_union(known,src.transform,src.crs,crs)
                period=contract['scenario'] if name=='flood_depth' else contract['event_utc_date']
                add(name,period,'Depth >0 ft' if name=='flood_depth' else 'MESH >0 mm',
                    geometry,[record['source']],coverage,
                    intensity_units='ft' if name=='flood_depth' else contract['canonical_units'],
                    intensity_metric='positive_depth_threshold' if name=='flood_depth' else 'positive_MESH_threshold')
            stages[name]={'status':'computed_with_limitations','reason':'Consumed Agent 1 canonical physical raster and readiness evidence; no source reinterpretation.'}
        except Exception as exc:
            stages[name]={'status':'blocked','reason':str(exc),'exposed_acres':None}
    summaries = summarize_exposure(rows,total_crop_m2)
    for hazard, stage in stages.items():
        if stage['status'].startswith('blocked') or stage['status']=='not_applicable':
            summaries.append({'hazard':hazard,'period':None,'threshold':None,
                'total_crop_area_m2':total_crop_m2,'total_crop_acres':total_crop_m2/ACRE,
                'exposed_m2':None,'exposed_acres':None,'pct_total_crop_area_exposed':None,
                'mapped_coverage_m2':None,'unmapped_m2':None,'status':stage['status'],
                'source_reference':stage['reason']})
    if spatial:
        overlays = gpd.GeoDataFrame(spatial, crs=crs)
        overlays.to_file(out/'exposure_areas.gpkg', layer='exposure', driver='GPKG')
        for hazard in sorted({row['hazard'] for row in rows}):
            overlays.loc[overlays.hazard.eq(hazard)].to_file(out/'exposure_areas.gpkg',layer=hazard.lower()+'_crop_overlap',driver='GPKG')
    if rows:
        write_crop_exposure(out/'crop_exposure.csv', rows, prep)
    if summaries:
        with (out/'hazard_exposure_summary.csv').open('w',newline='',encoding='utf-8') as f:
            writer = csv.DictWriter(f, fieldnames=HAZARD_SUMMARY_COLUMNS, extrasaction='ignore')
            writer.writeheader()
            writer.writerows({**row, 'unmapped_acres': unmapped_acres(row)} for row in summaries)
    report = {'agent':'exposure','status':'partial','input_handoff':str(handoff_path),
        'input_handoff_sha256':hashlib.sha256(handoff_path.read_bytes()).hexdigest(),
        'created_at_utc':datetime.now(timezone.utc).isoformat(), 'aoi':prep['aoi'],
        'measurement_crs':crs.to_string(),'m2_per_acre':ACRE,'crop_selection':selection,
        'config':config,'stages':stages,'limitations':config['limitations'],
        'source_provenance':records,'retrieval_note':'Local prepared data reused; no downloads. Exact retrieval URLs/times are only available where recorded in input provenance.',
        'exposure_rows':rows,'hazard_summaries':summaries,
        'percentage_definitions':{'pct_total_crop_area_exposed':'100 * crop area inside this hazard / total mapped crop area in AOI',
            'pct_crop_type_exposed':'100 * this crop type inside hazard / total area of that crop type',
            'exposed_pct':'Legacy alias for pct_crop_type_exposed'},
        'next_agent_started':False}
    (out/'handoff.json').write_text(json.dumps(report,indent=2,allow_nan=False)+'\n',encoding='utf-8')
    (root/'latest_exposure.json').write_text(json.dumps({'handoff':str(out/'handoff.json'),'status':'partial'},indent=2)+'\n')
    print(f'Crop classes: {len(crops)}; crop acres: {crops.crop_acres.sum():.2f}; exposure rows: {len(rows)}')
    print(json.dumps(stages,indent=2));print(f'Handoff: {out / "handoff.json"}')
    return report


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--handoff', type=Path, required=True)
    parser.add_argument('--config',type=Path,default=Path(__file__).with_name('config.json'))
    args = parser.parse_args()
    execute(args.handoff, args.config)
