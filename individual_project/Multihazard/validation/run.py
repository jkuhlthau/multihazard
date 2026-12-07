"""Agent 5: read-only, geometry/run-bound MultiHazard audit. Never fills gaps."""
import argparse
import csv
from datetime import datetime,timezone
import hashlib
import json
import math
import os
from pathlib import Path
from uuid import uuid4
import pyproj
os.environ['PROJ_DATA']=pyproj.datadir.get_data_dir();os.environ['PROJ_LIB']=pyproj.datadir.get_data_dir()
import geopandas as gpd
import numpy as np
import rasterio
from rasterio.features import shapes
from shapely.geometry import shape,GeometryCollection

ACRE=4046.8564224


def sha(path):return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def read_csv(path):
    with Path(path).open(encoding='utf-8-sig') as stream:return list(csv.DictReader(stream))


def number(value):return float(value) if value not in [None,'','N/A'] else None


def benchmark_price_conversion_valid(price):
    if 'published_value' not in price:
        return True
    query=price.get('query',{})
    if price.get('published_unit')!='$ / CWT' or query.get('unit_desc')!='$ / CWT':
        return False
    if price.get('unit')=='$ / LB':
        divisor=100
    elif (price.get('unit'),query.get('commodity_desc'),query.get('util_practice_desc'))==('$ / BU','SORGHUM','GRAIN'):
        divisor=100/56
    else:
        return False
    return math.isclose(price['value'],price['published_value']/divisor,rel_tol=1e-9)


def flood_depth_units_valid(path, contract):
    canonical = contract.get('canonical_units')
    with rasterio.open(path) as raster:
        if (canonical not in ('m', 'ft') or raster.units != (canonical,)
                or raster.scales != (1.,) or raster.offsets != (0.,)):
            return False
    if canonical == 'm':
        return True  # Historical Agent 1 contracts recorded their physical depths in meters.
    declaration = contract.get('declaration', {})
    meters_per_unit = {'ft': 1., 'm': .3048}.get(declaration.get('physical_units'))
    if meters_per_unit is None:
        return False
    try:
        return (math.isclose(contract['raw_scale_to_feet'], float(declaration['raw_scale']) / meters_per_unit)
                and math.isclose(contract['raw_offset_feet'], float(declaration['raw_offset']) / meters_per_unit))
    except (KeyError, TypeError, ValueError):
        return False


def write_csv(path,rows):
    rows = [
        {**{key: value for key, value in row.items() if key != 'difference_m2'},
         **({'difference_acres': row['difference_m2'] / ACRE} if 'difference_m2' in row else {})}
        for row in rows
    ]
    fields=list(dict.fromkeys(k for row in rows for k in row))
    with path.open('w',newline='',encoding='utf-8') as stream:
        writer=csv.DictWriter(stream,fieldnames=fields);writer.writeheader();writer.writerows(rows)


def geometry(path,layer=None,field=None,value=None):
    frame=gpd.read_file(path,layer=layer)
    if field:
        if field not in frame:raise ValueError('AOI selection field missing')
        frame=frame.loc[frame[field].astype(str).eq(str(value))]
    if frame.empty or frame.crs is None:raise ValueError('AOI has no matching geometry or CRS')
    result=frame.to_crs(5070).geometry.union_all()
    if result.is_empty or not result.is_valid or result.geom_type not in ['Polygon','MultiPolygon']:raise ValueError('AOI must be valid polygon geometry')
    return result


def coverage(row):
    total=float(row['crop_area_m2']);exposed=float(row['exposed_m2']);mapped=row.get('mapped_coverage_m2')
    assessed=exposed if mapped is None else float(mapped)
    if not -.1<=exposed<=assessed+.1 or assessed>total+.1:raise ValueError('Exposure/coverage exceeds denominator')
    unknown=max(0,total-assessed)
    return {'assessed_crop_acres':assessed/ACRE,'unassessed_crop_acres':unknown/ACRE,
        'known_exposed_acres':exposed/ACRE,'total_crop_acres':total/ACRE,
        'coverage_basis':'confirmed positive overlap only; outside coverage unknown' if mapped is None else 'upstream valid mapped footprint',
        'zero_exposure_status':'unknown_outside_assessed_area' if exposed==0 and unknown>.1 else 'verified_zero_within_assessed_area' if exposed==0 else 'positive_exposure',
        'percentage_denominator':'all mapped AOI acres of the same crop; a known minimum when coverage is partial',
        'pct_of_all_crop_type':100*exposed/total if total else None,
        'pct_of_assessed_crop':100*exposed/assessed if assessed else None}


