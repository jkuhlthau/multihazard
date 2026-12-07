"""Read-only source inventory and configuration/handoff reference audit."""
import csv
from datetime import datetime,timezone
import json
import os
from pathlib import Path
from uuid import uuid4
import zipfile


def norm(path):return os.path.normpath(str(path)).casefold()


def strings(value):
    if isinstance(value,dict):
        for v in value.values():yield from strings(v)
    elif isinstance(value,list):
        for v in value:yield from strings(v)
    elif isinstance(value,str):yield value


def run():
    folder=Path(__file__).resolve().parent;project=folder.parent;data=project/'Data';outputs=project/'outputs/multihazard'
    out=outputs/'data_usage_audit'/(datetime.now(timezone.utc).strftime('%Y%m%dT%H%M%SZ')+'_'+uuid4().hex[:6]);out.mkdir(parents=True)
    config=json.loads((folder/'data_prep/config.json').read_text())
    configured={}
    for spec in config['datasets']:
        for path in data.glob(spec['pattern']):configured.setdefault(norm(path),set()).add(spec['id'])
        for key in ['metadata','attribute_database']:
            if spec.get(key):
                path=(data/spec[key]) if key=='metadata' else (folder/'data_prep'/spec[key]).resolve()
                configured.setdefault(norm(path),set()).add(spec['id']+' supporting metadata/attributes')
    for path in data.glob(config['aoi']):configured.setdefault(norm(path),set()).add('aoi')
    for pattern in config['hail_reports']['patterns']:
        for path in data.glob(pattern):configured.setdefault(norm(path),set()).add('hail local-report discovery')
    seeds=[]
    for name in ['vulnerability','risk']:
        cfg=json.loads((folder/name/'config.json').read_text())
        for s in strings(cfg):
            if s.endswith('handoff.json'):seeds.append((folder/name/s).resolve())
    # Follow only explicit handoffs, not synthetic or unrelated latest pointers.
    active={};queue=list(seeds)
    while queue:
        path=queue.pop()
        if norm(path) in active or not path.is_file():continue
        h=json.loads(path.read_text());active[norm(path)]=(path,h)
        for s in strings(h):
            if s.endswith('handoff.json') and os.path.isabs(s):queue.append(Path(s))
    def references(handoffs):
        result={}
        for path,h in handoffs:
            for s in strings(h):
                if os.path.isabs(s) and norm(s).startswith(norm(data)+os.sep):
                    result.setdefault(norm(s),set()).add(str(path))
        return result
    current=references(active.values())
    old=[]
    for stage in ['01_data_prep','02_exposure','03_vulnerability','04_risk']:
        for path in (outputs/stage).glob('*/handoff.json'):
            if norm(path) not in active:
                try:old.append((path,json.loads(path.read_text())))
                except (OSError,ValueError):pass
    historical=references(old)
    rows=[]
    for base,dirs,names in os.walk(data):
        for name in names:
            path=Path(base)/name;n=norm(path)
            containers=[norm(parent) for parent in path.parents if parent.suffix.lower()=='.gdb']
            cfg=set(configured.get(n,set()));cur=set(current.get(n,set()));hist=set(historical.get(n,set()))
            for key in containers:
                cfg.update(configured.get(key,set()));cur.update(current.get(key,set()));hist.update(historical.get(key,set()))
            rows.append({'path':str(path),'relative_path':str(path.relative_to(data)),'family':path.relative_to(data).parts[0],
                'bytes':path.stat().st_size,'configured_roles':'; '.join(sorted(cfg)),
                'support_file_note':'Dataset companion/metadata or overview: may be required or read automatically; lack of an explicit path reference is not evidence it is unused.' if path.suffix.lower() in ['.ovr','.aux','.xml','.prj','.shx','.dbf','.cpg','.sbn','.sbx','.htm','.txt','.json'] or containers else '',
                'referenced_in_selected_handoff_lineage':bool(cur),'referenced_in_other_real_runs':bool(hist),
                'reference_note':'Reference is provenance, not proof of quantitative use; see dataset_summary.csv.',
                'selected_handoff_evidence':'; '.join(sorted(cur)),'other_handoff_evidence':'; '.join(sorted(hist))})
    judgments={
        'AreaofInterest':('CURRENT','AOI boundary','The supplied rectangle is the active AOI; not all Boone County.'),
        '2025_10m_cdls':('CURRENT','2025 crop types and crop acreage','Original crop raster and classification XML; prepared AOI crop polygons feed later agents.'),
        '2025_USDM':('CURRENT','Weekly drought exposure','52 weekly releases; current drought vulnerability uses USDM, not SPEI. Keep all category layers and shapefile companions.'),
        'gNATSGO_10_01_2026':('CURRENT','Soil geometry and drainage/water-storage attributes','muraster_30m.tif plus VAT and matching .gpkg are used. Other regional rasters in this package are not selected by the current pattern.'),
        'gnatsgo_rasters_30m_US_2027':('EARLIER ALTERNATIVE','Older soil raster/VAT package','Previously inspected; current configurations use gNATSGO_10_01_2026 instead. Do not assume the two packages are identical.'),
        'DRAFT_DFIRM_Depth_01pct.tif':('CURRENT BUT NOT READY','Modeled flood-depth scenario','Used for the saved provisional flood vulnerability report. New Agent 1 readiness still requires exact-source encoding/background evidence.'),
        'Flood Depth 2025':('CONFIGURED ALTERNATIVE','JP2 modeled flood depths','Still matched by Agent 1, but not selected by current flood vulnerability config. Raw-value conversion is unresolved; depth_units.json and sidecars support interpretation.'),
        'IAFloodLayer':('EXPOSURE ONLY','FEMA SFHA polygon exposure','S_FLD_HAZ_AR from NFHL_19_20260927.gdb feeds Agent 2. Current Agent 4 uses Agent 3 depth/drainage vulnerability, not these SFHA acres.'),
        'IAID36_N50_W100_RP100_depth.tif':('NOT SELECTED','Alternative 90m flood-depth raster','Not in current preparation/vulnerability configs; earlier alternative, not current flood input.'),
        'ncdd-202506-grd-scaled.nc':('CURRENT','June 2025 maximum daily air temperature','Used with July and August files. Current heat definition uses tmax only; tmin/tavg/prcp are retained by Agent 1.'),
        'ncdd-202507-grd-scaled.nc':('CURRENT','July 2025 maximum daily air temperature','Used for supplied June-August heat analysis; not a full-year heat dataset.'),
        'ncdd-202508-grd-scaled.nc':('CURRENT','August 2025 maximum daily air temperature','No qualifying >95F crop overlap in current supplied grid data.'),
        'StormsInIA2025.csv':('EARLIER SCREENING INPUT','Legacy local storm reports','No longer selected by the production configuration. Older saved handoffs may cite it; current screening uses StormEvents_details.'),
        'NCLIMGRID_DAILY-speih-90d.tif':('CONFIGURED, NOT USED BY CURRENT HAZARD MODEL','Alternative drought index','Prepared/inspected but no current exposure/vulnerability implementation consumes it. Older Insurance code references it separately.'),
        'US_County_Boundaries.geojson':('CURRENT','County/state assignment for valuation','Source of prepared county boundaries used by Agent 4; vintage unverified.'),
        'StormEvents_details-ftp_v1.0_d2025_c20261119.csv':('CURRENT SCREENING INPUT','NCEI Storm Events hail-event dates','Agent 1 uses EVENT_TYPE=Hail, BEGIN_LAT/BEGIN_LON and local start/end times converted using CZ_TIMEZONE. Source CSV rows and EVENT_ID are preserved.')}
    summary=[]
    for family in sorted({r['family'] for r in rows}):
        members=[r for r in rows if r['family']==family]
        status,purpose,note=judgments.get(family,('REVIEW','Unclassified local data','No curated dataset-family determination yet.'))
        if family.startswith('MRMS_MESH_'):
            status,purpose,note=('NOT ELIGIBLE FOR CURRENT AOI','Previously downloaded MESH hail swath',
                'Files exist and were inspected in earlier runs. Agent 1 found no local report dates inside the current AOI, so these are not current eligible hail inputs. Relevance to another AOI requires matching local reports and embedded time/product checks.')
        summary.append({'dataset_or_family':family,'status':status,'purpose':purpose,'path':str(data/family),
            'file_count':len(members),'size_gb':sum(r['bytes'] for r in members)/1e9,
            'configured_files':sum(bool(r['configured_roles']) for r in members),
            'files_with_selected_lineage_references':sum(r['referenced_in_selected_handoff_lineage'] for r in members),'notes':note})
    for name,table in [('dataset_summary.csv',summary),('file_inventory.csv',rows)]:
        with (out/name).open('w',newline='',encoding='utf-8') as stream:
            writer=csv.DictWriter(stream,fieldnames=list(table[0]));writer.writeheader();writer.writerows(table)
    archive=project/'Data.zip';archive_info={'path':str(archive),'exists':archive.exists(),'status':'Archive, not read by current MultiHazard runtime; not verified as duplicate.'}
    if archive.exists():
        archive_info['bytes']=archive.stat().st_size
        try:
            with zipfile.ZipFile(archive) as z:archive_info['entries']=len(z.infolist())
        except (OSError,zipfile.BadZipFile) as exc:archive_info['inspection_status']=type(exc).__name__
    missing=[str(path) for path in seeds if not path.is_file()]
    report={'scope':'Current MultiHazard configs and explicitly selected saved-run lineage, versus other real MultiHazard runs. Synthetic examples excluded.',
        'created_at_utc':datetime.now(timezone.utc).isoformat(),'data_root':str(data),'file_count':len(rows),'family_count':len(summary),
        'total_bytes':sum(r['bytes'] for r in rows),'selected_handoffs':[str(p) for p,h in active.values()],
        'other_handoffs_inspected':len(old),'missing_configured_handoffs':missing,'archive':archive_info,
        'configured_primary_match_counts':{spec['id']:len(list(data.glob(spec['pattern']))) for spec in config['datasets']},
        'economic_inputs':'NASS yield/price data are not present as downloaded source datasets in this Data inventory; live API availability was not checked by this filesystem audit.',
        'important':['Configured does not mean used in a quantitative calculation.','Referenced by a handoff does not prove a hazard was computed.',
            'Older selected Agent 3 handoffs predate the new Agent 1 readiness contract. New runs must regenerate Agent 1 readiness; old reports remain historical/provisional.',
            'No files deleted, moved, normalized or hashed for duplicate detection. Companions and metadata must not be discarded based on lack of direct code references.'],
        'configs':[str(folder/stage/'config.json') for stage in ['data_prep','exposure','vulnerability','risk']]}
    (out/'audit.json').write_text(json.dumps(report,indent=2)+'\n')
    text=['DATASET USAGE AUDIT','',report['scope'],'',f'{len(summary)} dataset families; {len(rows)} files; {report["total_bytes"]/1e9:.2f} GB.','']
    for r in summary:text.extend([r['dataset_or_family']+' — '+r['status'],r['purpose'],r['path'],r['notes'],''])
    text.extend(['ARCHIVE: '+str(archive),archive_info['status'],'','Important:',*report['important']])
    (out/'summary.txt').write_text('\n'.join(text)+'\n',encoding='utf-8')
    print('Audit:',out);print('Families:',len(summary),'Files:',len(rows),'GB:',round(report['total_bytes']/1e9,2))
    return out


if __name__=='__main__':run()
