"""Agent 1 owns physical encoding and exact-event readiness decisions."""
from datetime import datetime,timezone
import hashlib
from pathlib import Path
import numpy as np
import rasterio

NOAA='https://www.nssl.noaa.gov/projects/mrms/operational/tables.php'


def sha(path):
    digest=hashlib.sha256()
    with Path(path).open('rb') as stream:
        for chunk in iter(lambda:stream.read(1024*1024),b''):digest.update(chunk)
    return digest.hexdigest()


def depth_ready(record,declaration):
    result={'owner':'data_prep','status':'needs_review','physical_units':record.get('prepared_units'),
        'encoding_verified':False,'reason':'Exact-source encoding, background and scenario evidence required; a unit label or stored scale=1 is insufficient.'}
    if declaration:
        for field in ('background_definition','zero_is_valid','scenario'):
            if declaration.get(field) is not None:
                result[field]=declaration[field]
    if not record.get('output'):return result
    required=['source_sha256','raw_scale','raw_offset','physical_units','evidence','background_definition','scenario','zero_is_valid','missing_raw_values']
    if not declaration or declaration.get('reviewed') is not True or any(declaration.get(k) is None for k in required):return result
    if not all(declaration[k] for k in ['evidence','background_definition','scenario']):return result
    if not isinstance(declaration['zero_is_valid'],bool) or not isinstance(declaration['missing_raw_values'],list):return result
    if declaration['zero_is_valid'] and 0 in declaration['missing_raw_values']:
        result['reason']='Zero/background declarations conflict';return result
    prior=record.get('preparation_readiness',{})
    if prior.get('status')=='ready':
        if prior.get('canonical_units')=='ft' and prior.get('declaration')==declaration and prior.get('source_sha256')==sha(record['source']) and prior.get('output_sha256')==sha(record['output']):return prior
        result['reason']='Previously approved artifact/source changed; perform fresh preparation instead of applying a conversion twice';return result
    metadata_units=(record.get('depth_unit_metadata') or {}).get('units')
    if metadata_units and metadata_units!=declaration['physical_units']:
        result['reason']='Declared physical units conflict with cited product units';return result
    if declaration['source_sha256']!=sha(record['source']):
        result['reason']='Encoding evidence does not match source SHA256';return result
    scale=float(declaration['raw_scale']);offset=float(declaration['raw_offset'])
    if not np.isfinite(scale) or scale<=0 or not np.isfinite(offset) or declaration['physical_units'] not in ['ft','m']:
        result['reason']='Unsupported depth conversion';return result
    with rasterio.open(record['output']) as src:
        data=src.read(1,masked=True);known=~np.ma.getmaskarray(data)&np.isfinite(data.data)
        known &= ~np.isin(data.data,declaration['missing_raw_values'])
        if not declaration['zero_is_valid']:known &= data.data!=0
        # Declaration specifies the TOTAL raw-to-physical conversion. Never apply
        # the embedded scale a second time; retain it in the evidence audit.
        meters_per_unit = .3048 if declaration['physical_units']=='m' else 1.
        scale_to_feet, offset_feet = scale / meters_per_unit, offset / meters_per_unit
        values = data.data.astype('float64') * scale_to_feet + offset_feet
        if declaration['zero_is_valid']:
            values[data.data == 0] = 0
        if (values[known]<0).any():
            result['reason']='Negative depths remain after declared conversion; define source missing codes in Agent 1 before use';return result
        profile=src.profile.copy();profile.update(dtype='float32',nodata=-9999)
        target=Path(record['output']).with_name('ready_depth_'+hashlib.sha256(Path(record['output']).name.encode()).hexdigest()[:8]+'.tif')
        with rasterio.open(target,'w',**profile) as dst:
            dst.write(np.where(known,values,-9999).astype('float32'),1);dst.write_mask(known.astype('uint8')*255)
            dst.units=('ft',);dst.scales=(1.,);dst.offsets=(0.,)
            dst.update_tags(agent1_encoding_evidence=str(declaration['evidence']),scenario=str(declaration['scenario']))
    record['raw_prepared_output']=record['output'];record['output']=str(target)
    return {'owner':'data_prep','status':'ready','encoding_verified':True,'canonical_units':'ft',
        'canonical_scale':1,'canonical_offset':0,'declaration':declaration,'output_sha256':sha(target),
        'raw_scale_to_feet':scale_to_feet,'raw_offset_feet':offset_feet,
        'scenario':declaration['scenario'],'source_sha256':declaration['source_sha256']}


