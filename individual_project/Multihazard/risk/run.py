"""Agent 4 starter: verify upstream lineage and report economic-risk readiness."""
import argparse
from datetime import datetime, timezone
import hashlib
import json
from pathlib import Path
from uuid import uuid4
import os
import pyproj
os.environ['PROJ_DATA']=pyproj.datadir.get_data_dir()
os.environ['PROJ_LIB']=pyproj.datadir.get_data_dir()
import geopandas as gpd

ASSESSMENTS={'flood':'flood_depth_soil_drainage_indicator','drought':'drought_soil_water_storage_indicator',
    'heat':'heat_soil_water_storage_indicator','hail':'hail_size_band_crop_overlap'}


def hazard_readiness(hazard,upstream,config):
    status=upstream['status'];missing=[]
    if status.startswith('not_applicable'):
        return {'hazard':hazard,'status':'not_applicable','upstream_status':status,
            'reason':'No >95 F crop overlap in supplied dates.' if hazard=='heat' else 'No eligible local hail-report dates in the AOI; not evidence of no hail.',
            'potential_loss_usd':None,'missing_inputs':[]}
    for field in ['yield_input','price_input','loss_response_input']:
        if not config.get(field):missing.append(field)
    # This starter cannot approve economic evidence just because a path is set.
    missing.append('economic_input_ingestion_and_applicability_review_not_implemented')
    if hazard=='flood' and status=='provisional_depth_encoding':missing.append('flood_depth_encoding_and_vintage_verification')
    return {'hazard':hazard,'status':'not_ready_for_loss_estimation','upstream_status':status,
        'reason':'Susceptibility or size-band exposure is not a yield-loss fraction.',
        'potential_loss_usd':None,'missing_inputs':missing}


def execute(config_path,output_root=None):
    config_path=Path(config_path).resolve();config=json.loads(config_path.read_text())
    if not config.get('exposure_handoff'):raise ValueError('Set exposure_handoff to Agent 2’s handoff for this run')
    path=(config_path.parent/config['exposure_handoff']).resolve();exposure=json.loads(path.read_text())
    if exposure.get('agent')!='exposure':raise ValueError('Explicit Agent 2 exposure handoff required')
    if {r['crop_year'] for r in exposure['exposure_rows']}!={config['crop_year']}:raise ValueError('Crop year mismatch')
    if set(config['vulnerability_handoffs'])!=set(ASSESSMENTS):raise ValueError('All four hazard handoffs required')
    aoi=gpd.read_file(exposure['aoi']['output']).to_crs(5070).geometry.union_all()
    hazards=[];citations={}
    for hazard,relative in config['vulnerability_handoffs'].items():
        source=(config_path.parent/relative).resolve();h=json.loads(source.read_text())
        if h.get('agent')!='vulnerability' or h.get('assessment')!=ASSESSMENTS[hazard]:raise ValueError(f'{hazard}: wrong vulnerability handoff')
        other=gpd.read_file(h['aoi']['output']).to_crs(5070).geometry.union_all()
        if not aoi.equals_exact(other,1e-6):raise ValueError(f'{hazard}: AOI differs')
        lineage=h.get('citations',{}).get('exposure_handoff')
        if not lineage or Path(lineage).resolve()!=path:raise ValueError(f'{hazard}: different Agent 2 lineage')
        if h.get('crop_year',config['crop_year'])!=config['crop_year']:raise ValueError(f'{hazard}: crop year differs')
        hazards.append(hazard_readiness(hazard,h,config))
        citations[hazard]={'handoff':str(source),'sha256':hashlib.sha256(source.read_bytes()).hexdigest(),
            'upstream_citations':h.get('citations',{}),'upstream_limitations':h.get('limitations',[])}
    crops={int(r['crop_code']):r['crop_name'] for r in exposure['exposure_rows']}
    report={'agent':'risk','status':'setup_complete_economic_inputs_needed','phase':'input_readiness_only',
        'created_at_utc':datetime.now(timezone.utc).isoformat(),'crop_year':config['crop_year'],'aoi':exposure['aoi'],
        'config':config,'crop_count':len(crops),'crops':[{'crop_code':code,'crop_name':name} for code,name in sorted(crops.items())],
        'hazard_readiness':hazards,'potential_loss_usd':None,'combined_multihazard_loss_usd':None,
        'next_needed_inputs':['crop-specific sourced yield and matching price units','supported crop/hazard yield-loss responses or explicitly approved hypothetical loss scenarios'],
        'limitations':['Readiness check only; no economic-input ingestion or loss calculation is implemented in this starter.',
            'All monetary results remain unavailable; susceptibility percentages are not damage fractions.',
            'N/A and unknown are not zero-dollar loss. Do not sum repeated dates, nested thresholds or overlapping hazards.',
            'Conditional scenario/event loss is distinct from annual expected loss, which needs additional probability evidence.'],
        'citations':{'exposure_handoff':str(path),'exposure_handoff_sha256':hashlib.sha256(path.read_bytes()).hexdigest(),
            'vulnerability_handoffs':citations,'retrieval_note':'Existing local handoffs reused. No new dataset retrieval; original data citations retained upstream.'},
        'tool_sha256':hashlib.sha256(Path(__file__).read_bytes()).hexdigest(),'next_agent_started':False}
    root=Path(output_root) if output_root else Path(__file__).resolve().parents[2]/'outputs/multihazard'
    out=root/'04_risk'/(datetime.now(timezone.utc).strftime('%Y%m%dT%H%M%SZ')+'_'+uuid4().hex[:6]);out.mkdir(parents=True)
    for name in ['risk_readiness.json','handoff.json']:
        (out/name).write_text(json.dumps(report,indent=2,allow_nan=False)+'\n')
    (root/'latest_risk.json').write_text(json.dumps({'status':report['status'],'handoff':str(out/'handoff.json')},indent=2)+'\n')
    print('Readiness report:',out/'risk_readiness.json')
    for hazard in hazards:print(hazard['hazard']+': '+hazard['status'])
    return report


if __name__=='__main__':
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--config',type=Path,default=Path(__file__).with_name('config.json'))
    parser.add_argument('--report',choices=['exposed_crop_value','readiness','simulated_loss'],default='exposed_crop_value')
    args=parser.parse_args()
    if args.report=='simulated_loss':
        from simulated_loss import execute as simulated_loss
        simulated_loss(args.config)
    elif args.report=='readiness':execute(args.config)
    else:
        from exposed_value import execute as exposed_value
        exposed_value(args.config)
