"""Exposed crop value, not economic loss. Official NASS benchmarks only."""
import csv
from datetime import datetime, timezone
from decimal import Decimal, InvalidOperation
import hashlib
import json
import math
import os
from pathlib import Path
from urllib.error import HTTPError
from urllib.parse import urlencode
from urllib.request import urlopen
from uuid import uuid4
import pyproj
os.environ['PROJ_DATA']=pyproj.datadir.get_data_dir()
os.environ['PROJ_LIB']=pyproj.datadir.get_data_dir()
import geopandas as gpd

ACRE=4046.8564224
API='https://quickstats.nass.usda.gov/api/api_GET/'
KEY_FILE=Path(__file__).with_name('.nass_api_key')
APPROVED_PRODUCTS=Path(__file__).with_name('approved_crop_products.json')


def quickstats_key():
    key = os.environ.get('NASS_API_KEY', '').strip()
    if key:
        return key
    try:
        return KEY_FILE.read_text(encoding='utf-8-sig').strip() or None
    except FileNotFoundError:
        return None


class QuickStats:
    def __init__(self,cache,opener=urlopen,key=None,public_fallback=None):
        self.cache=Path(cache);self.cache.mkdir(parents=True,exist_ok=True)
        self.key=key if key is not None else quickstats_key()
        self.public_fallback=public_fallback
        self.opener=opener;self.memory={};self.audit={}

    def get(self,params):
        if 'key' in params:raise ValueError('Credentials cannot be query metadata')
        digest=hashlib.sha256(json.dumps(params,sort_keys=True).encode()).hexdigest()
        if digest in self.memory:return self.memory[digest]
        path=self.cache/(digest+'.json')
        if path.exists():result=json.loads(path.read_text())
        elif not self.key:result={'data':[],'error':'NASS_API_KEY unavailable','retrieved_at_utc':None}
        else:
            try:
                with self.opener(API+'?'+urlencode({**params,'key':self.key,'format':'JSON'}),timeout=30) as response:
                    payload=json.loads(response.read())
                result={'data':payload.get('data',[]),'error':'API response error' if 'error' in payload else None,
                    'retrieved_at_utc':datetime.now(timezone.utc).isoformat()}
                if not result['error']:path.write_text(json.dumps(result,indent=2)+'\n')
            except HTTPError as exc:
                status = exc.code
                exc.close()
                result={'data':[],'error':f'Quick Stats HTTP {status}','retrieved_at_utc':datetime.now(timezone.utc).isoformat()}
            except Exception as exc:
                # Never serialize exception text: HTTP exceptions can contain the secret URL.
                result={'data':[],'error':'API error: '+type(exc).__name__,'retrieved_at_utc':datetime.now(timezone.utc).isoformat()}
        self.memory[digest]=result;self.audit[digest]={'endpoint':API,'query':params,**result}
        return result


def select(client,params):
    result = select_exact(client,params)
    fallback = getattr(client,'public_fallback',None)
    if result['value'] is None and fallback is not None:
        saved = select_exact(fallback,params)
        if saved['value'] is not None:
            return {**saved,'lookup_backend':'saved_public_usda_record','api_status':result['status']}
    return result


def numeric_benchmark(raw):
    try:
        value = Decimal(raw.replace(',', ''))
        return value if value.is_finite() and value >= 0 and math.isfinite(float(value)) else None
    except InvalidOperation:
        return None