def check_parts(row,counties,spatial_geometry,year,products,allow_national=False):
    """Independent area/value reconciliation; does not call Agent 4 helpers."""
    acres=number(row.get('exposed_acres'))
    if acres is None:return []
    parts=json.loads(row.get('geographic_benchmarks_json') or '[]');errors=[]
    valued=number(row['valued_acres']) or 0;unvalued=number(row['unvalued_acres']) or 0
    if abs(valued+unvalued-acres)>1e-6:errors.append('valued + unvalued acres do not equal exposed acres')
    if parts and abs(sum(p['acres'] for p in parts)-acres)>1e-6:errors.append('geographic portions do not reconcile')
    value=0;known=0
    product=products.get(str(row.get('crop_code')))
    for part in parts:
        state=str(part['state_fips']).zfill(2);county=str(part.get('county_fips','')).zfill(3) if part.get('county_fips') else ''
        region=counties.loc[counties.STATEFP.astype(str).eq(state)]
        if county:region=region.loc[region.COUNTYFP.astype(str).eq(county)]
        if region.empty:errors.append('valuation geography is absent from AOI counties');continue
        if spatial_geometry is not None:
            expected=spatial_geometry.intersection(region.geometry.union_all()).area/ACRE
            if abs(expected-part['acres'])*ACRE>.1:errors.append('portion acres disagree with geographic intersection')
        for key,stat,period in [('yield_used','YIELD','YEAR'),('price','PRICE RECEIVED','MARKETING YEAR')]:
            b=part.get(key)
            if not b:continue
            q=b.get('query',{});geo=b.get('geography',{})
            if q.get('year')!=str(year) or q.get('statisticcat_desc')!=stat or q.get('reference_period_desc')!=period:
                errors.append('benchmark year/statistic/reporting period mismatch')
            level=geo.get('agg_level_desc')
            if level=='NATIONAL':
                flag='national_yield_fallback' if key=='yield_used' else 'national_price_fallback'
                if not allow_national or part.get(flag) is not True or geo.get('state_ansi') or geo.get('county_ansi'):
                    errors.append('national benchmark was not authorized or labeled')
            else:
                if str(geo.get('state_ansi','')).zfill(2)!=state:errors.append('benchmark state mismatch')
                if key=='price' and level!='STATE':errors.append('price is not the required state benchmark')
            if key=='yield_used':
                if geo.get('agg_level_desc')=='COUNTY' and str(geo.get('county_ansi','')).zfill(3)!=county:errors.append('county yield geography mismatch')
                if b.get('value') is not None and geo.get('agg_level_desc')=='STATE' and not part.get('state_yield_fallback'):errors.append('state yield not labeled as county fallback')
            if product:
                for f in ['commodity_desc','class_desc','util_practice_desc']:
                    if q.get(f)!=product[f]:errors.append('benchmark crop product mismatch')
            if q.get('prodn_practice_desc')!='ALL PRODUCTION PRACTICES':
                errors.append('benchmark must use aggregate production')
            if b.get('value') is not None and b.get('source_record'):
                if any(str(b['source_record'].get(field,'')).strip()!=str(expected) for field,expected in q.items()):
                    errors.append('cited observation metadata differs from benchmark query')
                try:raw=float(str(b['source_record']['Value']).replace(',',''))
                except (ValueError,KeyError):raw=None
                if raw!=b['value']:errors.append('benchmark numeric value disagrees with cited observation')
        y=part.get('yield_used',{});p=part.get('price',{})
        if part.get('value_per_acre') is not None:
            if y.get('value') is None or p.get('value') is None:errors.append('dollar value computed without both benchmarks');continue
            unit=y.get('unit','').removesuffix(' / ACRE')
            if y.get('unit')!=unit+' / ACRE' or p.get('unit')!='$ / '+unit:errors.append('yield/price units do not cancel')
            if not benchmark_price_conversion_valid(p):errors.append('published price conversion mismatch')
            if abs(part['value_per_acre']-y['value']*p['value'])>1e-6:errors.append('per-acre multiplication mismatch')
            value+=part['acres']*part['value_per_acre'];known+=part['acres']
    if abs(known-valued)>1e-6:errors.append('valued acreage disagrees with verified portions')
    dollars=number(row.get('exposed_crop_value_usd'))
    if known>0:
        if dollars is None or abs(dollars-value)>max(.01,abs(value)*1e-8):errors.append('dollar total mismatch')
        per_acre=number(row.get('benchmark_crop_value_per_acre'))
        if per_acre is None or abs(per_acre-value/known)>1e-6:errors.append('weighted value per acre mismatch')
        if unvalued>1e-6 and row['valuation_status']!='partial_total':errors.append('partial dollar total not labeled')
    elif acres>0 and dollars is not None:errors.append('unvalued exposure has a numeric dollar value')
    return errors


