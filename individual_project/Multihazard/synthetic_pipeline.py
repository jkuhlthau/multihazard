"""EXAMPLES ONLY: execute actual Agents 1-4, offline, across two fabricated AOIs."""
from pathlib import Path
import sys
ROOT=Path(__file__).resolve().parents[2]
sys.path.insert(0,str(ROOT));sys.path.insert(0,str(Path(__file__).parent/'vulnerability'));sys.path.insert(0,str(Path(__file__).parent/'risk'))
import importlib
import csv
import hashlib
import io
import json
import sqlite3
from datetime import datetime,timezone
from uuid import uuid4
from urllib.parse import urlparse,parse_qs
from unittest.mock import patch
import geopandas as gpd
import numpy as np
import pandas as pd
import rasterio
from rasterio.transform import from_origin
import xarray as xr
from shapely.geometry import box

prep=importlib.import_module('individual_project.Multihazard.data_prep.prepare')
exposure=importlib.import_module('individual_project.Multihazard.exposure.run')
from flood_indicator import execute as flood
from flood_strata import build_flood_strata
from library import load_curves
from drought_indicator import execute as drought
from heat_indicator import execute as heat
from hail_indicator import execute as hail
from exposed_value import execute as risk,QuickStats,ACRE


def save(path,value):
    path.write_text(json.dumps(value,indent=2)+'\n');return path


def raster(path,values,transform,tags=None):
    values=np.asarray(values)
    with rasterio.open(path,'w',driver='GTiff',width=values.shape[1],height=values.shape[0],count=1,dtype=values.dtype,crs=5070,transform=transform) as ds:
        ds.write(values,1)
        if tags:ds.update_tags(1,**tags)