def select_exact(client,params):
    result=client.get(params);base={'value':None,'unit':params['unit_desc'],'series':None,
        'geography':{k:params[k] for k in ['agg_level_desc','state_ansi','county_ansi'] if k in params},
        'retrieved_at_utc':result['retrieved_at_utc'],'loaded_at_utc':result.get('loaded_at_utc'),'query':params}
    if result.get('error'):return {**base,'status':result['error']}
    data=result['data']
    if not data:return {**base,'status':'unpublished_or_no_matching_series'}
    matching=[r for r in data if all(str(r.get(k,'')).strip()==str(v) for k,v in params.items())]
    if not matching:return {**base,'status':'returned_series_product_practice_unit_or_geography_mismatch'}
    raw_values=[str(row.get('Value','')).strip() for row in matching]
    values=[numeric_benchmark(raw) for raw in raw_values]
    if len(matching)>1 and (params.get('statisticcat_desc')!='PRICE RECEIVED' or None in values or len(set(values))!=1):
        return {**base,'status':'ambiguous_series'}
    record=matching[0];base.update(series=record.get('short_desc'),source_record=record,
        source_url=record.get('source_url'),estimate_status=record.get('source_estimate_status'),
        source_csv_files=record.get('_source_csv_files',[]),source_csv_rows=record.get('_source_csv_rows',[]))
    if len(matching)>1:
        metadata_fields={field for row in matching for field in row if field!='Value' and not field.startswith('_')}
        differences=sorted(field for field in metadata_fields
                           if any(row.get(field)!=record.get(field) for row in matching[1:]))
        note=f'{len(matching)} matching USDA price records agree numerically.'
        if differences:
            note+=' Metadata differs between records.'
        base.update(benchmark_note=note, differing_metadata_fields=differences, matching_source_records=matching,
                    source_csv_files=[path for row in matching for path in row.get('_source_csv_files',[])],
                    source_csv_rows=[line for row in matching for line in row.get('_source_csv_rows',[])])
    if values[0] is None:
        return {**base,'status':'withheld_suppressed_or_nonnumeric: '+raw_values[0]}
    return {**base,'value':float(values[0]),'status':'verified'}


def benchmarks(client,product,state,county,year,price_policy='county_preferred',allow_national=False):
    base={'year':str(year),'source_desc':'SURVEY','sector_desc':'CROPS','commodity_desc':product['commodity_desc'],
        'class_desc':product['class_desc'],'util_practice_desc':product['util_practice_desc'],
        # Quick Stats uses this fixed value for aggregate benchmarks.
        'prodn_practice_desc':'ALL PRODUCTION PRACTICES','domain_desc':'TOTAL','domaincat_desc':'NOT SPECIFIED',
        'freq_desc':'ANNUAL','state_ansi':str(state).zfill(2)}
    unit=product['production_unit']
    county_yield=select(client,{**base,'agg_level_desc':'COUNTY','county_ansi':str(county).zfill(3),
        'statisticcat_desc':'YIELD','unit_desc':unit+' / ACRE','reference_period_desc':'YEAR'}) if county is not None else {
        'value':None,'status':'not_requested_multi_county_aoi_state_policy'}
    used=county_yield;fallback=False
    if used['value'] is None:
        used=select(client,{**base,'agg_level_desc':'STATE','statisticcat_desc':'YIELD',
            'unit_desc':unit+' / ACRE','reference_period_desc':'YEAR'})
        fallback=county is not None and used['value'] is not None
    price_query={**base,'statisticcat_desc':'PRICE RECEIVED',
                 'unit_desc':'$ / CWT' if product.get('price_per_cwt') else '$ / '+unit,
                 'reference_period_desc':'MARKETING YEAR'}
    county_price=select(client,{**price_query,'agg_level_desc':'COUNTY','county_ansi':str(county).zfill(3)}) if county is not None and price_policy=='county_preferred' else {
        'value':None,'status':'not_requested_state_price_policy'}
    price=county_price
    if price['value'] is None:price=select(client,{**price_query,'agg_level_desc':'STATE'})
    price_fallback=price_policy=='county_preferred' and county is not None and county_price['value'] is None and price['value'] is not None
    national_yield_fallback=national_price_fallback=False
    if allow_national:
        national={key:value for key,value in base.items() if key!='state_ansi'}
        national['agg_level_desc']='NATIONAL'
        if used['value'] is None:
            candidate=select(client,{**national,'statisticcat_desc':'YIELD','unit_desc':unit+' / ACRE','reference_period_desc':'YEAR'})
            if candidate['value'] is not None:
                used=candidate
                national_yield_fallback=True
        if price['value'] is None:
            candidate=select(client,{**national,'statisticcat_desc':'PRICE RECEIVED',
                                     'unit_desc':price_query['unit_desc'],'reference_period_desc':'MARKETING YEAR'})
            if candidate['value'] is not None:
                price=candidate
                national_price_fallback=True
    price_basis=('NATIONAL FALLBACK' if national_price_fallback else 'COUNTY' if county_price['value'] is not None else 'STATE')+' MARKETING-YEAR AVERAGE BENCHMARK'
    yield_basis=('NATIONAL SAME-YEAR FALLBACK' if national_yield_fallback else
                 'STATE benchmark: AOI spans multiple counties' if county is None else
                 'COUNTY benchmark with same-year state fallback if unavailable')
    if product.get('price_per_cwt'):
        price=normalize_cwt_price(price,product)
        county_price=normalize_cwt_price(county_price,product)
    return {'county_yield':county_yield,'yield_used':used,'price':price,'state_yield_fallback':fallback,
        'county_price':county_price,'state_price_fallback':price_fallback,'price_basis':price_basis,
        'national_yield_fallback':national_yield_fallback,'national_price_fallback':national_price_fallback,
        'yield_selection_basis':yield_basis}