def mesh_ready(record,event):
    prior=record.get('preparation_readiness',{})
    if prior.get('status')=='ready':
        if prior.get('event_utc_date')==event['event_utc_date'] and prior.get('source_sha256')==sha(record['source']) and prior.get('output_sha256')==sha(record['output']):return prior
        raise ValueError('Approved MESH artifact/source changed; rerun fresh Agent 1 preparation')
    with rasterio.open(record['source']) as original:
        tags=original.tags(1)
        expected=int(datetime.fromisoformat(event['mesh_window_end_utc']).timestamp())
        if tags.get('GRIB_ELEMENT')!='MESHMax1440min' or int(tags.get('GRIB_VALID_TIME',-1))!=expected:
            raise ValueError('MESH embedded product/valid time conflicts with local-report UTC event')
        if tags.get('GRIB_UNIT')!='[mm]' or original.scales!=(1.,) or original.offsets!=(0.,):
            raise ValueError('MESH units/scaling unresolved')
    with rasterio.open(record['output']) as src:
        data=src.read(1,masked=True);valid=~np.ma.getmaskarray(data)&np.isfinite(data.data)
        if (valid&(data.data<0)&~np.isin(data.data,[-1,-3])).any():raise ValueError('Unknown negative MESH code')
        known=valid&(data.data>=0);profile=src.profile.copy()
        target=Path(record['output']).with_name('ready_mesh_'+event['event_utc_date'].replace('-','')+'.tif')
        with rasterio.open(target,'w',**profile) as dst:
            dst.write(data.data,1);dst.write_mask(known.astype('uint8')*255);dst.units=('mm',)
            dst.scales=(1.,);dst.offsets=(0.,);dst.update_tags(1,**tags)
    record['raw_prepared_output']=record['output'];record['output']=str(target)
    return {'owner':'data_prep','status':'ready','canonical_units':'mm','canonical_scale':1,'canonical_offset':0,
        'event_utc_date':event['event_utc_date'],'window_end_utc':event['mesh_window_end_utc'],
        'product':'MESHMax1440min','event_reports':event['reports'],'flag_definitions':{'-1':'missing','-3':'no coverage','0':'no positive estimated size'},
        'flag_source':NOAA,'source_sha256':sha(record['source']),'output_sha256':sha(target)}


def finalize(report):
    config={spec['id']:spec for spec in report['config']['datasets']}
    readiness={}
    for record in report['records']:
        if record['dataset'] in ['draft_dfirm_depth','flood_depth']:
            try:record['preparation_readiness']=depth_ready(record,config[record['dataset']].get('depth_encoding'))
            except Exception as exc:record['preparation_readiness']={'owner':'data_prep','status':'needs_review','reason':type(exc).__name__+': '+str(exc)}
            readiness.setdefault('flood_depth',[]).append(record['preparation_readiness'])
    discovery=report.get('hail_discovery')
    if discovery:
        events={event['event_utc_date']:event for event in discovery['events']};checks=[]
        for retrieved in discovery.get('retrievals',[]):
            matching=[r for r in report['records'] if r['dataset']=='hail' and r.get('source')==retrieved.get('path') and r.get('output') and r['status']!='failed']
            try:
                if len(matching)!=1:raise ValueError('Exact event raster not successfully prepared')
                record=matching[0];check=mesh_ready(record,events[retrieved['event_utc_date']]);record['preparation_readiness']=check
            except Exception as exc:check={'owner':'data_prep','status':'needs_review','event_utc_date':retrieved['event_utc_date'],'reason':str(exc)}
            checks.append(check)
        status=discovery['status']
        if status=='local_report_dates_found':status='ready' if len(checks)==len(events) and all(c['status']=='ready' for c in checks) else 'needs_review'
        readiness['hail']={'owner':'data_prep','status':status,'events':checks,'local_report_files':discovery['files'],
            'interpretation':'No local reports is not proof of no hail. Event dates come exclusively from local report contents.'}
    report['hazard_readiness']=readiness
    return readiness


def hail_decision_request(discovery, readiness):
    """Return the decision the calling agent must surface for incomplete hail inputs."""
    if not discovery or readiness.get('status') in ('ready', 'no_local_hail_reports_in_aoi'):
        return None
    checks = {item['event_utc_date']: item for item in readiness.get('events', [])}
    retrievals = {item['event_utc_date']: item for item in discovery.get('retrievals', [])}
    missing = []
    for event in discovery['events']:
        date = event['event_utc_date']
        check = checks.get(date, {})
        if check.get('status') != 'ready':
            retrieval = retrievals.get(date, {})
            missing.append({'event_utc_date': date, 'mesh_window_end_utc': event['mesh_window_end_utc'],
                            'expected_filename': event['expected_filename'],
                            'reason': retrieval.get('reason') or check.get('reason') or 'Exact radar file was not verified'})
    return {
        'hazard': 'hail', 'status': 'user_decision_required',
        'verified_event_dates': sorted(date for date, check in checks.items() if check.get('status') == 'ready'),
        'unresolved_events': missing, 'report_issues': discovery['issues'],
        'discovery_status': discovery['status'],
        'question': 'Should I retry or supply the missing hail inputs, or continue with the available hazards and label hail incomplete?',
    }
