"""Create unit-annotated copies of verified prior AOI clips; never rescale pixels."""
import argparse
import copy
from datetime import datetime, timezone
import json
from pathlib import Path
import shutil
from uuid import uuid4
import geopandas as gpd
import rasterio
import numpy as np
if __package__:
    from .prepare import apply_depth_unit_metadata, load_aoi, write_json
else:
    from prepare import apply_depth_unit_metadata, load_aoi, write_json


def run(handoff_path, config_path, dataset):
    handoff_path,config_path=Path(handoff_path).resolve(),Path(config_path).resolve()
    old=json.loads(handoff_path.read_text());cfg=json.loads(config_path.read_text())
    spec=next(s for s in cfg['datasets'] if s['id']==dataset)
    data_root=(config_path.parent/cfg['input_root']).resolve()
    aoi=load_aoi(data_root/cfg['aoi'],cfg.get('aoi_layer'),cfg.get('aoi_field'),cfg.get('aoi_value'))
    previous_aoi=gpd.read_file(old['aoi']['output'])
    if cfg['crop_year']!=old['crop_year'] or not aoi.to_crs(5070).geometry.union_all().equals_exact(previous_aoi.to_crs(5070).geometry.union_all(),1e-6):
        raise ValueError('AOI/year mismatch: do not reuse these clips')
    expected={p.resolve() for p in data_root.glob(spec['pattern'])}
    records=[r for r in old['records'] if r['dataset']==dataset and r.get('output') and r['status']!='failed']
    if {Path(r['source']).resolve() for r in records}!=expected:
        raise ValueError('Prior clips do not match current input file set')
    root=Path(__file__).resolve().parents[2]/'outputs/multihazard'
    out=root/'01_data_prep'/(datetime.now(timezone.utc).strftime('%Y%m%dT%H%M%SZ')+'_'+uuid4().hex[:6])
    (out/dataset).mkdir(parents=True)
    previous_aoi.to_file(out/'aoi.gpkg',layer='aoi',driver='GPKG')
    report={'agent':'data_prep','status':'partial','crop_year':cfg['crop_year'],'config':cfg,
        'aoi':{**old['aoi'],'output':str(out/'aoi.gpkg')},'partial_selection':[dataset],
        'method':'Verified prior AOI clips copied; source grid/header checked; unit metadata only; no numerical conversion.',
        'parent_handoff':str(handoff_path),'records':[],'next_stage_authorized':False}
    for original in records:
        record=copy.deepcopy(original);source=Path(record['source']);cached=Path(record['output'])
        if source.stat().st_size!=record['file_bytes'] or source.stat().st_mtime>cached.stat().st_mtime:
            raise ValueError(f'Source changed since clipping: {source}')
        target=out/dataset/cached.name
        with rasterio.open(source) as src,rasterio.open(cached) as clip:
            if src.crs!=clip.crs or not np.allclose(src.res,clip.res):
                raise ValueError('Cached clip no longer matches native source grid')
        shutil.copy2(cached,target)
        # External mask files are required for sources without an internal mask.
        if Path(str(cached)+'.msk').exists():
            shutil.copy2(str(cached)+'.msk',str(target)+'.msk')
        apply_depth_unit_metadata(target,record,spec['depth_unit_metadata'])
        with rasterio.open(cached) as before,rasterio.open(target) as after:
            for _,window in before.block_windows(1):
                if not np.array_equal(before.read(1,window=window),after.read(1,window=window)) or not np.array_equal(before.read_masks(1,window=window),after.read_masks(1,window=window)):
                    raise ValueError('Unit annotation changed values or masks')
        record.update(output=str(target),status='needs_review',source_citation=spec['source_citation'],
                      reused_clip_source=str(cached))
        report['records'].append(record)
        print(source.name,'->',record['prepared_units'],flush=True)
    report['completed_at_utc']=datetime.now(timezone.utc).isoformat()
    write_json(out/'handoff.json',report)
    write_json(root/'latest_data_prep.json',{'status':'partial','handoff':str(out/'handoff.json')})
    print('Handoff:',out/'handoff.json',flush=True)


if __name__=='__main__':
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--handoff',required=True,type=Path)
    parser.add_argument('--dataset',default='flood_depth')
    parser.add_argument('--config',type=Path,default=Path(__file__).with_name('config.json'))
    args=parser.parse_args();run(args.handoff,args.config,args.dataset)