def fixture(folder):
    folder.mkdir()
    center=gpd.GeoSeries.from_xy([-100],[39],crs=4326).to_crs(5070).iloc[0]
    x,y=center.x,center.y
    full=box(x,y,x+600,y+400);left=box(x,y,x+300,y+400);right=box(x+300,y,x+600,y+400)
    for name,geom in [('wide',full),('small',left)]:
        gpd.GeoDataFrame(geometry=[geom],crs=5070).to_file(folder/(name+'.gpkg'),driver='GPKG')
    transform=from_origin(x,y+400,100,100)
    raster(folder/'crops.tif',np.tile(np.array([5,5,5,24,24,24],dtype='uint8'),(4,1)),transform)
    (folder/'metadata.xml').write_text('<root>2025 Entity and Attribute Detail Citation: "5" Soybeans &gt; "24" Winter Wheat &gt;</root>')
    raster(folder/'depth.tif',np.tile(np.array([.5,1.5,2.5,4,7,0],dtype='float32'),(4,1)),transform)
    raster(folder/'soil.tif',np.tile(np.array([1,1,1,2,2,2],dtype='int32'),(4,1)),transform)
    gpd.GeoDataFrame({'Value':[1,2],'MUKEY':['1','2']},geometry=[None,None],crs=5070).to_file(folder/'soil.tif.vat.dbf',driver='ESRI Shapefile')
    (folder/'_ReadMe.txt').write_text('SYNTHETIC soil fixture, 2025; not gNATSGO observations.\n')
    database=folder/'soil.sqlite'
    fields=['muname','drclassdcd','drclasswettest','hydgrpdcd','aws025wta','aws050wta','aws0100wta','aws0150wta','wtdepannmin']
    connection=sqlite3.connect(database)
    pd.DataFrame([['1','Synthetic poor','Poorly drained','Poorly drained','C',2,4,8,12,50],
                  ['2','Synthetic very poor','Very poorly drained','Very poorly drained','D',4,9,18,27,20]],columns=['mukey',*fields]).to_sql('muaggatt',connection,index=False)
    pd.DataFrame([{'tabphyname':'muaggatt','colphyname':f,'collabel':'Available Water Storage 0-100 cm - Weighted Average' if f=='aws0100wta' else f,
        'coldesc':'SYNTHETIC schema fixture','uom':'centimeters' if f.startswith('aws') else None,'logicaldatatype':'Float','domainname':None} for f in fields]).to_sql('mdstattabcols',connection,index=False)
    pd.DataFrame({'mukey':['1','2'],'lkey':['1','1']}).to_sql('mapunit',connection,index=False)
    pd.DataFrame({'lkey':['1'],'areasymbol':['EXAMPLE']}).to_sql('legend',connection,index=False)
    pd.DataFrame({'areasymbol':['EXAMPLE'],'areaname':['SYNTHETIC'],'saverest':['2025-01-01'],'saversion':[1]}).to_sql('sacatalog',connection,index=False)
    pd.DataFrame({'mukey':['1','2'],'cokey':['1','2'],'compname':['EXAMPLE','EXAMPLE'],'comppct_r':[100,100],'majcompflag':['Yes','Yes'],'drainagecl':['Poorly drained','Very poorly drained'],'hydgrp':['C','D']}).to_sql('component',connection,index=False)
    connection.close()
    gpd.GeoDataFrame({'SFHA_TF':['T']},geometry=[full],crs=5070).to_file(folder/'fema.gpkg',driver='GPKG')
    gpd.GeoDataFrame({'STATEFP':['19','20'],'COUNTYFP':['001','003']},geometry=[left,right],crs=5070).to_file(folder/'counties.gpkg',driver='GPKG')
    weekly=folder/'USDM_20250701';weekly.mkdir()
    for level in range(5):
        gpd.GeoDataFrame({'DM':[level] if level==1 else pd.Series(dtype='int64')},geometry=[full] if level==1 else [],crs=5070).to_file(weekly/f'Drought_Areas_US_D{level}.shp',driver='ESRI Shapefile')
    center_geo=gpd.GeoSeries([full.centroid],crs=5070).to_crs(4326).iloc[0]
    lon=center_geo.x+np.arange(-3,4)*.005;lat=center_geo.y+np.arange(-3,4)*.005
    data=np.stack([np.full((7,7),36.),np.full((7,7),34.)])
    ds=xr.Dataset({name:(('time','lat','lon'),value) for name,value in [('tmax',data),('tmin',data-10),('tavg',data-5),('prcp',data*0)]},
        coords={'time':pd.date_range('2025-07-01',periods=2),'lat':lat,'lon':lon})
    ds.lat.attrs['units']='degrees_north';ds.lon.attrs['units']='degrees_east'
    for name in ds.data_vars:ds[name].attrs['units']='millimeter' if name=='prcp' else 'degree_Celsius'
    ds.attrs['title']='SYNTHETIC EXAMPLE ONLY';ds.to_netcdf(folder/'heat.nc')
    reports=[]
    for day,geom in [('2025-07-01',left),('2025-07-03',right)]:
        point=gpd.GeoSeries([geom.centroid],crs=5070).to_crs(4326).iloc[0]
        reports.append({'EVENT_ID':len(reports)+1,'BEGIN_LAT':point.y,'BEGIN_LON':point.x,
            'BEGIN_DATE_TIME':pd.Timestamp(day).strftime('%m/%d/%Y')+' 12:00',
            'END_DATE_TIME':pd.Timestamp(day).strftime('%m/%d/%Y')+' 12:05','CZ_TIMEZONE':'UTC+0','EVENT_TYPE':'Hail'})
        end=pd.Timestamp(day,tz='UTC')+pd.Timedelta(days=1)
        name=f'MRMS_MESH_Max_1440min_00.50_{end.strftime("%Y%m%d")}-000000.grib2'
        raster(folder/name,np.tile(np.array([12.7,25.4,50.8,12.7,25.4,50.8],dtype='float32'),(4,1)),transform,
            {'GRIB_UNIT':'[mm]','GRIB_ELEMENT':'MESHMax1440min','GRIB_VALID_TIME':str(int(end.timestamp()))})
    pd.DataFrame(reports).to_csv(folder/'StormEvents_details_example.csv',index=False)
    return full,left