def normalize_cwt_price(price,product):
    if price['value'] is None:
        return price
    unit=product['production_unit']
    if unit=='LB':
        pounds=1
    elif (unit,product['commodity_desc'],product['util_practice_desc'])==('BU','SORGHUM','GRAIN'):
        pounds=56
    else:
        raise ValueError('No supported hundredweight price conversion for the configured crop product')
    return {**price,'published_value':price['value'],'published_unit':price['unit'],
            'value':price['value']*pounds/100,'unit':'$ / '+unit}


def benchmark_label(benchmark, state_fallback=False):
    if benchmark['value'] is None:
        return 'Unavailable'
    level = benchmark['geography']['agg_level_desc']
    if level == 'NATIONAL':
        return 'National fallback'
    if level == 'STATE' and state_fallback:
        return 'State fallback'
    return level.title()


def valuation_geographies(counties,aoi):
    counties=counties.loc[counties.geometry.intersection(aoi).area>0].copy()
    if len(counties)<=1:return counties,False
    states=counties[['STATEFP','geometry']].dissolve(by='STATEFP').reset_index()
    states['COUNTYFP']=''
    return states,True


def aggregate(parts,acres):
    valued=sum(p['acres'] for p in parts if p.get('value_per_acre') is not None)
    total=sum(p['acres']*p['value_per_acre'] for p in parts if p.get('value_per_acre') is not None)
    unvalued=max(0,acres-valued)
    return {'valued_acres':valued,'unvalued_acres':unvalued,
        'benchmark_crop_value_per_acre':total/valued if valued>0 else None,
        'exposed_crop_value_usd':total if valued>0 else None,
        'valuation_status':'partial_total' if valued>0 and unvalued>1e-7 else 'valued' if valued>0 else 'unavailable'}


def split_acres(row,counties,aoi,geometry):
    acres=row['exposed_acres']
    if acres is None:return [],'Upstream exposure unavailable'
    occupied=counties.geometry.intersection(aoi)
    if occupied.area.sum()-occupied.union_all().area>.1:return [],'Overlapping county boundaries; no allocation used'
    whole=[c for _,c in counties.iterrows() if aoi.difference(c.geometry).area<.1]
    if len(whole)==1:return [(whole[0],float(acres))],None
    if geometry is None:return [],'AOI spans geographies; no spatial exposure geometry to allocate this row'
    pieces=[(c,float(geometry.intersection(c.geometry).area)/ACRE) for _,c in counties.iterrows()]
    pieces=[(c,a) for c,a in pieces if a>0]
    if abs(sum(a for _,a in pieces)-acres)*ACRE>.1:return [],'County intersections do not reconcile to upstream exposure; no allocation used'
    if abs(sum(a for _,a in pieces)*ACRE-geometry.intersection(counties.geometry.union_all()).area)>.1:
        return [],'Overlapping county boundaries'
    return pieces,None


def write(path,rows,*,include_zero_exposure=True,fields=None):
    fields=fields or list(dict.fromkeys(k for r in rows for k in r))
    with path.open('w',newline='',encoding='utf-8') as stream:
        writer=csv.DictWriter(stream,fieldnames=fields);writer.writeheader()
        writer.writerows(r for r in rows if include_zero_exposure or r.get('exposed_acres')!=0)


CSV_SOURCE_COLUMNS = {
    'valuation_source', 'source_vulnerability_handoff', 'csv_exports_searched',
    *(f'{kind}_{field}' for kind in ('yield', 'price') for field in
      ('source_csv_files', 'source_url', 'retrieved_at_utc', 'csv_loaded_at_utc')),
}


def write_valuation_report(path, rows, *, include_zero_exposure=True):
    write(path, [{key: value for key, value in row.items() if key not in CSV_SOURCE_COLUMNS}
                for row in rows], include_zero_exposure=include_zero_exposure)


