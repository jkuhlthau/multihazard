"""Example-only cross-state validation, reusing an explicitly selected synthetic run."""
import argparse
from datetime import datetime,timezone
import importlib.util
import json
from pathlib import Path
import sys
from uuid import uuid4

BASE=Path(__file__).resolve().parent
sys.path.insert(0,str(BASE.parent/'risk'))
from exposed_value import execute as value,write
from local_quickstats import expected_series
SPEC=importlib.util.spec_from_file_location('multihazard_validation_runner',BASE/'run.py')
VALIDATION=importlib.util.module_from_spec(SPEC);SPEC.loader.exec_module(VALIDATION)
validate=VALIDATION.execute
import geopandas as gpd


def run(source):
    source=Path(source).resolve();exposure=json.loads(source.read_text())
    if 'synthetic_pipeline' not in str(source):raise ValueError('This example requires explicitly labeled synthetic pipeline inputs')
    prep=json.loads(Path(exposure['input_handoff']).read_text())
    root=BASE.parents[1]/'outputs/multihazard/validation_examples'/(
        datetime.now(timezone.utc).strftime('%Y%m%dT%H%M%SZ')+'_'+uuid4().hex[:6]);root.mkdir(parents=True)
    exports=root/'csv_exports';exports.mkdir()
    cfg=json.loads((BASE.parent/'risk/config.json').read_text())
    county=next(r['output'] for r in prep['records'] if r['dataset']=='counties')
    counties=gpd.read_file(county)
    observations=[]
    for _,c in counties.iterrows():
        for product in cfg['crop_products'].values():
            for stat in ['YIELD','PRICE RECEIVED']:
                q={k:product[k] for k in ['commodity_desc','class_desc','util_practice_desc']}
                q['prodn_practice_desc']='ALL PRODUCTION PRACTICES'
                q.update(year='2025',source_desc='SURVEY',sector_desc='CROPS',domain_desc='TOTAL',domaincat_desc='NOT SPECIFIED',
                    freq_desc='ANNUAL',state_ansi=str(c.STATEFP),county_ansi=str(c.COUNTYFP) if stat=='YIELD' else '',
                    agg_level_desc='COUNTY' if stat=='YIELD' else 'STATE',statisticcat_desc=stat,
                    reference_period_desc='YEAR' if stat=='YIELD' else 'MARKETING YEAR',
                    unit_desc='BU / ACRE' if stat=='YIELD' else '$ / BU')
                observations.append({**q,'short_desc':expected_series(q),'Value':'50' if stat=='YIELD' else '10'})
    write(exports/'SYNTHETIC_EXAMPLE_ONLY.csv',observations)
    cfg.update(exposure_handoff=str(source),valuation_basis='exposure',valuation_source='local_csv',quickstats_csv_folder=str(exports),
        county_boundaries=county,price_geography_policy='state',yield_geography_policy='county_portions')
    risk_cfg=root/'risk.json';risk_cfg.write_text(json.dumps(cfg,indent=2))
    risk_folder=value(risk_cfg,output_root=root/'outputs',example=True)
    vcfg={'risk_handoff':str(risk_folder/'handoff.json'),'risk_run_id':risk_folder.name,
        'aoi_geometry':exposure['aoi']['output'],'independent_gis_result':None,'example_only':True}
    path=root/'validation.json';path.write_text(json.dumps(vcfg,indent=2))
    out=validate(path,output_root=root/'outputs')
    audit=json.loads((out/'handoff.json').read_text())
    check=next(c for c in audit['checks'] if c['check']=='geographic_benchmarks_and_value_reconciliation')
    assert check['status']=='PASS' and check['valued_portions']>0
    assert not any(c['status']=='FAIL' for c in audit['checks'])
    assert next(c for c in audit['checks'] if c['check']=='independent_gis_spot_check')['status']=='NOT CHECKED'
    # Same validator and code, different configured geometry. Wrong reuse must fail.
    smaller=Path(prep['aoi']['source']).parent/'small.gpkg'
    if smaller.exists():
        mismatch={**vcfg,'aoi_geometry':str(smaller)};path2=root/'different_aoi.json';path2.write_text(json.dumps(mismatch,indent=2))
        rejected=validate(path2,output_root=root/'mismatched_aoi')
        bad=json.loads((rejected/'handoff.json').read_text())
        assert bad['status']=='FAIL'
    else:raise ValueError('The paired sample AOI is required for configuration-change testing')
    manifest=json.loads((source.parents[4]/'verification.json').read_text())
    second=Path(manifest['runs']['small']['exposure'])
    second_hand=json.loads(second.read_text())
    second_cfg={**cfg,'exposure_handoff':str(second)}
    second_path=root/'small_risk.json';second_path.write_text(json.dumps(second_cfg,indent=2))
    second_risk=value(second_path,output_root=root/'small/outputs',example=True)
    second_validation={**vcfg,'risk_handoff':str(second_risk/'handoff.json'),'risk_run_id':second_risk.name,'aoi_geometry':second_hand['aoi']['output']}
    second_path=root/'small_validation.json';second_path.write_text(json.dumps(second_validation,indent=2))
    second_output=validate(second_path,output_root=root/'small/outputs')
    second_audit=json.loads((second_output/'handoff.json').read_text())
    assert not any(c['status']=='FAIL' for c in second_audit['checks'])
    (root/'verification.json').write_text(json.dumps({'example_only':True,'cross_state_geographic_checks':'PASS',
        'positive_county_yield_and_state_price_portions':check['valued_portions'],'aoi_configuration_requires_no_code_edits':True,
        'mismatched_geometry_rejected':True,'second_aoi_matching_run_validated':True,
        'second_aoi_validation_report':str(second_output/'summary.txt'),
        'independent_gis':'NOT CHECKED; no external independent result supplied',
        'validation_report':str(out/'summary.txt'),'risk_report':str(risk_folder/'exposed_crop_value.csv')},indent=2)+'\n')
    print('CROSS-STATE EXAMPLE PASSED:',root/'verification.json');return root


if __name__=='__main__':
    parser=argparse.ArgumentParser(description=__doc__);parser.add_argument('--exposure-handoff',required=True)
    run(parser.parse_args().exposure_handoff)