def execute(config_path,output_root=None):
    config_path=Path(config_path).resolve();cfg=json.loads(config_path.read_text())
    resolve=lambda value:(config_path.parent/value).resolve()
    if not cfg.get('risk_handoff') or not cfg.get('risk_run_id'):
        raise ValueError('Set risk_handoff and risk_run_id for the selected Agent 4 run')
    risk_path=resolve(cfg['risk_handoff']);risk=json.loads(risk_path.read_text())
    if risk_path.parent.name!=cfg['risk_run_id']:raise ValueError('Configured risk run ID does not match the selected handoff')
    if risk.get('agent')!='risk':raise ValueError('Agent 4 handoff required')
    if cfg.get('aoi_geometry'):
        aoi_path=resolve(cfg['aoi_geometry']);aoi=geometry(aoi_path,cfg.get('aoi_layer'),cfg.get('aoi_field'),cfg.get('aoi_value'))
    else:
        prep_cfg_path=resolve(cfg['data_prep_config']);pc=json.loads(prep_cfg_path.read_text())
        aoi_path=(prep_cfg_path.parent/pc['input_root']/pc['aoi']).resolve()
        aoi=geometry(aoi_path,pc.get('aoi_layer'),pc.get('aoi_field'),pc.get('aoi_value'))
    checks=[]
    def add(name,status,detail,**metrics):checks.append({'check':name,'status':status,'detail':detail,**metrics})
    def match(name,path):
        difference=aoi.symmetric_difference(geometry(path)).area
        add(name,'PASS' if difference<.1 else 'FAIL','Actual geometry comparison, not AOI name',difference_m2=difference)
        return difference<.1
    if cfg.get('risk_config'):
        risk_cfg_path=resolve(cfg['risk_config']);current=json.loads(risk_cfg_path.read_text())
        current_exposure=(risk_cfg_path.parent/current['exposure_handoff']).resolve() if current.get('exposure_handoff') else None
        config_matches=(current_exposure==Path(risk['exposure_handoff']).resolve() and current['valuation_year']==risk['valuation_year'])
        add('selected_run_matches_current_risk_configuration','PASS' if config_matches else 'FAIL','Explicit run must match current configured exposure handoff and valuation year; no latest-output guessing.')
        policy_keys=['valuation_basis','valuation_source','yield_geography_policy','price_geography_policy','allow_same_year_national_fallback','crop_products']
        changed=[key for key in policy_keys if current.get(key)!=risk['config'].get(key)]
        add('risk_policy_snapshot_matches','WARNING' if changed else 'PASS','Policy changes after a report was generated require a new report.',changed_fields=changed)
    match('risk_aoi_matches_configuration',risk['aoi']['output'])
    exposure_path=Path(risk['exposure_handoff']);exposure=json.loads(exposure_path.read_text())
    match('exposure_aoi_matches_configuration',exposure['aoi']['output'])
    crop_years={r['crop_year'] for r in exposure['exposure_rows']}
    add('crop_year_consistency','PASS' if crop_years=={risk['config']['crop_year']} else 'FAIL','Crop year is distinct from valuation year; verify both explicitly.')
    add('risk_to_exposure_hash','PASS' if sha(exposure_path)==risk['exposure_handoff_sha256'] else 'FAIL','Explicit Agent 4 lineage and content hash',exposure_run_id=exposure_path.parent.name)
    prep_path=Path(exposure['input_handoff']);prep=json.loads(prep_path.read_text())
    match('preparation_aoi_matches_configuration',prep['aoi']['output'])
    add('exposure_to_preparation_hash','PASS' if sha(prep_path)==exposure['input_handoff_sha256'] else 'FAIL','Explicit Agent 2 lineage',preparation_run_id=prep_path.parent.name)
    crops=gpd.read_file(exposure_path.parent/'crop_areas.gpkg',layer='crop_areas').to_crs(5070)
    add('crop_geometries_inside_aoi','PASS' if crops.geometry.difference(aoi).area.sum()<.1 else 'FAIL','Known crop footprints must stay in configured AOI',crop_acres=float(crops.area.sum())/ACRE)
    coverage_rows=[];bad_percent=0
    for row in exposure['exposure_rows']:
        try:c=coverage(row)
        except ValueError as exc:add('exposure_coverage_bounds','FAIL',str(exc));continue
        if abs(row['pct_crop_type_exposed']-c['pct_of_all_crop_type'])>1e-7:bad_percent+=1
        if abs(row['pct_total_crop_area_exposed']-100*row['exposed_m2']/row['total_crop_area_m2'])>1e-7:bad_percent+=1
        coverage_rows.append({**{k:row[k] for k in ['hazard','period','threshold','crop_code','crop_name']},**c})
    add('exposure_percentage_denominators','FAIL' if bad_percent else 'PASS','Checked both stated AOI crop-type and all-crop denominators',mismatches=bad_percent)
    for hazard,relative in cfg.get('vulnerability_handoffs',{}).items():
        vp=resolve(relative);vh=json.loads(vp.read_text())
        match('vulnerability_aoi_'+hazard,vh['aoi']['output'])
        lineage=vh.get('citations',{}).get('exposure_handoff')
        add('vulnerability_lineage_'+hazard,'PASS' if lineage and Path(lineage).resolve()==exposure_path else 'FAIL','Must reference the same selected Agent 2 run.')
        if vh['status'].startswith('not_applicable'):
            add('vulnerability_percentages_'+hazard,'NOT CHECKED','N/A upstream; no applicable percentage denominator. N/A is not a numerical zero.');continue
        spec={'flood':('flood_drainage_vulnerability.csv','poorly_or_very_poorly_drained_acres','flooded_crop_acres','pct_poorly_or_very_poorly_drained'),
              'drought':('drought_vulnerability.csv','low_or_very_low_storage_acres','exposed_crop_acres','pct_low_or_very_low_storage'),
              'heat':('heat_vulnerability_audit.csv','vulnerable_crop_acres','heat_exposed_acres','pct_heat_exposed_crop_vulnerable'),
              'hail':('hail_vulnerability_audit.csv','exposed_crop_acres_in_band','crop_acres_in_aoi','pct_crop_area_in_band')}.get(hazard)
        if not spec:add('vulnerability_percentages_'+hazard,'NOT CHECKED','No generic percentage adapter for this handoff.');continue
        file,numerator,denominator,pct=spec;errors=0
        detail_rows=vh['indicator_rows'] if hazard=='flood' and 'indicator_rows' in vh else read_csv(vp.parent/file)
        for r in detail_rows:
            n=number(r[numerator]);d=number(r[denominator]);p=number(r[pct])
            if n<0 or n>d+1e-7 or (d==0 and p is not None) or (d>0 and (p is None or abs(p-100*n/d)>1e-6)):errors+=1
            if hazard=='hail':
                d=number(r['all_positive_hail_crop_acres_this_event']);p=number(r['pct_hail_exposed_crop_in_band'])
                if (d==0 and p is not None) or (d>0 and (p is None or abs(p-100*n/d)>1e-6)):errors+=1
        add('vulnerability_percentages_'+hazard,'FAIL' if errors else 'PASS','Same crop, event/band/threshold denominator; no-exposure percentages must remain unavailable.',mismatches=errors)
    for hazard in sorted({r['hazard'] for r in coverage_rows}):
        subset=[r for r in coverage_rows if r['hazard']==hazard];partial=sum(r['unassessed_crop_acres']>.1/ACRE for r in subset)
        add('coverage_'+hazard,'WARNING' if partial else 'PASS','Coverage checked independently by crop and period; repeated row acres are not a unique seasonal total.',rows=len(subset),rows_with_unknown_coverage=partial)
    # Every prepared source gets a separate scope entry, including auxiliary datasets.
    source_coverage=[]
    for record in prep['records']:
        dataset=record['dataset'];status='DOCUMENTED' if dataset in ['crops','fema','heat','drought','counties'] else 'NOT_CHECKED'
        if dataset in ['flood_depth','draft_dfirm_depth','hail']:
            contract=record.get('preparation_readiness',{})
            status='DOCUMENTED' if contract.get('status')=='ready' else 'UNKNOWN'
            if status=='DOCUMENTED':add('prepared_artifact_integrity_'+dataset,'PASS' if sha(record['output'])==contract['output_sha256'] else 'FAIL','Prepared raster must still match Agent 1 approved artifact hash.')
            if status=='DOCUMENTED' and dataset=='flood_depth':
                units_ok = flood_depth_units_valid(record['output'], contract)
                add('prepared_flood_depth_units','PASS' if units_ok else 'FAIL',
                    'Raster units, identity scaling, and the raw-to-feet conversion must agree with Agent 1. Historical meter rasters retain their original units.')
        source_coverage.append({'dataset':dataset,'source':record.get('source'),'prepared_output':record.get('output'),
            'preparation_status':record['status'],'coverage_audit_status':status,
            'note':'See crop/period coverage table for assessed and unassessed acres; extent overlap alone does not prove complete coverage.' if status=='DOCUMENTED' else 'Not a verified quantitative coverage assessment; unknown remains unknown.'})
        if dataset in ['crops','spei'] and record.get('output'):
            with rasterio.open(record['output']) as ds:
                array=ds.read(1,masked=True);valid=~np.ma.getmaskarray(array)&np.isfinite(array.data)
                cells=[shape(poly) for poly,value in shapes(valid.astype('uint8'),mask=valid,transform=ds.transform) if value==1]
                footprint=gpd.GeoSeries(cells,crs=ds.crs).to_crs(5070).union_all() if cells else GeometryCollection()
            for _,crop in crops.iterrows():
                assessed=crop.geometry.intersection(footprint).area;total=crop.geometry.area
                coverage_rows.append({'hazard':dataset+'_valid_values','period':'supplied raster','threshold':'valid finite cells',
                    'crop_code':int(crop.crop_code),'crop_name':crop.crop_name,'assessed_crop_acres':assessed/ACRE,
                    'unassessed_crop_acres':max(0,total-assessed)/ACRE,'total_crop_acres':total/ACRE,
                    'coverage_basis':'Finite unmasked source cells only; does not resolve SPEI observation date or hazard definition.'})
            unknown_land=aoi.difference(footprint).area/ACRE
            add('raster_coverage_'+dataset,'WARNING' if unknown_land>1e-6 else 'PASS','Actual valid pixel footprints intersected with AOI/crops. Unknown crop area in unobserved land is not assumed zero.',unassessed_land_acres=unknown_land)
        elif status=='UNKNOWN':
            for _,crop in crops.iterrows():
                coverage_rows.append({'hazard':dataset+'_unapproved_input','period':record.get('date_label') or 'unresolved',
                    'threshold':'Agent 1 readiness unavailable','crop_code':int(crop.crop_code),'crop_name':crop.crop_name,
                    'assessed_crop_acres':0,'unassessed_crop_acres':crop.geometry.area/ACRE,'total_crop_acres':crop.geometry.area/ACRE,
                    'coverage_basis':'Not quantitatively assessed because source readiness is unresolved; this is not verified zero hazard.'})
    for hazard,stage in exposure['stages'].items():
        if stage['status'].startswith('blocked'):add('unavailable_'+hazard,'WARNING',stage['reason'])
    if any(r['coverage_audit_status'] in ['UNKNOWN','NOT_CHECKED'] for r in source_coverage):
        add('source_dataset_coverage_limits','WARNING','Some prepared sources lack resolved quantitative coverage/readiness. Listed separately in dataset_coverage.csv; no zero-coverage inference.')
    soil=prep
    if cfg.get('soil_handoff'):
        soil=json.loads(resolve(cfg['soil_handoff']).read_text())
    soil_layers=[Path(r['output']).parent/'crop_soil_properties.gpkg' for r in soil['records']
                 if r['dataset']=='gnatsgo' and r.get('output') and r.get('status')!='failed']
    if len(soil_layers)==1 and soil_layers[0].is_file():
        if match('soil_aoi_matches_configuration',soil['aoi']['output']):
            props=gpd.read_file(soil_layers[0]).to_crs(5070)
            for field in ['drclassdcd','aws0100wta']:
                for _,crop in crops.iterrows():
                    sub=props.loc[props.crop_code.eq(crop.crop_code)];known=sub.loc[sub[field].notna()].geometry.union_all()
                    assessed=crop.geometry.intersection(known).area;total=crop.geometry.area
                    coverage_rows.append({'hazard':'soil_'+field,'period':'soil snapshot','threshold':'known attribute',
                        'crop_code':int(crop.crop_code),'crop_name':crop.crop_name,'assessed_crop_acres':assessed/ACRE,
                        'unassessed_crop_acres':max(0,total-assessed)/ACRE,'total_crop_acres':total/ACRE,
                        'coverage_basis':'spatial coverage AND non-null attribute; absent ratings remain unknown'})
                unknown=props.loc[props[field].isna()].area.sum()/ACRE
                add('coverage_soil_'+field,'WARNING' if unknown>1e-7 else 'PASS','Soil geometry is not sufficient; individual property ratings checked.',unknown_property_acres=float(unknown))
    else:add('soil_covariate_coverage','NOT CHECKED','No unique prepared crop-soil layer in the selected preparation handoff.')
    risk_folder=risk_path.parent
    main=read_csv(risk_folder/'exposed_crop_value.csv')
    if risk.get('include_zero_exposure') is False:
        report_files=[main,read_csv(risk_folder/'hazard_value_summary.csv')]
        geo_path=risk_folder/'geographic_valuations.csv'
        if geo_path.exists():report_files.append(read_csv(geo_path))
        add('zero_exposure_reporting','PASS' if all(number(row['exposed_acres'])!=0
            for rows in report_files for row in rows) else 'FAIL',
            'Final report CSVs omit exact zero exposure and retain unknown acreage.')
    audit_path=risk_folder/'exposed_crop_value_audit.csv'
    audit=read_csv(audit_path) if audit_path.exists() else main
    if risk['valuation_basis']=='exposure':
        lookup={(int(r['crop_code']),r['hazard'],r['period'],r['threshold']):r for r in exposure['exposure_rows']}
        mismatches=0
        for r in audit:
            key=(int(r['crop_code']),r['hazard'],r['event_or_scenario'],r['intensity_band_or_threshold'])
            original=lookup.get(key)
            if original is None or abs(number(r['exposed_acres'])-original['exposed_acres'])>1e-8:mismatches+=1
        add('risk_acres_reconcile_upstream','PASS' if not mismatches and len(audit)==len(lookup) else 'FAIL','Audit retains every exposure record even when main report condenses N/A.',mismatches=mismatches)
    else:
        expected={}
        specs={'flood':('flood_drainage_vulnerability.csv','poorly_or_very_poorly_drained_acres'),
               'drought':('drought_vulnerability.csv','low_or_very_low_storage_acres'),
               'heat':('heat_vulnerability_audit.csv','vulnerable_crop_acres'),
               'hail':('hail_vulnerability_audit.csv','exposed_crop_acres_in_band')}
        for hazard,info in risk.get('vulnerability_handoffs',{}).items():
            path=Path(info['path']);hand=json.loads(path.read_text())
            if hand['status'].startswith('not_applicable'):
                expected[(-1,hazard,'supplied analysis period','N/A')]=None;continue
            filename,field=specs[hazard]
            detail_rows=hand['indicator_rows'] if hazard=='flood' and 'indicator_rows' in hand else read_csv(path.parent/filename)
            for r in detail_rows:
                period=r.get('scenario') or r.get('period') or r.get('date') or r.get('event_utc_date')
                band=r.get('depth_band') or r.get('threshold') or r.get('hail_size_band') or 'Tmax >95 F'
                expected[(int(r['crop_code']),hazard,period,band)]=number(r[field])
        errors=0
        for r in audit:
            key=(int(r['crop_code']),r['hazard'],r['event_or_scenario'],r['intensity_band_or_threshold']);value=number(r['exposed_acres'])
            if key not in expected or (value is None)!=(expected.get(key) is None) or (value is not None and abs(value-expected[key])>1e-7):errors+=1
        add('risk_acres_reconcile_upstream','PASS' if not errors and len(audit)==len(expected) else 'FAIL','Compared to Agent 3 criterion acres, not parent hazard exposure.',mismatches=errors)
    counties=gpd.read_file(risk['county_boundaries']).to_crs(5070);counties=counties.loc[counties.intersects(aoi)].copy()
    county_coverage=counties.geometry.union_all()
    county_unknown=sum(crops.geometry.difference(county_coverage).area)/ACRE
    add('county_boundary_coverage','WARNING' if county_unknown>1e-6 else 'PASS','Check county coverage against known crop footprints, not county labels.',unassessed_crop_acres=county_unknown)
    spatial={}
    if (exposure_path.parent/'exposure_areas.gpkg').exists():
        for key,group in gpd.read_file(exposure_path.parent/'exposure_areas.gpkg',layer='exposure').to_crs(5070).groupby(['crop_code','hazard','period','threshold']):spatial[key]=group.geometry.union_all()
    if risk['valuation_basis']=='vulnerability':
        spatial={}
        layers={'flood':('flood_crop_drainage.gpkg','crop_depth_drainage',['crop_code','depth_band']),
            'drought':('drought_crop_soils.gpkg','crop_drought_storage',['crop_code','period','threshold']),
            'heat':('heat_crop_soils.gpkg','heat_crop_soil_overlap',['crop_code','date']),
            'hail':('hail_crop_bands.gpkg','crop_hail_size_bands',['crop_code','event_utc_date','hail_size_band'])}
        for hazard,info in risk.get('vulnerability_handoffs',{}).items():
            path=Path(info['path']);name,layer,fields=layers[hazard]
            if not (path.parent/name).exists():continue
            frame=gpd.read_file(path.parent/name,layer=layer).to_crs(5070)
            if hazard=='flood':frame=frame.loc[frame.drclassdcd.astype('string').str.lower().isin(['poorly drained','very poorly drained'])]
            elif hazard in ['heat','drought']:frame=frame.loc[frame.storage_class.isin(['low','very_low'])]
            lookup={key:group.geometry.union_all() for key,group in frame.groupby(fields)}
            for r in audit:
                if r['hazard']!=hazard:continue
                code=int(r['crop_code']);period=r['event_or_scenario'];band=r['intensity_band_or_threshold']
                key=(code,band) if hazard=='flood' else (code,period) if hazard=='heat' else (code,period,band)
                if key in lookup:spatial[(code,hazard,period,band)]=lookup[key]
    whole=next((c.geometry for _,c in counties.iterrows() if aoi.difference(c.geometry).area<.1),None)
    allocation_errors=[];benchmark_count=0;unsupported=0
    for row in audit:
        key=(int(row['crop_code']),row['hazard'],row['event_or_scenario'],row['intensity_band_or_threshold'])
        geom=spatial.get(key)
        if (number(row.get('exposed_acres')) or 0)>0 and geom is None and whole is None:unsupported+=1
        errors=check_parts(row,counties,geom,risk['valuation_year'],risk['config']['crop_products'],
                           allow_national=risk['config'].get('allow_same_year_national_fallback') is True)
        allocation_errors.extend(errors)
        benchmark_count+=sum(p.get('value_per_acre') is not None for p in json.loads(row.get('geographic_benchmarks_json') or '[]'))
    add('geographic_benchmarks_and_value_reconciliation','FAIL' if allocation_errors else 'PASS','Verified actual geography portions, year/product/practice/period, matching units, valued/unvalued acres and partial-total labels.',errors=dict(__import__('collections').Counter(allocation_errors)),valued_portions=benchmark_count)
    if unsupported:add('geographic_spatial_support','NOT CHECKED','Some positive multi-geography rows lack a matching criterion/exposure geometry. Acre allocation is not independently verified.',unsupported_rows=unsupported)
    if not benchmark_count:add('actual_benchmark_values','NOT CHECKED','No compatible yield/price pair in this run. Missing inputs were not replaced with zero.')
    if risk['config'].get('yield_geography_policy')=='county_portions' and str(risk.get('yield_geography_policy','')).startswith('STATE yields'):
        add('risk_policy_description','WARNING','Agent 4 handoff has a legacy state-yield policy description despite county_portions configuration. Actual benchmark queries and portions were checked above; update the report description in a future Agent 4 run.')
    for r in main:
        if r.get('result')=='N/A' and r['hazard']=='heat':
            selected=[x for x in coverage_rows if x['hazard']=='heat']
            valid=selected and all(x['known_exposed_acres']==0 and x['unassessed_crop_acres']<.1/ACRE for x in selected)
            add('heat_na_has_valid_zero_evidence','PASS' if valid else 'FAIL','N/A requires valid temperature coverage and no exceedances.')
    total_errors=0;keys=set()
    grouping=lambda r:(r['hazard'],r['event_or_scenario'],r['intensity_band_or_threshold'],r.get('vulnerability_type','hazard_exposure'))
    if any(r['row_type'] not in ['detail','status'] for r in main):total_errors+=1
    for total in read_csv(risk_folder/'hazard_value_summary.csv'):
        k=grouping(total)
        if k in keys:total_errors+=1
        keys.add(k);group=[r for r in main if grouping(r)==k]
        if not group:total_errors+=1;continue
        for field in ['valued_acres','unvalued_acres']:
            if abs((number(total[field]) or 0)-sum(number(r[field]) or 0 for r in group))>1e-6:total_errors+=1
        valued=number(total['valued_acres']) or 0;unvalued=number(total['unvalued_acres']) or 0
        if valued>0:
            expected=sum(number(r['exposed_crop_value_usd']) or 0 for r in group)
            if number(total['exposed_crop_value_usd']) is None or abs(number(total['exposed_crop_value_usd'])-expected)>.01:total_errors+=1
            if unvalued>1e-6 and total['valuation_status']!='partial_total':total_errors+=1
    add('totals_and_no_detail_double_count','FAIL' if total_errors else 'PASS','Totals checked against main detail only, never added to geographic detail or repeated event/threshold groups.',mismatches=total_errors)
    # A second calculation is useful but is NOT an independent external GIS result.
    candidates=exposure['exposure_rows']
    spot=next((r for r in candidates if r['hazard']=='FEMA_SFHA' and r['exposed_m2']>0),next((r for r in candidates if r['exposed_m2']>0),candidates[0]))
    recalculated=None
    if spot['hazard']=='FEMA_SFHA':
        flood_record=next((r for r in prep['records'] if r['dataset']=='fema' and r.get('output')),None)
        if flood_record:
            mapped=gpd.read_file(flood_record['output']).to_crs(5070)
            wet=mapped.loc[mapped.SFHA_TF.astype(str).str.upper().eq('T')].geometry.union_all()
            crop=crops.loc[crops.crop_code.eq(spot['crop_code'])].geometry.union_all()
            recalculated=crop.intersection(wet).intersection(aoi).area/ACRE
    else:
        saved=spatial.get((spot['crop_code'],spot['hazard'],spot['period'],spot['threshold']))
        if saved is not None:recalculated=saved.intersection(aoi).area/ACRE
    add('internal_gis_spot_recalculation','NOT CHECKED' if recalculated is None else 'PASS' if abs(recalculated-spot['exposed_acres'])<1e-6 else 'FAIL','Same software/source lineage; not independent GIS evidence.',crop=spot['crop_name'],hazard=spot['hazard'],period=spot['period'],threshold=spot['threshold'],reported_acres=spot['exposed_acres'],recalculated_acres=recalculated)
    independent=cfg.get('independent_gis_result')
    if independent:
        external=json.loads(resolve(independent).read_text())
        matches=(external.get('risk_run_id')==cfg['risk_run_id'] and external.get('exposure_run_id')==exposure_path.parent.name and external.get('crop_code')==spot['crop_code'] and external.get('hazard')==spot['hazard'] and external.get('period')==spot['period'] and external.get('threshold')==spot['threshold'] and external.get('independent_method') and external.get('aoi_geometry') and aoi.symmetric_difference(geometry(external['aoi_geometry'])).area<.1)
        add('independent_gis_spot_check','PASS' if matches and abs(external['acres']-spot['exposed_acres'])<cfg.get('acre_tolerance',.01) else 'FAIL','Compared independently supplied GIS result only after run/scenario/geometry matching.')
    else:add('independent_gis_spot_check','NOT CHECKED','No matching independent GIS export with AOI geometry, run IDs, crop/scenario identifiers, method and acreage. Older Insurance verification is not a matching independent result.',selected_crop=spot['crop_name'],selected_hazard=spot['hazard'],selected_period=spot['period'])
    root=Path(output_root) if output_root else Path(__file__).resolve().parents[2]/'outputs/multihazard'
    out=root/'05_validation'/(datetime.now(timezone.utc).strftime('%Y%m%dT%H%M%SZ')+'_'+uuid4().hex[:6]);out.mkdir(parents=True)
    write_csv(out/'coverage_by_crop_period.csv',coverage_rows);write_csv(out/'dataset_coverage.csv',source_coverage)
    write_csv(out/'checks.csv',[{**c,**({'errors':json.dumps(c['errors'])} if 'errors' in c else {})} for c in checks])
    status='FAIL' if any(c['status']=='FAIL' for c in checks) else 'INCOMPLETE' if any(c['status'] in ['WARNING','NOT CHECKED'] for c in checks) else 'PASS'
    report={'agent':'validation','status':status,'example_only':cfg.get('example_only',False),'risk_run_id':cfg['risk_run_id'],
        'exposure_run_id':exposure_path.parent.name,'preparation_run_id':prep_path.parent.name,'aoi_source':str(aoi_path),
        'aoi_geometry_sha256':hashlib.sha256(aoi.wkb).hexdigest(),'checks':checks,
        'sources':{'risk_handoff':str(risk_path),'risk_handoff_sha256':sha(risk_path),'exposure_handoff':str(exposure_path),'preparation_handoff':str(prep_path)},
        'independent_spot_check':'See explicitly separate internal and independent checks.','config':cfg}
    (out/'handoff.json').write_text(json.dumps(report,indent=2)+'\n')
    lines=['AGENT 5 VALIDATION: '+status, 'Example only: '+str(cfg.get('example_only',False)), 'AOI: '+str(aoi_path),'Risk run: '+cfg['risk_run_id'],'']
    lines += [c['status']+' | '+c['check']+' | '+c['detail'] for c in checks]
    (out/'summary.txt').write_text('\n'.join(lines)+'\n')
    (root/'latest_validation.json').write_text(json.dumps({'handoff':str(out/'handoff.json'),'status':status},indent=2)+'\n')
    print('Validation:',status,out/'summary.txt');return out