def compact_heat_report(rows,upstream):
    heat=[r for r in upstream if r['hazard']=='heat']
    # Only claim N/A when all supplied crop locations have valid temperature
    # coverage and none meet the heat threshold. Missing data is not a cool day.
    if not heat or any(r.get('exposed_m2')!=0 or r.get('mapped_coverage_m2') is None or
        abs(r['mapped_coverage_m2']-r['crop_area_m2'])>.1 for r in heat):return rows
    selected=[r for r in rows if r['hazard']=='heat']
    if not selected:return rows
    notice={k:None for k in selected[0]}
    for key in ['aoi','hazard','valuation_year','crop_year','valuation_source','csv_exports_searched','vulnerability_type','intensity_band_or_threshold']:
        notice[key]=selected[0].get(key)
    notice.update(row_type='status',crop='All crops',result='N/A',valuation_status='not_applicable',
        event_or_scenario=min(r['period'] for r in heat)+' to '+max(r['period'] for r in heat),
        explanation='No crop locations exceeded the heat threshold in the supplied period; heat crop valuation is N/A.',
        valued_acres=0,unvalued_acres=0)
    return [r for r in rows if r['hazard']!='heat']+[notice]


def execute(config_path,output_root=None,client=None,example=False):
    config_path=Path(config_path).resolve();cfg=json.loads(config_path.read_text())
    include_zero_exposure=cfg.get('include_zero_exposure') is True
    year=cfg['valuation_year']
    if not isinstance(year,int):raise ValueError('Explicit integer valuation_year required')
    if not cfg.get('exposure_handoff'):raise ValueError('Set exposure_handoff to Agent 2’s handoff for this run')
    hand_path=(config_path.parent/cfg['exposure_handoff']).resolve();hand=json.loads(hand_path.read_text())
    if hand.get('agent')!='exposure':raise ValueError('Agent 2 exposure handoff required')
    aoi=gpd.read_file(hand['aoi']['output']).to_crs(5070).geometry.union_all()
    if cfg.get('county_boundaries'):
        county_path=(config_path.parent/cfg['county_boundaries']).resolve()
    else:
        if not hand.get('input_handoff'):
            raise ValueError('Selected Agent 2 handoff does not identify its Agent 1 inputs')
        prep_bytes=Path(hand['input_handoff']).read_bytes()
        if hashlib.sha256(prep_bytes).hexdigest()!=hand.get('input_handoff_sha256'):
            raise ValueError('Agent 1 handoff changed since the selected Agent 2 run')
        prepared_counties=[r['output'] for r in json.loads(prep_bytes)['records'] if r['dataset']=='counties'
                           and r.get('output') and r.get('status')!='failed']
        if len(prepared_counties)!=1:
            raise ValueError('Expected one prepared county layer in the selected Agent 1 handoff')
        county_path=Path(prepared_counties[0]).resolve()
    counties=gpd.read_file(county_path).to_crs(5070)
    counties=counties.loc[counties.intersects(aoi)].copy()
    if not {'STATEFP','COUNTYFP'}.issubset(counties.columns):raise ValueError('County STATEFP/COUNTYFP required')
    if cfg.get('yield_geography_policy')=='county_portions':
        counties=counties.loc[counties.geometry.intersection(aoi).area>0].copy();state_policy=False
    else:counties,state_policy=valuation_geographies(counties,aoi)
    vulnerability_citations={}
    spatial_path=hand_path.parent/'exposure_areas.gpkg';spatial={}
    if cfg.get('valuation_basis')=='vulnerability':
        from vulnerability_inputs import load
        hand,spatial,vulnerability_citations=load(cfg,config_path.parent,hand,hand_path,need_geometry=len(counties)>1)
    elif spatial_path.exists():
        f=gpd.read_file(spatial_path,layer='exposure').to_crs(5070)
        for key,group in f.groupby(['crop_code','hazard','period','threshold']):spatial[(*key,'hazard_exposure')]=group.geometry.union_all()
    products={**json.loads(APPROVED_PRODUCTS.read_text(encoding='utf-8')),**cfg.get('crop_products',{})}
    confirmations={}
    root=Path(output_root) if output_root is not None else Path(__file__).resolve().parents[2]/'outputs/multihazard'
    out=root/'04_risk'/(datetime.now(timezone.utc).strftime('%Y%m%dT%H%M%SZ')+'_'+uuid4().hex[:6]);out.mkdir(parents=True)
    valuation_source=cfg.get('valuation_source','auto')
    auto=valuation_source=='auto'
    if valuation_source in ('auto', 'api'):
        key=quickstats_key() if client is None else client.key
        if valuation_source=='auto':
            valuation_source='api' if key else 'public_web'
    if client is None:
        if valuation_source in ('public_web','local_csv'):
            from local_quickstats import LocalQuickStats
            client=LocalQuickStats((config_path.parent/cfg['quickstats_csv_folder']).resolve(),
                                   require_public_source=valuation_source=='public_web')
        elif valuation_source=='api':
            if not key:
                raise ValueError('Quick Stats API mode requires NASS_API_KEY or the local Agent 4 credential file')
            fallback=None
            if auto and cfg.get('quickstats_csv_folder'):
                from local_quickstats import LocalQuickStats
                fallback=LocalQuickStats(config_path.parent/cfg['quickstats_csv_folder'], require_public_source=True)
            client=QuickStats(root/'nass_cache', key=key, public_fallback=fallback)
        else:raise ValueError('Unsupported valuation_source')
    rows=[];details=[];seen=set();geocache={}
    for index,r in enumerate(hand['exposure_rows']):
        key=(r['crop_code'],r['hazard'],r['period'],r['threshold'],r.get('vulnerability_type','hazard_exposure'))
        if key in seen:raise ValueError('Duplicate upstream detail key; totals cannot be treated as additional exposure')
        seen.add(key)
        base={'row_id':index,'row_type':'detail','aoi':hand['aoi']['output'],'hazard':r['hazard'],
            'event_or_scenario':r['period'],'intensity_band_or_threshold':r['threshold'],'crop_code':r['crop_code'],
            'crop':r['crop_name'],'crop_year':r['crop_year'],'valuation_year':year,'exposed_acres':r['exposed_acres'],
            'yield_benchmark_used':'Unavailable','price_benchmark_used':'Unavailable',
            'vulnerability_type':key[4],'vulnerable_acres':r['exposed_acres'] if cfg.get('valuation_basis')=='vulnerability' else None,
            'parent_hazard_exposed_acres':r.get('parent_hazard_exposed_acres'),
            'upstream_status':r.get('upstream_status',r.get('status')),'source_vulnerability_handoff':r.get('source_handoff')}
        for context_field in ('intensity_units', 'intensity_metric', 'intensity_value', 'crop_stage', 'duration_basis'):
            if context_field in r:
                base[context_field] = r[context_field]
        if hasattr(client,'inventory'):
            base['valuation_source']='PUBLIC USDA QUICK STATS' if valuation_source=='public_web' else 'OFFLINE QUICK STATS CSV'
            base['csv_exports_searched']=json.dumps([item['source_csv'] for item in client.inventory])
        if r['exposed_acres'] is None:
            rows.append({**base,'valuation_status':'not_applicable' if str(r.get('upstream_status')).startswith('not_applicable') else 'unavailable',
                'explanation':r.get('upstream_status'),'yield_status':'exposure unavailable','price_status':'exposure unavailable',
                'benchmark_crop_value_per_acre':None,'exposed_crop_value_usd':None,'valued_acres':0,'unvalued_acres':0})
            continue
        product=products.get(str(r['crop_code']))
        parts=[];notes=[]
        geometry=spatial.get(key)
        cachekey=(geometry.wkb if geometry is not None else None,r['exposed_acres'])
        if cachekey not in geocache:geocache[cachekey]=split_acres(r,counties,aoi,geometry)
        portions,gap=geocache[cachekey]
        if gap:notes.append(gap)
        if product and product.get('crop_label')==r['crop_name'] and product.get('unavailable_reason'):
            notes.append(product['unavailable_reason'])
            product=None
            base.update(yield_status='grain benchmark unavailable',price_status='grain benchmark unavailable')
        elif not product or product.get('crop_label')!=r['crop_name'] or not product.get('match_evidence'):
            product=None
            if r['exposed_acres']>0:
                confirmations.setdefault(r['crop_code'],{'crop_code':r['crop_code'],'crop':r['crop_name']})
            notes.append('Crop product mapping required; ask which USDA product represents this crop when metadata does not resolve it')
            base.update(yield_status='crop product mapping required',price_status='crop product mapping required')
        elif not portions:
            base.update(yield_status='valuation geography unavailable',price_status='valuation geography unavailable')
        for county,acres in portions:
            part={'acres':acres,'state_fips':str(county.STATEFP),'county_fips':str(county.COUNTYFP),'value_per_acre':None}
            if product:
                b=benchmarks(client,product,county.STATEFP,None if state_policy else county.COUNTYFP,year,
                             cfg.get('price_geography_policy','county_preferred'),
                             allow_national=cfg.get('allow_same_year_national_fallback') is True)
                part.update(b)
                y,p=b['yield_used'],b['price']
                part['yield_benchmark_used']=benchmark_label(y,b['state_yield_fallback'])
                part['price_benchmark_used']=benchmark_label(p,b['state_price_fallback'])
                if y['value'] is not None and p['value'] is not None:
                    if y['unit']!=product['production_unit']+' / ACRE' or p['unit']!='$ / '+product['production_unit']:raise ValueError('Incompatible units')
                    part['value_per_acre']=y['value']*p['value']
                notes.append(f"{county.STATEFP}/{county.COUNTYFP}: county yield {b['county_yield']['status']}; yield used {y['status']}; price {p['status']}"+('; SAME-YEAR STATE YIELD FALLBACK' if b['state_yield_fallback'] else ''))
                notes.append(b['yield_selection_basis'])
                notes.append('County price '+b['county_price']['status']+'; '+b['price_basis']+('; SAME-YEAR STATE PRICE FALLBACK' if b['state_price_fallback'] else ''))
                if p.get('benchmark_note'):
                    notes.append(f"{county.STATEFP}/{county.COUNTYFP}: {p['benchmark_note']}")
                details.append({**base,'row_type':'geographic_detail','state_fips':county.STATEFP,'county_fips':county.COUNTYFP,
                    'yield_benchmark_used':part['yield_benchmark_used'],'price_benchmark_used':part['price_benchmark_used'],
                    'exposed_acres':acres,'county_yield_status':b['county_yield']['status'],'county_yield_value':b['county_yield']['value'],
                    'yield_value':y['value'],'yield_unit':y['unit'],'yield_geography':json.dumps(y['geography']),
                    'yield_status':y['status'],'price_status':p['status'],'price_benchmark_note':p.get('benchmark_note'),
                    'yield_source_url':y.get('source_url'),'price_source_url':p.get('source_url'),
                    'yield_estimate_status':y.get('estimate_status'),'price_estimate_status':p.get('estimate_status'),
                    'yield_series':y['series'],'yield_retrieved_at_utc':y['retrieved_at_utc'],'price_value':p['value'],'price_unit':p['unit'],
                    'yield_source_csv_files':json.dumps(y.get('source_csv_files',[])), 'price_source_csv_files':json.dumps(p.get('source_csv_files',[])),
                    'price_series':p['series'],'price_geography':json.dumps(p['geography']),'price_retrieved_at_utc':p['retrieved_at_utc'],
                    'state_yield_fallback':b['state_yield_fallback'],'price_basis':b['price_basis'],
                    'county_price_value':b['county_price']['value'],'county_price_status':b['county_price']['status'],
                    'state_price_fallback':b['state_price_fallback'],
                    'national_yield_fallback':b['national_yield_fallback'],'national_price_fallback':b['national_price_fallback'],
                    'yield_selection_basis':b['yield_selection_basis'],
                    **aggregate([part],acres)})
            parts.append(part)
        result=aggregate(parts,r['exposed_acres'] or 0)
        if r['exposed_acres']==0 and len(parts)==1 and parts[0]['value_per_acre'] is not None:
            result.update(benchmark_crop_value_per_acre=parts[0]['value_per_acre'],exposed_crop_value_usd=0,valuation_status='valued')
        base.update(result,price_basis='; '.join(sorted({p['price_basis'] for p in parts if 'price_basis' in p})),explanation='; '.join(notes),
            geographic_benchmarks_json=json.dumps(parts,allow_nan=False))
        if product and portions:
            for field,source in [('yield','yield_used'),('price','price')]:
                base[field+'_status']='; '.join(sorted({p[source]['status'] for p in parts}))
                column=field+'_benchmark_used'
                base[column]=' / '.join(sorted({p[column] for p in parts}))
        # Expose verified independent inputs directly for single-geography rows.
        if len(parts)==1 and 'yield_used' in parts[0]:
            base['national_yield_fallback']=parts[0]['national_yield_fallback']
            base['national_price_fallback']=parts[0]['national_price_fallback']
            for field,src in [('yield','yield_used'),('price','price')]:
                b=parts[0][src]
                base.update({field+'_value':b['value'],field+'_unit':b['unit'],field+'_series':b['series'],
                    field+'_geography':json.dumps(b['geography']),field+'_retrieved_at_utc':b['retrieved_at_utc']})
                base[field+'_source_csv_files']=json.dumps(b.get('source_csv_files',[]))
                base[field+'_csv_loaded_at_utc']=b.get('loaded_at_utc')
                base[field+'_source_url']=b.get('source_url')
                base[field+'_estimate_status']=b.get('estimate_status')
                if 'published_value' in b:
                    base[field+'_published_value']=b['published_value']
                    base[field+'_published_unit']=b['published_unit']
        rows.append(base)
    if example:
        for row in rows+details:row['data_label']='SYNTHETIC EXAMPLE ONLY - NOT USDA DATA'
    audit_rows=rows
    write_valuation_report(out/'exposed_crop_value_audit.csv',audit_rows)
    if not include_zero_exposure and cfg.get('valuation_basis','exposure')=='exposure':
        rows=compact_heat_report(rows,hand['exposure_rows'])
    write_valuation_report(out/'exposed_crop_value.csv',rows,include_zero_exposure=include_zero_exposure)
    if details:
        write_valuation_report(out/'geographic_valuations.csv',details,include_zero_exposure=include_zero_exposure)
    if not include_zero_exposure:
        rows=[r for r in rows if r['exposed_acres']!=0]
    summaries=[]
    for key in sorted({(r['hazard'],r['event_or_scenario'],r['intensity_band_or_threshold'],r['vulnerability_type']) for r in rows}):
        group=[r for r in rows if (r['hazard'],r['event_or_scenario'],r['intensity_band_or_threshold'],r['vulnerability_type'])==key]
        valued=sum(r['valued_acres'] for r in group);unvalued=sum(r['unvalued_acres'] for r in group)
        summaries.append({'row_type':'total_separate_file','hazard':key[0],'event_or_scenario':key[1],'intensity_band_or_threshold':key[2],
            'vulnerability_type':key[3],
            'exposed_acres':sum(r['exposed_acres'] or 0 for r in group) if any(r['exposed_acres'] is not None for r in group) else None,'valued_acres':valued,'unvalued_acres':unvalued,
            'exposed_crop_value_usd':sum(r['exposed_crop_value_usd'] or 0 for r in group) if valued else None,
            'valuation_status':'not_applicable' if all(r['valuation_status']=='not_applicable' for r in group) else 'partial_total' if valued and unvalued>1e-7 else 'valued' if valued else 'unavailable'})
    if example:
        for row in summaries:row['data_label']='SYNTHETIC EXAMPLE ONLY - NOT USDA DATA'
    summary_fields=['row_type','hazard','event_or_scenario','intensity_band_or_threshold','vulnerability_type',
                    'exposed_acres','valued_acres','unvalued_acres','exposed_crop_value_usd','valuation_status']
    if example:summary_fields.append('data_label')
    write(out/'hazard_value_summary.csv',summaries,fields=summary_fields)
    summary=f'Exposed crop value — valuation year {year}\n\nMain report rows: {len(rows)}; upstream rows retained in audit: {len(audit_rows)}\nRows with valued acreage: {sum(r["valued_acres"]>0 for r in rows)}\nQuick Stats key available: {bool(client.key)}\n\nDollars are exposed crop value, not economic loss.\nTotals are independent per hazard/event/threshold. Do not sum nested thresholds or repeated dates.\nSee hazard_value_summary.csv for independent totals; geographic_valuations.csv contains supporting detail and must not be added to the main rows.\n'
    if hasattr(client,'inventory'):
        source_description = ('public USDA Quick Stats records gathered by Agent 4'
                              if valuation_source=='public_web' else 'offline Quick Stats CSV exports')
        summary=summary.replace('Quick Stats key available: '+str(bool(client.key)),
            f'Valuation source: {source_description} ({len(client.inventory)} files); the valuation script uses local evidence.')
    if example:
        summary='SYNTHETIC EXAMPLE ONLY - NO LIVE API REQUESTS\n'+summary.replace('Quick Stats key available:', 'Mock API credential configured:')
    if confirmations:
        crop_list=', '.join(f"{r['crop']} (ID {code})" for code,r in sorted(confirmations.items()))
        summary+=f'\nCrop product confirmation needed for: {crop_list}. Ask which USDA products represent these crops.\n'
    (out/'summary.txt').write_text(summary,encoding='utf-8')
    if vulnerability_citations:
        (out/'summary.txt').write_text('VALUATION BASIS: Agent 3 vulnerability-criterion acres, not all hazard-exposed acres.\n'+summary,encoding='utf-8')
    fallback=getattr(client,'public_fallback',None)
    (out/'nass_audit.json').write_text(json.dumps(client.audit,indent=2)+'\n')
    if fallback is not None:
        (out/'nass_public_fallback_audit.json').write_text(json.dumps(fallback.audit,indent=2)+'\n')
        (out/'local_csv_inventory.json').write_text(json.dumps(fallback.inventory,indent=2)+'\n')
    if hasattr(client,'inventory'):(out/'local_csv_inventory.json').write_text(json.dumps(client.inventory,indent=2)+'\n')
    report={'agent':'risk','report':'exposed_crop_value','valuation_year':year,'status':'partial_or_unavailable_benchmarks' if any(r['unvalued_acres']>0 for r in rows) else 'completed',
        'example_only':example,
        'aoi':hand['aoi'],'exposure_handoff':str(hand_path),'exposure_handoff_sha256':hashlib.sha256(hand_path.read_bytes()).hexdigest(),
        'valuation_basis':cfg.get('valuation_basis','exposure'),'vulnerability_handoffs':vulnerability_citations,
        'valuation_source':valuation_source,'offline':hasattr(client,'inventory'),
        'county_boundaries':str(county_path),'county_boundary_note':'Use full coverage for new AOIs; existing pilot county boundary vintage remains unverified.',
        'yield_geography_policy':('County yields for each spatial county portion, with explicitly labeled same-year state yield fallback'
            if cfg.get('yield_geography_policy')=='county_portions' else
            'STATE yields for each state portion when AOI spans multiple counties; otherwise county yield with same-year state fallback'),
        'multi_county_state_policy_applied':state_policy,
        'input_row_count':len(hand['exposure_rows']),'output_row_count':len(rows),'audit_row_count':len(audit_rows),
        'include_zero_exposure':include_zero_exposure,
        'effective_crop_products':products,'crop_product_confirmations_needed':list(confirmations.values()),
        'acreage_check':'Every upstream acreage row is retained in exposed_crop_value_audit.csv. Report CSVs omit exact zero exposure by default and may summarize fully assessed zero heat as N/A.',
        'units_check':'production units/acre * USD/production unit = USD/acre; multiplied only after exact product/practice/unit matching',
        'unavailable_upstream_hazards':{k:v for k,v in hand['stages'].items() if v['status'].startswith('blocked')},
        'source_documentation':'https://quickstats.nass.usda.gov/api','nass_audit':str(out/'nass_audit.json'),
        'nass_public_fallback_audit':str(out/'nass_public_fallback_audit.json') if fallback is not None else None,
        'limitations':['County or state marketing-year prices are benchmarks, not farm receipts.','No crop substitutions or unreviewed product assumptions.',
            'No economic loss, damage fractions, annual expected loss or combined multi-hazard total calculated.'],
        'config':cfg,'next_agent_started':False}
    (out/'handoff.json').write_text(json.dumps(report,indent=2)+'\n')
    if example:
        (out/'EXAMPLE_ONLY.txt').write_text('SYNTHETIC EXAMPLE ONLY. Fabricated geometry, crop acres and mocked NASS responses. Not USDA observations or pilot results. No network requests.\n')
        (out/'summary.txt').write_text('SYNTHETIC EXAMPLE ONLY - NOT USDA DATA\n'+(out/'summary.txt').read_text(encoding='utf-8'),encoding='utf-8')
    (root/'latest_risk.json').write_text(json.dumps({'handoff':str(out/'handoff.json'),'report':'exposed_crop_value'},indent=2)+'\n')
    print(summary);print('Report:',out/'exposed_crop_value.csv')
    if not example and cfg.get('numerical_vulnerability_enabled', True):
        import sys
        sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
        from numerical_workflow import automatic
        numerical_config = dict(cfg)
        if cfg.get('vulnerability_reference_file'):
            numerical_config['vulnerability_reference_file'] = str((Path(config_path).parent / cfg['vulnerability_reference_file']).resolve())
        automatic(out/'handoff.json', numerical_config, output_root)
    return out
