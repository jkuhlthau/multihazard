"""Run the REAL Agent 4 with fabricated Agent 3 handoffs and mocked API I/O."""
import csv
from datetime import datetime,timezone
import io
import json
from pathlib import Path
from urllib.parse import urlparse,parse_qs
from uuid import uuid4
import geopandas as gpd
from shapely.geometry import box
from exposed_value import execute,QuickStats,ACRE,write
from vulnerability_inputs import SPECS


def run(offline=False):
    root=Path(__file__).resolve().parents[2]/'outputs/multihazard/synthetic_examples'/(
        datetime.now(timezone.utc).strftime('%Y%m%dT%H%M%SZ')+'_'+uuid4().hex[:6])
    root.mkdir(parents=True)
    (root/'EXAMPLE_ONLY.txt').write_text('ALL DATA IN THIS FOLDER ARE FABRICATED TEST FIXTURES. No live NASS requests. Pilot outputs and pointers are untouched.\n')
    width=ACRE
    aoi=gpd.GeoDataFrame(geometry=[box(0,0,3*width,10)],crs=5070)
    aoi.to_file(root/'aoi.gpkg',driver='GPKG')
    left=box(0,0,width,10);right=box(width,0,3*width,10)
    states=gpd.GeoDataFrame({'STATEFP':['19','20'],'COUNTYFP':['001','003']},geometry=[left,right],crs=5070)
    states.to_file(root/'counties.gpkg',driver='GPKG')
    exposure_path=root/'exposure.json'
    exposure_path.write_text(json.dumps({'agent':'exposure','aoi':{'output':str(root/'aoi.gpkg')},
        'exposure_rows':[{'crop_code':5,'crop_name':'Soybeans','crop_year':2025}], 'stages':{}}))
    cfg={'valuation_year':2025,'crop_year':2025,'valuation_basis':'vulnerability','exposure_handoff':str(exposure_path),
        'county_boundaries':str(root/'counties.gpkg'),'vulnerability_handoffs':{},'crop_products':{
            '5':{'crop_label':'Soybeans','commodity_desc':'SOYBEANS','class_desc':'ALL CLASSES',
                'util_practice_desc':'ALL UTILIZATION PRACTICES',
                'production_unit':'BU','match_evidence':'SYNTHETIC EXAMPLE mapping'}}}
    for hazard,(assessment,filename,field,kind) in SPECS.items():
        folder=root/hazard;folder.mkdir()
        h={'agent':'vulnerability','assessment':assessment,'status':'not_applicable_synthetic_fixture' if hazard in ['flood','drought'] else 'computed_with_limitations',
            'aoi':{'output':str(root/'aoi.gpkg')},'citations':{'exposure_handoff':str(exposure_path)}}
        (folder/'handoff.json').write_text(json.dumps(h));cfg['vulnerability_handoffs'][hazard]=str(folder/'handoff.json')
        common={'crop_code':5,'crop_name':'Soybeans','crop_year':2025,'status':'SYNTHETIC EXAMPLE ONLY'}
        if hazard=='heat':
            write(folder/filename,[{**common,'date':'2025-07-01',field:30,'heat_exposed_acres':30},
                {**common,'date':'2025-07-02',field:30,'heat_exposed_acres':30}])
            gpd.GeoDataFrame({'crop_code':[5,5],'date':['2025-07-01','2025-07-02'],'storage_class':['low','low']},
                geometry=[aoi.geometry.iloc[0]]*2,crs=5070).to_file(folder/'heat_crop_soils.gpkg',layer='heat_crop_soil_overlap',driver='GPKG')
        if hazard=='hail':
            write(folder/filename,[{**common,'event_utc_date':'2025-07-03','hail_size_band':label,field:acres} for label,acres in [('>0 to <1 in',10),('1 to <2 in',0),('>=2 in',20)]])
            gpd.GeoDataFrame({'crop_code':[5,5],'event_utc_date':['2025-07-03']*2,'hail_size_band':['>0 to <1 in','>=2 in']},
                geometry=[left,right],crs=5070).to_file(folder/'hail_crop_bands.gpkg',layer='crop_hail_size_bands',driver='GPKG')
    config_path=root/'config.json';config_path.write_text(json.dumps(cfg,indent=2))
    checks=[];outputs={}
    for mode in ['multi_state','partial_price','single_county_fallback','missing_all_prices']:
        if mode.startswith('single') or mode=='missing_all_prices':
            gpd.GeoDataFrame({'STATEFP':['19'],'COUNTYFP':['001']},geometry=[aoi.geometry.iloc[0]],crs=5070).to_file(root/'single.gpkg',driver='GPKG')
            cfg['county_boundaries']=str(root/'single.gpkg')
        config_path.write_text(json.dumps(cfg,indent=2))
        calls=[]
        def mock_api(url,timeout):
            p={k:v[0] for k,v in parse_qs(urlparse(url).query).items() if k not in ['key','format']}
            calls.append(p)
            yield_query=p['statisticcat_desc']=='YIELD'
            value=('50' if p['state_ansi']=='19' else '40') if yield_query else ('10' if p['state_ansi']=='19' else '8')
            if not yield_query and (mode=='missing_all_prices' or (mode=='partial_price' and p['state_ansi']=='20') or (mode=='single_county_fallback' and p['agg_level_desc']=='COUNTY')):value='(D)'
            return io.BytesIO(json.dumps({'data':[{**p,'short_desc':'SYNTHETIC EXAMPLE ONLY: '+p['statisticcat_desc'],'Value':value}]}).encode())
        if offline:
            from local_quickstats import LocalQuickStats,expected_series
            exports=root/mode/'csv_exports';exports.mkdir(parents=True)
            synthetic=[]
            for state,county in [('19',None),('20',None),('19','001')]:
                for stat in ['YIELD','PRICE RECEIVED']:
                    params={'year':'2025','source_desc':'SURVEY','sector_desc':'CROPS','commodity_desc':'SOYBEANS',
                        'class_desc':'ALL CLASSES','util_practice_desc':'ALL UTILIZATION PRACTICES',
                        'prodn_practice_desc':'ALL PRODUCTION PRACTICES',
                        'domain_desc':'TOTAL','domaincat_desc':'NOT SPECIFIED','freq_desc':'ANNUAL','state_ansi':state,
                        'agg_level_desc':'COUNTY' if county else 'STATE','statisticcat_desc':stat,
                        'unit_desc':'BU / ACRE' if stat=='YIELD' else '$ / BU','reference_period_desc':'YEAR' if stat=='YIELD' else 'MARKETING YEAR'}
                    if county:params['county_ansi']=county
                    value=('50' if state=='19' else '40') if stat=='YIELD' else ('10' if state=='19' else '8')
                    if stat=='PRICE RECEIVED' and (mode=='missing_all_prices' or (mode=='partial_price' and state=='20') or (mode=='single_county_fallback' and county)):value='(D)'
                    synthetic.append({**params,'county_ansi':county or '','short_desc':expected_series(params),'Value':value})
            write(exports/'SYNTHETIC_EXAMPLE_ONLY.csv',synthetic)
            client=LocalQuickStats(exports)
        else:client=QuickStats(root/mode/'cache',opener=mock_api,key='SYNTHETIC_NOT_A_REAL_KEY')
        output=execute(config_path,output_root=root/mode,client=client,example=True)
        if offline:calls=[value['query'] for value in client.audit.values()]
        with (output/'exposed_crop_value.csv').open() as stream:rows=list(csv.DictReader(stream))
        heat=[r for r in rows if r['hazard']=='heat'];hail=[r for r in rows if r['hazard']=='hail']
        assert len(heat)==2 and len(hail)==3
        for r in heat:
            assert float(r['vulnerable_acres'])==30
            if mode=='missing_all_prices':
                assert r['exposed_crop_value_usd']=='' and float(r['yield_value'])==50 and r['price_value']==''
            else:
                expected=11400 if mode=='multi_state' else 5000 if mode=='partial_price' else 15000
                assert abs(float(r['exposed_crop_value_usd'])-expected)<1e-6
                assert abs(float(r['benchmark_crop_value_per_acre'])-(500 if mode!='multi_state' else 380))<1e-6
                if mode=='partial_price':assert float(r['valued_acres'])==10 and float(r['unvalued_acres'])==20 and r['valuation_status']=='partial_total'
        if mode=='multi_state':
            assert abs(sum(float(r['exposed_crop_value_usd'] or 0) for r in hail)-11400)<1e-6
            assert len(calls)==4  # 2 states x yield and price, reused across days/hazards.
        if mode=='single_county_fallback':
            assert 'STATE PRICE FALLBACK' in heat[0]['explanation']
            assert len(calls)==3
        assert all('key' not in p for p in calls)
        assert 'SYNTHETIC_NOT_A_REAL_KEY' not in (output/'nass_audit.json').read_text()
        checks.append({'scenario':mode,'status':'passed','mock_api_requests':len(calls),'report':str(output/'exposed_crop_value.csv')})
        outputs[mode]=str(output)
    (root/'verification.json').write_text(json.dumps({'example_only':True,'offline_local_csv':offline,'status':'passed','checks':checks},indent=2)+'\n')
    (root/'README.txt').write_text('SYNTHETIC EXAMPLES ONLY - NOT USDA DATA\n\nTwo states: heat 30 acres = 10 acres x $500/acre + 20 acres x $320/acre = $11,400 per date; weighted benchmark $380/acre.\nHail: 10 acres in first band = $5,000; 20 acres in >=2-inch band = $6,400.\nPartial price: only 10 of 30 heat acres valued, $5,000 partial total, $500 per valued acre.\nSingle county: withheld county price falls back to state price, heat value $15,000.\nAll prices missing: yield retained, acreage retained, dollars blank.\nRepeated heat dates are separate events; never add them as unique land area.\n\n'+json.dumps(outputs,indent=2))
    print('Synthetic verification PASSED:',root/'verification.json')
    return root


if __name__=='__main__':
    import argparse
    parser=argparse.ArgumentParser(description=__doc__);parser.add_argument('--local-csv',action='store_true')
    run(offline=parser.parse_args().local_csv)