if __name__=='__main__':
    parser=argparse.ArgumentParser(description=__doc__);parser.add_argument('--config',type=Path,default=Path(__file__).with_name('config.json'))
    parser.add_argument('--report',choices=['exposed_crop_value','simulated_loss','numerical_loss','drought_yield_loss','hail_yield_loss'],default='exposed_crop_value')
    parser.add_argument('--vulnerability-handoff',type=Path)
    parser.add_argument('--risk-handoff',type=Path)
    parser.add_argument('--output',type=Path)
    args=parser.parse_args()
    if args.report=='hail_yield_loss':
        if not args.vulnerability_handoff or not args.output:
            parser.error('hail_yield_loss requires --vulnerability-handoff and --output')
        from hail_yield import validate as hail_validate
        result=hail_validate(args.vulnerability_handoff,args.output)
        print('Hail yield validation:',result['status'])
        raise SystemExit(1 if result['status']=='FAIL' else 0)
    elif args.report=='drought_yield_loss':
        if not args.vulnerability_handoff or not args.output:
            parser.error('drought_yield_loss requires --vulnerability-handoff and --output')
        from drought_yield import validate as drought_validate
        result=drought_validate(args.vulnerability_handoff,args.output)
        print('Drought yield validation:',result['status'])
        raise SystemExit(1 if result['status']=='FAIL' else 0)
    elif args.report=='numerical_loss':
        if not args.risk_handoff or not args.output:
            parser.error('numerical_loss requires --risk-handoff and --output (a new audit folder)')
        from numerical import validate
        result=validate(args.risk_handoff,args.output)
        print('Numerical validation:',result['status'])
        raise SystemExit(1 if result['status']=='FAIL' else 0)
    elif args.report=='simulated_loss':
        from simulation import execute as simulation
        simulation(args.config)
    else:execute(args.config)
