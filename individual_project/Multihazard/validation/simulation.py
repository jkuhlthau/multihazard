"""Independent arithmetic/coverage audit of synthetic Agent 3 -> 4 handoffs."""
import csv
from collections import defaultdict
from datetime import datetime, timezone
import hashlib
import json
import math
from pathlib import Path
import sys
from uuid import uuid4

if not __package__:
    sys.path.insert(0, str(Path(__file__).resolve().parents[3]))
from individual_project.Multihazard.vulnerability.flood_damage_report import flood_depth_groups

ACRE = 4046.8564224


def sha(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def key(r):
    return (int(r['crop_code']), int(r['crop_year']), r['hazard'],
            r.get('period', r.get('event_or_scenario')),
            r.get('threshold', r.get('intensity_band_or_threshold')))


def close(a, b):
    return a is None and b is None or a is not None and b is not None and math.isclose(float(a), float(b), rel_tol=1e-9, abs_tol=1e-7)


def expected(curve, s):
    """Independent calculation, deliberately does not call the vulnerability model."""
    try:
        if not curve or not s.get('source') or s.get('nonoverlap_verified') is not True:
            return None
        if s.get('hazard') not in [curve.get('hazard'), *curve.get('hazard_aliases', [])] or any(curve.get(f) != s.get(f) for f in ('metric','units')):
            return None
        if s.get('intensity') is None or isinstance(s['intensity'], bool):
            return None
        x, lo, hi = float(s['intensity']), float(curve['normalization_min']), float(curve['normalization_max'])
        if not all(math.isfinite(v) for v in (x,lo,hi)) or hi<=lo:
            return None
        if x in s.get('nodata_values',[]) or x<curve.get('valid_min',-math.inf) or x>curve.get('valid_max',math.inf):
            return None
        if curve.get('integer_only') and not x.is_integer():
            return None
        severity = min(1.,max(0.,(x-lo)/(hi-lo)))
        return severity, severity*severity
    except (ValueError,TypeError,KeyError):
        return None


def execute(config_path, output_root=None):
    config_path=Path(config_path).resolve();cfg=json.loads(config_path.read_text())
    rp=(config_path.parent/cfg['risk_handoff']).resolve();r=json.loads(rp.read_text())
    if cfg['risk_run_id']!=rp.parent.name:
        raise ValueError('Configured risk run ID does not match the selected handoff')
    if r.get('agent')!='risk' or r.get('report')!='simulated_loss':
        raise ValueError('Explicit simulated-loss Agent 4 handoff required')
    checks=[]
    def check(name, ok, detail=''):
        checks.append({'check':name,'status':'PASS' if ok else 'FAIL','detail':detail})
    def linked(path, digest, name):
        p=Path(path);check(name, p.is_file() and sha(p)==digest, str(p));return p
    vp=linked(r['vulnerability_handoff'],r['vulnerability_handoff_sha256'],'risk_to_vulnerability_hash')
    bp=linked(r['exposed_value_handoff'],r['exposed_value_handoff_sha256'],'risk_to_value_hash')
    ep=linked(r['exposure_handoff'],r['exposure_handoff_sha256'],'risk_to_exposure_hash')
    v,b,e=[json.loads(p.read_text()) for p in (vp,bp,ep)]
    csv_path=linked(rp.parent/'simulated_loss.csv',r['loss_csv_sha256'],'simulated_loss_csv_hash')
    with csv_path.open(encoding='utf-8-sig',newline='') as stream:
        reader=csv.DictReader(stream)
        csv_headers=reader.fieldnames
        csv_losses=list(reader)
    compact_fields=r.get('loss_csv_fields')
    expected_csv=[]
    compact_rows = r.get('loss_report_rows')
    for source_row in compact_rows if compact_rows is not None else r['loss_rows']:
        if r.get('include_zero_exposure') is False and source_row.get('exposed_acres') == 0:
            continue
        if compact_fields:
            report_row={header:source_row.get(field) for header,field in compact_fields.items()}
        elif r.get('loss_csv_area_units')=='acres':
            report_row={}
            for field,value in source_row.items():
                if field in ('mapped_coverage_m2','unmapped_m2','evaluated_area_m2','unknown_area_m2'):
                    report_row[field[:-3]+'_acres']=None if value is None else value/ACRE
                elif not field.endswith('_m2') and field!='intensity_strata_json':
                    report_row[field]=value
        else:
            report_row=source_row
        expected_csv.append(report_row)
    csv_fields=list(compact_fields) if compact_fields else list(dict.fromkeys(field for row in expected_csv for field in row))
    if compact_fields:
        check('loss_csv_header_order', csv_headers==csv_fields)
    check('loss_csv_matches_handoff',len(csv_losses)==len(expected_csv) and all(
          row=={field:'' if source_row.get(field) is None else str(source_row[field]) for field in csv_fields}
          for row,source_row in zip(csv_losses,expected_csv)))
    check('agent_contracts', v.get('agent')=='vulnerability' and v.get('vulnerability_mode')=='synthetic' and
          b.get('report')=='exposed_crop_value' and b.get('valuation_basis')=='exposure' and e.get('agent')=='exposure')
    check('shared_exposure_lineage',Path(v['input_handoff']).resolve()==ep and Path(b['exposure_handoff']).resolve()==ep and
          v['input_handoff_sha256']==sha(ep)==b['exposure_handoff_sha256'])
    # Reuse the existing validator's geometry reader, including CRS/selection checks.
    if __package__:
        from .run import benchmark_price_conversion_valid, flood_depth_units_valid, geometry
    else:
        from run import benchmark_price_conversion_valid, flood_depth_units_valid, geometry
    aoi_path=(config_path.parent/cfg.get('aoi_geometry',e['aoi']['output'])).resolve()
    aoi=geometry(aoi_path,cfg.get('aoi_layer'),cfg.get('aoi_field'),cfg.get('aoi_value'))
    for name,h in [('exposure',e),('vulnerability',v),('valuation',b),('risk',r)]:
        check(name+'_aoi', aoi.symmetric_difference(geometry(h['aoi']['output'])).area<.1)
    if e.get('input_handoff'):
        prep=linked(e['input_handoff'],e['input_handoff_sha256'],'exposure_to_preparation_hash')
        prep_data=json.loads(prep.read_text())
        check('preparation_aoi',aoi.symmetric_difference(geometry(prep_data['aoi']['output'])).area<.1)
        for record in prep_data['records']:
            contract=record.get('preparation_readiness',{})
            if record['dataset']=='flood_depth' and contract.get('status')=='ready':
                raster=linked(record['output'],contract['output_sha256'],'prepared_flood_depth_hash')
                check('prepared_flood_depth_units',raster.is_file() and flood_depth_units_valid(raster,contract))
    else:
        checks.append({'check':'exposure_to_preparation','status':'NOT CHECKED','detail':'Fixture has no Agent 1 lineage; not a complete real source-data audit.'})
    lp=linked(v['curve_library_path'],v['curve_library_sha256'],'curve_library_hash')
    library=json.loads(lp.read_text());curves={c['id']:c for c in v['curve_library']}
    check('library_snapshot',len(curves)==len(library['curves']) and library.get('synthetic_data') is True and all(
          all(c.get(f)==curves.get(c['id'],{}).get(f) for f in c) for c in library['curves']))
    check('synthetic_thresholds_and_sources',all(c.get('source')==library.get('source') and c.get('synthetic_data') is True and
          c.get('type')=='synthetic_power' and c.get('crop_code')=='*' and
          math.isfinite(float(c['normalization_min'])) and math.isfinite(float(c['normalization_max'])) and
          c['normalization_max']>c['normalization_min'] for c in curves.values()))
    ip=v.get('intensity_input')
    source=json.loads(linked(ip,v['intensity_input_sha256'],'intensity_input_hash').read_text()) if ip else []
    ordered=[s for row in e['exposure_rows'] for s in source if key(s)==key(row)]
    check('all_input_strata_have_exposure',len(ordered)==len(source))
    source=ordered
    band_rows = defaultdict(list)
    band_groups = {}
    if compact_rows is not None:
        cutoffs = v.get('config', {}).get('flood_damage_depth_cutoffs_ft')
        check('loss_csv_flood_depth_cutoffs_match_agent3',r.get('flood_depth_cutoffs_ft')==cutoffs)
        band_groups = flood_depth_groups(source, cutoffs) if cutoffs is not None else {}
        for row in compact_rows:
            band_rows[key(row)].append(row)
    dp=linked(vp.parent/'intensity_assessments.json',r['intensity_assessments_sha256'],'assessments_hash')
    details=json.loads(dp.read_text())
    check('stratum_count',len(source)==len(details))
    for i,(s,d) in enumerate(zip(source,details)):
        check(f'stratum_{i}_original_measurement',all(d.get(f)==value for f,value in s.items()))
        if v.get('config', {}).get('derive_flood_intensity_strata') and s.get('source_units') == 'm':
            check(f'stratum_{i}_flood_depth_conversion',s.get('units')=='ft' and
                  isinstance(s.get('intensity'), (int, float)) and
                  close(s['intensity'] * .3048,s.get('source_intensity')))
        result=expected(curves.get(s.get('curve_id')),s)
        curve=curves.get(s.get('curve_id'),{})
        check(f'stratum_{i}_curve_provenance',d.get('vulnerability_source')==curve.get('source'))
        units_ok=all(curve.get(f)==s.get(f) for f in ('metric','units'))
        checks.append({'check':f'stratum_{i}_metric_units','status':'PASS' if units_ok else 'NOT CHECKED',
                       'detail':'Exact metric/unit match' if units_ok else 'Incompatible input correctly left unavailable; provide matching physical units.'})
        check(f'stratum_{i}_severity_and_square',close(d.get('normalized_severity'),result[0] if result else None) and
              close(d.get('damage_fraction'),result[1] if result else None))
        check(f'stratum_{i}_status', d.get('synthetic_data') is True and d.get('assessment_status')==('simulated' if result else 'simulated_unavailable'))
    ap=linked(bp.parent/'exposed_crop_value_audit.csv',r['valuation_audit_sha256'],'valuation_csv_hash')
    with ap.open(encoding='utf-8-sig') as stream:benchmarks=list(csv.DictReader(stream))
    maps=[]
    for name,rows in [('exposure',e['exposure_rows']),('vulnerability',v['vulnerability_rows']),('risk',r['loss_rows']),('valuation',benchmarks)]:
        mapping={key(row):row for row in rows};maps.append(mapping)
        check(name+'_unique_rows',len(mapping)==len(rows))
    em,vm,rm,bm=maps
    check('row_coverage',set(em)==set(vm)==set(rm)==set(bm))
    if compact_rows is not None:
        check('loss_csv_parent_coverage',set(band_rows)==set(em))
    check('strata_exposure_keys',all(key(s) in em for s in source))
    dataset_coverage=[]
    for curve in curves.values():
        aliases=[curve['hazard'],*curve.get('hazard_aliases',[])]
        group=[row for row in e['exposure_rows'] if row['hazard'] in aliases]
        dataset_coverage.append({'hazard':curve['hazard'],'exposure_rows':len(group),
            'coverage_status':'source_coverage_requires_review' if group else 'unavailable_no_upstream_exposure_rows',
            'synthetic_data':True,'upstream_statuses':json.dumps(e.get('stages',{})),
            'assessment_status':'simulated','note':'Absent hazard inputs are unknown, never zero severity or loss.'})
    coverage=[]
    for k,original in em.items():
        if any(k not in m for m in (vm,rm,bm)):continue
        vr,rr,br=vm[k],rm[k],bm[k];area=original['exposed_m2'];acres=original['exposed_acres']
        prefix='|'.join(map(str,k))
        if compact_fields and compact_fields.get('hazard intensity') == 'reported_threshold':
            threshold = original.get('threshold')
            if original['hazard'] == 'flood_depth' and threshold == 'Depth >0 m':
                threshold = 'Depth >0 ft'
            check(prefix+'_reported_threshold',rr.get('reported_threshold')==threshold)
        check(prefix+'_crop_and_exposure_preserved',all(vr.get(f)==val for f,val in original.items() if f!='status') and vr.get('exposure_status')==original.get('status') and
              all(rr.get(f)==original.get(f) for f in ('crop_code','crop_name','crop_year','hazard','period','threshold','exposed_m2','exposed_acres')))
        check(prefix+'_acre_units',close(area/ACRE if area is not None else None,acres) and close(br.get('exposed_acres') or None,acres))
        strata=[s for s in source if key(s)==k];known=0.;weighted=0.;assigned=0.;fractions=set()
        for s in strata:
            assigned+=float(s['area_m2']);res=expected(curves.get(s.get('curve_id')),s)
            check(prefix+'_positive_stratum_area',float(s['area_m2'])>0)
            if res:known+=float(s['area_m2']);weighted+=float(s['area_m2'])*res[1];fractions.add(res[1])
        check(prefix+'_area_coverage',assigned<=area+1e-6 if area is not None else not strata)
        unknown=max(0.,area-known) if area is not None else None
        fraction=weighted/area if area is not None and area>0 and unknown<=1e-6 else None
        check(prefix+'_damage_weighting',close(vr['evaluated_area_m2'],known) and close(vr['unknown_area_m2'],unknown) and
              close(vr['area_weighted_damage_fraction'],fraction) and close(rr['damage_fraction'],fraction))
        parts=json.loads(br.get('geographic_benchmarks_json') or '[]');values=set();value=0.;valued=0.
        for p in parts:
            pv=p.get('value_per_acre');values.add(pv)
            if pv is None:continue
            y,price=p['yield_used'],p['price']
            check(prefix+'_valuation_units',y['unit'].endswith(' / ACRE') and price['unit']=='$ / '+y['unit'].removesuffix(' / ACRE'))
            check(prefix+'_benchmark_arithmetic',close(pv,y['value']*price['value']))
            if 'published_value' in price:
                check(prefix+'_published_price_conversion',benchmark_price_conversion_valid(price))
            valued+=p['acres'];value+=p['acres']*pv
        bv=float(br['exposed_crop_value_usd']) if br.get('exposed_crop_value_usd') not in ('',None) else None
        unvalued=float(br.get('unvalued_acres') or 0)
        check(prefix+'_value_and_coverage',close(valued,float(br.get('valued_acres') or 0)) and
              (acres is None or close(valued+unvalued,acres)) and (bv is None or close(bv,value)))
        loss=bv*fraction if fraction is not None and bv is not None and unvalued<=1e-7 and not (len(values)>1 and len(fractions)>1) else None
        check(prefix+'_loss',close(rr['simulated_economic_loss_usd'],loss) and rr['assessment_status']==('simulated' if loss is not None else 'simulated_unavailable'))
        if compact_fields:
            crop_loss=acres*fraction if acres is not None and fraction is not None else None
            check(prefix+'_crop_loss_acres',close(rr['curve_estimated_crop_loss_acres'],crop_loss))
        if compact_rows is not None:
            reported = band_rows[k]
            sizes = band_groups.get(k)
            if not sizes:
                check(prefix+'_unbanded_loss_report',len(reported)==1 and all(
                      reported[0].get(field)==rr.get(field) for field in compact_fields.values()))
            else:
                acre_factor = e.get('m2_per_acre', ACRE)
                expected_bands = []
                rate = next(iter(values)) if bv is not None and unvalued<=1e-7 and len(values)==1 else None
                for label, items in sizes:
                    area_in_band = math.fsum(s['area_m2'] for s in items)
                    damage_parts = [expected(curves.get(s.get('curve_id')),s) for s in items]
                    crop_loss = (math.fsum(s['area_m2']*d[1] for s,d in zip(items, damage_parts)) / acre_factor
                                 if all(d is not None for d in damage_parts) else None)
                    expected_bands.append((label+' ft',area_in_band/acre_factor,crop_loss))
                remainder = acres - math.fsum(b[1] for b in expected_bands)
                if remainder>1e-6:
                    expected_bands.append(('Depth band unavailable',remainder,None))
                check(prefix+'_flood_band_rows',remainder>=-1e-6 and len(reported)==len(expected_bands))
                for band_row,(label,band_acres,band_crop_loss) in zip(reported,expected_bands):
                    check(prefix+'_'+label+'_band_loss',band_row.get('reported_threshold')==label and
                          band_row.get('crop_name')==rr['crop_name'] and close(band_row.get('exposed_acres'),band_acres) and
                          close(band_row.get('pct_crop_type_exposed'),100*band_acres*acre_factor/original['crop_area_m2']) and
                          close(band_row.get('damage_fraction'),band_crop_loss/band_acres if band_crop_loss is not None else None) and
                          close(band_row.get('curve_estimated_crop_loss_acres'),band_crop_loss) and
                          close(band_row.get('simulated_economic_loss_usd'),band_crop_loss*rate if band_crop_loss is not None and rate is not None else None))
        check(prefix+'_risk_intensity_handoff',json.loads(rr['intensity_strata_json'])==[d for d in details if key(d)==k])
        ids=sorted({s.get('curve_id','') for s in strata})
        sources=sorted({curves[i]['source'] for i in ids if i in curves})
        check(prefix+'_curve_metadata',vr.get('curve_id')==(';'.join(ids) or None) and
              vr.get('vulnerability_source')==(';'.join(sources) or None) and
              rr.get('curve_id')==vr.get('curve_id') and rr.get('vulnerability_source')==vr.get('vulnerability_source'))
        if original.get('mapped_coverage_m2') is not None and original.get('crop_area_m2') is not None:
            check(prefix+'_hazard_coverage_bounds',0<=original['mapped_coverage_m2']<=original['crop_area_m2']+.1 and
                  (area is None or 0<=area<=original['mapped_coverage_m2']+.1))
        coverage.append({'crop_code':k[0],'crop_year':k[1],'hazard':k[2],'period':k[3],'threshold':k[4],
                         'exposed_acres':acres,'evaluated_acres':known/ACRE,'unknown_acres':unknown/ACRE if unknown is not None else None,
                         'unknown_hazard_coverage_acres':max(0,original['crop_area_m2']-original['mapped_coverage_m2'])/ACRE if original.get('mapped_coverage_m2') is not None and original.get('crop_area_m2') is not None else None,
                         'unvalued_acres':unvalued,'synthetic_data':True,'assessment_status':'simulated'})
    check('simulation_labels_and_no_insurance_use',all(h.get('synthetic_data') is True and h.get('insurance_recommendations_allowed') is False and 'SIMULATED' in h.get('data_label','') for h in (v,r)) and
          all(row.get('synthetic_data') is True and 'SIMULATED' in row.get('data_label','') for row in v['vulnerability_rows']+r['loss_rows']))
    check('no_combined_loss',r.get('combined_multihazard_loss_usd') is None)
    checks.append({'check':'scientific_curve_validation','status':'NOT CHECKED','detail':'Synthetic assumptions cannot validate crop science or support insurance recommendations.'})
    checks.append({'check':'independent_GIS_and_source_coverage','status':'NOT CHECKED','detail':'Internal handoff/arithmetic audit only; retain Agent 1/2 coverage limitations and obtain independent spatial verification.'})
    status='FAIL' if any(c['status']=='FAIL' for c in checks) else 'INCOMPLETE'
    root=Path(output_root) if output_root else Path(__file__).resolve().parents[2]/'outputs/multihazard'
    out=root/'05_validation'/(datetime.now(timezone.utc).strftime('%Y%m%dT%H%M%SZ')+'_'+uuid4().hex[:6]);out.mkdir(parents=True)
    for name,rows in [('checks.csv',checks),('coverage_by_crop_period.csv',coverage),('dataset_coverage.csv',dataset_coverage)]:
        with (out/name).open('w',newline='',encoding='utf-8') as stream:
            writer=csv.DictWriter(stream,fieldnames=list(dict.fromkeys(f for row in rows for f in row)));writer.writeheader();writer.writerows(rows)
    report={'agent':'validation','report':'simulated_loss_audit','status':status,'synthetic_data':True,
            'assessment_status':'simulated','risk_handoff':str(rp),'risk_run_id':rp.parent.name,'risk_handoff_sha256':sha(rp),
            'data_label':'SIMULATED - NOT SCIENTIFICALLY VALIDATED - NO INSURANCE RECOMMENDATIONS',
            'checks':checks,'config':cfg}
    (out/'handoff.json').write_text(json.dumps(report,indent=2,allow_nan=False)+'\n')
    (out/'summary.txt').write_text(report['data_label']+'\nValidation: '+status+'\n'+'\n'.join(c['status']+' | '+c['check']+' | '+c['detail'] for c in checks)+'\n')
    print('Simulation audit:',status,out/'handoff.json');return out
