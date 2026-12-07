from pathlib import Path
import json, sys, importlib, traceback

repo = Path.cwd()
base = repo / 'individual_project/Multihazard'
root = repo / 'individual_project/outputs/multihazard/small test'
sys.path[:0] = [str(repo), str(base/'vulnerability'), str(base/'risk'), str(base/'validation')]
def read(path): return json.loads(Path(path).read_text(encoding='utf-8'))
def save(name, data):
    p = root/name
    p.write_text(json.dumps(data, indent=2)+'\n', encoding='utf-8')
    return p
prep = read(root/'latest_data_prep.json')['handoff']
exposure = importlib.import_module('individual_project.Multihazard.exposure.run')
exposure.execute(prep, base/'exposure/config.json', output_root=root)
ex = read(root/'latest_exposure.json')['handoff']
v = read(base/'vulnerability/config.json')
v.update(flood_indicator_depth_handoff=prep, flood_indicator_soil_handoff=prep, flood_indicator_exposure_handoff=ex)
vpath = save('vulnerability_config.json', v)
vhand = {}
try:
    importlib.import_module('flood_indicator').execute(vpath, output_root=root)
    vhand['flood'] = read(root/'latest_vulnerability.json')['handoff']
except Exception as e:
    (root/'vulnerability_blocked.txt').write_text('Agent 3 flood indicator could not be calculated: '+str(e)+'\n'+traceback.format_exc(), encoding='utf-8')
    print('Agent 3 blocked:', e, flush=True)
r = read(base/'risk/config.json')
r.update(exposure_handoff=ex, county_boundaries=str(repo/'individual_project/Data/US_County_Boundaries.geojson'), quickstats_csv_folder=str(repo/'individual_project/Data/USDA_QuickStats'), vulnerability_handoffs={})
rpath = save('risk_config.json',r)
importlib.import_module('exposed_value').execute(rpath,output_root=root)
rhand = read(root/'latest_risk.json')['handoff']
val = read(base/'validation/config.json')
val.update(data_prep_config=str(root/'prep_config.json'),risk_config=str(rpath),risk_handoff=rhand,risk_run_id=Path(rhand).parent.name,soil_handoff=prep,vulnerability_handoffs=vhand)
valpath = save('validation_config.json',val)
importlib.import_module('individual_project.Multihazard.validation.run').execute(valpath,output_root=root)