def run():
    live_root=ROOT/'individual_project/outputs/multihazard'
    pilot_pointers={p:p.read_bytes() for p in live_root.glob('latest_*.json')}
    root=ROOT/'individual_project/outputs/multihazard/synthetic_pipeline'/(
        datetime.now(timezone.utc).strftime('%Y%m%dT%H%M%SZ')+'_'+uuid4().hex[:6]);root.mkdir(parents=True)
    (root/'EXAMPLE_ONLY.txt').write_text('ALL INPUTS FABRICATED. No NOAA or USDA observations. Hail fixtures are TIFF-encoded rasters with emulated GRIB metadata, not a test of real GRIB decoding. No network requests allowed.\n')
    inputs=root/'inputs';fixture(inputs)
    original_retrieve=prep.retrieve
    def blocked_network(*args,**kwargs):raise AssertionError('Network access prohibited in synthetic pipeline')
    def local_retrieve(event,folder,local_files):return original_retrieve(event,folder,local_files,opener=blocked_network)
    results={};records=[]
    for aoi_name in ['wide','small']:
        print('RUNNING SYNTHETIC AOI:',aoi_name,flush=True)
        case=root/aoi_name;case.mkdir();outputs=case/'outputs'
        datasets=[{'id':'crops','kind':'raster','pattern':'crops.tif','metadata':'metadata.xml'},
            {'id':'flood_depth','kind':'raster','pattern':'depth.tif','depth_unit_metadata':{'units':'ft','basis':'SYNTHETIC fixture depths in feet; known identity encoding','encoding_status':'SYNTHETIC identity scale verified','source_url':'SYNTHETIC EXAMPLE ONLY'}},
            {'id':'fema','kind':'vector','pattern':'fema.gpkg'}, {'id':'counties','kind':'vector','pattern':'counties.gpkg'},
            {'id':'heat','kind':'netcdf','pattern':'heat.nc'}, {'id':'drought','kind':'vector','pattern':'USDM_*/*.shp'},
            {'id':'hail','kind':'raster','pattern':'*.grib2'},
            {'id':'gnatsgo','kind':'soil_mapunits','pattern':'soil.tif','attribute_database':str(inputs/'soil.sqlite')}]
        config={'crop_year':2025,'input_root':str(inputs),'aoi':aoi_name+'.gpkg','analysis_crs':'EPSG:5070',
            'hail_reports':{'patterns':['StormEvents_details_example.csv'],'timezone':'from_CZ_TIMEZONE'},'output_root':str(outputs),'datasets':datasets}
        datasets[1]['depth_encoding']={'reviewed':True,'source_sha256':hashlib.sha256((inputs/'depth.tif').read_bytes()).hexdigest(),
            'raw_scale':1,'raw_offset':0,'physical_units':'ft','evidence':'SYNTHETIC fixture creation: explicitly written physical feet',
            'background_definition':'Zero means zero modeled depth; source mask means unknown','scenario':'SYNTHETIC 1pct flood scenario',
            'zero_is_valid':True,'missing_raw_values':[]}
        datasets[-1]['crop_handoff']=str(case/'old_run_that_does_not_exist/handoff.json')
        path=save(case/'prep.json',config)
        with patch.object(prep,'retrieve',local_retrieve):
            assert prep.run(path,only=','.join(d['id'] for d in datasets))==0
        first=Path(json.loads((outputs/'latest_data_prep.json').read_text())['handoff'])
        soil=first
        prepared=json.loads(first.read_text())
        soil_record=next(r for r in prepared['records'] if r['dataset']=='gnatsgo')
        crop_layer=Path(soil_record['soil_readiness']['crop_reference']['crop_layer'])
        assert crop_layer.is_relative_to(first.parent) and crop_layer.is_file()
        assert 'crop_handoff' not in prepared['config']['datasets'][-1]
        ex_config=save(case/'exposure.json',{'measurement_crs':'EPSG:5070','heat_definition':{'tmax_threshold_f':95,'comparison':'>','duration':'individual days'},'limitations':['SYNTHETIC EXAMPLE ONLY']})
        exposure.execute(first,ex_config,output_root=outputs)
        ex_path=Path(json.loads((outputs/'latest_exposure.json').read_text())['handoff'])
        exp=json.loads(ex_path.read_text())
        _, curves=load_curves({'vulnerability_mode':'synthetic','curve_library_file':'curve_library_feet.json'},Path(__file__).parent/'vulnerability')
        depths=build_flood_strata(exp,ex_path,curves['synthetic-flood-square-v2'])
        assert all(s['units']=='ft' and s['threshold']=='Depth >0 ft' for s in depths)
        assert {s['intensity'] for s in depths}==({.5,1.5,2.5,4,7} if aoi_name=='wide' else {.5,1.5,2.5})
        vcfg={'exposure_handoff':str(ex_path),'flood_indicator_depth_cutoffs_ft':[0,1,2,3,6],
            'drought_storage_field':'aws0100wta','heat_storage_field':'aws0100wta','heat_tmax_threshold_f':95,
            'hail_band_cutoffs_inches':[0,1,2]}
        vpath=save(case/'vulnerability.json',vcfg);hands={}
        for hazard,runner in [('flood',flood),('drought',drought),('heat',heat),('hail',hail)]:
            report=runner(vpath,output_root=outputs)
            pointer='latest_'+hazard+'_vulnerability.json' if hazard!='flood' else 'latest_vulnerability.json'
            hands[hazard]=json.loads((outputs/pointer).read_text())['handoff']
            assert not report['status'].startswith('not_applicable'),hazard
        risk_cfg=json.loads((Path(__file__).parent/'risk/config.json').read_text())
        risk_cfg.update(valuation_basis="vulnerability",yield_geography_policy="state_for_multicounty",price_geography_policy="county_preferred",valuation_year=2025,exposure_handoff=str(ex_path),vulnerability_handoffs=hands)
        calls=[]
        def mock_api(url,timeout):
            query={k:v[0] for k,v in parse_qs(urlparse(url).query).items() if k not in ['key','format']};calls.append(query)
            return io.BytesIO(json.dumps({'data':[{**query,'short_desc':'SYNTHETIC EXAMPLE ONLY','Value':'50' if query['statisticcat_desc']=='YIELD' else '10'}]}).encode())
        client=QuickStats(case/'mock_cache',key='SYNTHETIC_NOT_A_REAL_KEY',opener=mock_api)
        risk_output=risk(save(case/'risk.json',risk_cfg),output_root=outputs,client=client,example=True)
        table=pd.read_csv(risk_output/'exposed_crop_value.csv')
        assert set(table.hazard)=={'flood','drought','heat','hail'}
        assert not table.exposed_acres.eq(0).any()
        assert pd.read_csv(risk_output/'exposed_crop_value_audit.csv').exposed_acres.eq(0).any()
        positive=table.vulnerable_acres>0
        assert positive.any() and table.loc[positive,'exposed_crop_value_usd'].notna().all()
        np.testing.assert_allclose(table.loc[positive,'exposed_crop_value_usd'],table.loc[positive,'vulnerable_acres']*500,atol=.0001)
        assert table.loc[positive,'benchmark_crop_value_per_acre'].eq(500).all()
        # Independent, analytic ground truth from fixture dimensions, not outputs.
        flood_rows=table.loc[table.hazard.eq('flood')]
        per_band=flood_rows.groupby('intensity_band_or_threshold').vulnerable_acres.sum()*ACRE
        expected_flood={'(0, 1] ft':40000,'(1, 2] ft':40000,'(2, 3] ft':40000,'(3, 6] ft':40000 if aoi_name=='wide' else 0,'>6 ft':40000 if aoi_name=='wide' else 0}
        for band,expected in expected_flood.items():assert abs(per_band.get(band,0)-expected)<.1
        drought_rows=table.loc[table.hazard.eq('drought')]
        for threshold,group in drought_rows.groupby('intensity_band_or_threshold'):
            assert abs(group.vulnerable_acres.sum()*ACRE-(120000 if threshold in ['D0+','D1+'] else 0))<.1
        for day,group in table.loc[table.hazard.eq('heat')].groupby('event_or_scenario'):
            assert abs(group.vulnerable_acres.sum()*ACRE-(120000 if day=='2025-07-01' else 0))<.1
        for _,group in table.loc[table.hazard.eq('hail')].groupby(['event_or_scenario','intensity_band_or_threshold']):
            assert abs(group.vulnerable_acres.sum()*ACRE-(80000 if aoi_name=='wide' else 40000))<.1
        assert all('key' not in q for q in calls)
        exp=json.loads(ex_path.read_text())
        assert exp['stages']['heat']['status']=='computed_with_limitations'
        assert exp['stages']['drought']['status']=='computed_with_limitations'
        assert exp['stages']['flood_depth']['status']=='computed_with_limitations'
        assert exp['stages']['hail']['status']=='computed_with_limitations'
        inventory=json.loads(first.read_text())['crop_inventory']
        results[aoi_name]={'prep':str(first),'soil':str(soil),'exposure':str(ex_path),'vulnerability':hands,'risk':str(risk_output),
            'crop_area_m2':float(gpd.read_file(ex_path.parent/'crop_areas.gpkg').area.sum()),
            'hail_event_count':len(json.loads(first.read_text())['hail_discovery']['events']),
            'positive_rows_per_hazard':table.loc[positive].groupby('hazard').size().to_dict(),
            'state_policy':json.loads((risk_output/'handoff.json').read_text())['multi_county_state_policy_applied'],
            'mock_api_requests':len(calls)}
        records.append({'aoi':aoi_name,'status':'passed','crop_acres':results[aoi_name]['crop_area_m2']/ACRE,
            'hail_events':results[aoi_name]['hail_event_count'],'risk_report':str(risk_output/'exposed_crop_value.csv')})
    assert abs(results['wide']['crop_area_m2']-240000)<.1
    assert abs(results['small']['crop_area_m2']-120000)<.1
    assert results['wide']['hail_event_count']==2 and results['small']['hail_event_count']==1
    assert results['wide']['state_policy'] and not results['small']['state_policy']
    assert all(p.read_bytes()==contents for p,contents in pilot_pointers.items()),'Pilot pointer was modified'
    # Wrong-AOI handoffs must be rejected, not silently re-used.
    bad=json.loads((root/'small/vulnerability.json').read_text())
    bad['heat_exposure_handoff']=bad.pop('exposure_handoff')
    bad['heat_soil_handoff']=results['wide']['soil']
    badpath=save(root/'bad_aoi.json',bad)
    try:heat(badpath,output_root=root/'rejected')
    except ValueError as exc:assert 'AOI' in str(exc)
    else:raise AssertionError('Mixed AOIs were accepted')
    badrisk=json.loads((root/'small/risk.json').read_text());badrisk['vulnerability_handoffs']['flood']=results['wide']['vulnerability']['flood']
    try:risk(save(root/'bad_risk_aoi.json',badrisk),output_root=root/'rejected_risk',client=client,example=True)
    except ValueError as exc:assert 'AOI' in str(exc)
    else:raise AssertionError('Agent 4 accepted mixed-AOI vulnerability')
    save(root/'verification.json',{'example_only':True,'status':'passed','runs':results,'aoi_mismatch_rejected':True,
        'pilot_latest_pointers_unchanged':True,
        'analytic_acreage_checks':'Passed for every flood band, drought threshold, heat date, hail event/size band; known fixture dimensions used as independent ground truth.',
        'risk_aoi_mismatch_rejected':True,
        'notes':['Actual Agent 1 preparation, Agent 2 exposure, all Agent 3 hazard indicators, and Agent 4 valuation executed sequentially.',
            'Agent 1 approved depth conversion and exact local-report MESH matches; Agent 2 computed exposure for all hazards from those canonical rasters.',
            'Expected benchmark = 50 BU/acre x $10/BU = $500/acre; all positive hazard valuation rows reconciled.',
            'MESH source fixtures emulate GRIB metadata on TIFF rasters; live GRIB codec and live API not validated by this synthetic run.']})
    pd.DataFrame(records).to_csv(root/'summary.csv',index=False)
    (root/'README.txt').write_text('SYNTHETIC EXAMPLE ONLY - NO LIVE NOAA/USDA DATA\n\n'
        'Actual Agents 1-4 ran sequentially for two AOIs with positive flood, drought, heat and hail cases.\n'
        'Wide AOI: 240,000 square meters, two crops, two states and two local hail-report dates.\n'
        'Small AOI: 120,000 square meters, one crop, one county and one local hail-report date.\n'
        'Each hazard acreage was checked against independent fixture dimensions; positive row values equal acres times $500/acre (50 BU/acre times $10/BU).\n'
        'Mixed AOIs are rejected by Agents 3 and 4. Pilot latest pointers are unchanged.\n'
        'Fixed a real single-row temperature subset bug by preserving the native cell transform and decoding NetCDF grid metadata.\n\n'
        'Agent 1 owns encoding/event readiness. Agent 2 computes all four hazard exposures; Agent 3 computes the vulnerability indicators.\n'
        'Hail fixtures emulate GRIB metadata on TIFF data: real GRIB codec and live NASS series availability remain untested here.\n'
        'This is a two-day, one-week sample, not a full-season scientific validation.\n\n'
        'See summary.csv for output paths and verification.json for all checks.\n')
    print('ALL AGENTS / BOTH AOIs PASSED:',root/'verification.json',flush=True)
    return root


if __name__=='__main__':run()
