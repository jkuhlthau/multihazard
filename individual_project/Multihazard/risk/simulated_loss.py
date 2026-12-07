"""Opt-in simulated loss from Agent 3 fractions and existing Agent 4 valuations."""
import csv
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

LABEL = 'SIMULATED - SYNTHETIC CURVES - NOT FOR INSURANCE RECOMMENDATIONS'
LOSS_REPORT_FIELDS = {
    'crop ID': 'crop_code',
    'crop': 'crop_name',
    'hazard': 'hazard',
    'exposure acre': 'exposed_acres',
    'exposure percent': 'pct_crop_type_exposed',
    'hazard intensity': 'reported_threshold',
    'vulnerability factor': 'damage_fraction',
    'vulnerability curve estimated crop loss': 'curve_estimated_crop_loss_acres',
    'estimated dollars loss': 'simulated_economic_loss_usd',
}


def sha(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def key(row):
    return (int(row['crop_code']), int(row['crop_year']), row['hazard'],
            row.get('period', row.get('event_or_scenario')),
            row.get('threshold', row.get('intensity_band_or_threshold')))


def loss_result(vulnerability, valuation, details):
    """Do not value partial benchmark coverage or assume spatial independence."""
    fraction = vulnerability['area_weighted_damage_fraction']
    acres = vulnerability['exposed_acres']
    value = valuation.get('exposed_crop_value_usd')
    value = float(value) if value not in (None, '') else None
    reason = None
    if fraction is None or acres is None:
        reason = 'Missing hazard intensity, response, or exposure; unknown is not zero'
    elif not math.isfinite(float(fraction)) or not 0 <= float(fraction) <= 1:
        raise ValueError('Invalid damage fraction')
    elif value is None or float(valuation.get('unvalued_acres') or 0) > 1e-7:
        reason = 'Complete compatible economic benchmarks unavailable'
    else:
        if not math.isfinite(value) or value < 0:
            raise ValueError('Invalid exposed crop value')
        if abs(float(valuation['exposed_acres']) - acres) > 1e-7:
            raise ValueError('Valuation acreage differs from vulnerability exposure')
        parts = json.loads(valuation.get('geographic_benchmarks_json') or '[]')
        values = {p.get('value_per_acre') for p in parts}
        damages = {d['damage_fraction'] for d in details if d.get('status') == 'evaluated'}
        if len(values) > 1 and len(damages) > 1:
            reason = 'Variable damage and geographic crop values require spatial stratum valuation'
    return {'simulated_economic_loss_usd': value * fraction if reason is None else None,
            'curve_estimated_crop_loss_acres': float(acres) * float(fraction) if acres is not None and fraction is not None else None,
            'assessment_status': 'simulated' if reason is None else 'simulated_unavailable',
            'reason': reason, 'exposed_crop_value_usd': value,
            'damage_fraction': fraction}


def report_rows_for_exposure(parent, bands, valuation, acres_factor):
    columns = (*LOSS_REPORT_FIELDS.values(), 'crop_year', 'period', 'threshold')
    row = {column: parent.get(column) for column in columns}
    if not bands:
        return [row]
    parts = json.loads(valuation.get('geographic_benchmarks_json') or '[]')
    value = parent['exposed_crop_value_usd']
    acres = parent['exposed_acres']
    rate = (value / acres if value is not None and acres > 0
            and float(valuation.get('unvalued_acres') or 0) <= 1e-7
            and len({part.get('value_per_acre') for part in parts}) == 1 else None)
    crop_acres = parent['crop_area_m2'] / acres_factor
    records = []
    for band, strata in bands:
        area = math.fsum(s['area_m2'] for s in strata)
        band_acres = area / acres_factor
        damage = (math.fsum(s['area_m2'] * s['damage_fraction'] for s in strata) / area
                  if all(s.get('damage_fraction') is not None for s in strata) else None)
        crop_loss = band_acres * damage if damage is not None else None
        records.append(dict(row, reported_threshold=f'{band} ft', exposed_acres=band_acres,
                            pct_crop_type_exposed=100 * band_acres / crop_acres,
                            damage_fraction=damage, curve_estimated_crop_loss_acres=crop_loss,
                            simulated_economic_loss_usd=crop_loss * rate if crop_loss is not None and rate is not None else None))
    remainder = acres - math.fsum(r['exposed_acres'] for r in records)
    if remainder < -1e-6:
        raise ValueError('Flood-depth bands exceed the parent exposure acreage')
    if remainder > 1e-6:
        records.append(dict(row, reported_threshold='Depth band unavailable', exposed_acres=remainder,
                            pct_crop_type_exposed=100 * remainder / crop_acres, damage_fraction=None,
                            curve_estimated_crop_loss_acres=None, simulated_economic_loss_usd=None))
    return records


def execute(config_path, output_root=None):
    config_path = Path(config_path).resolve()
    cfg = json.loads(config_path.read_text())
    include_zero_exposure = cfg.get('include_zero_exposure') is True
    if cfg.get('vulnerability_mode') != 'synthetic':
        raise ValueError('Simulated loss requires vulnerability_mode=synthetic')
    resolve = lambda p: (config_path.parent / p).resolve()
    vp, bp = resolve(cfg['vulnerability_handoff']), resolve(cfg['exposed_value_handoff'])
    v, b = json.loads(vp.read_text()), json.loads(bp.read_text())
    if v.get('agent') != 'vulnerability' or v.get('synthetic_data') is not True or v.get('vulnerability_mode') != 'synthetic':
        raise ValueError('Explicit synthetic Agent 3 damage handoff required')
    if b.get('agent') != 'risk' or b.get('report') != 'exposed_crop_value' or b.get('valuation_basis') != 'exposure':
        raise ValueError('Agent 4 exposure-basis crop valuation required')
    ep = Path(v['input_handoff']).resolve()
    if ep != Path(b['exposure_handoff']).resolve() or sha(ep) != v['input_handoff_sha256'] or sha(ep) != b['exposure_handoff_sha256']:
        raise ValueError('Different or altered Agent 2 lineage')
    if v['aoi'] != b['aoi']:
        raise ValueError('AOI differs between handoffs')
    with (bp.parent / 'exposed_crop_value_audit.csv').open(encoding='utf-8-sig') as stream:
        benchmarks = list(csv.DictReader(stream))
    values = {key(r): r for r in benchmarks}
    if len(values) != len(benchmarks) or set(values) != {key(r) for r in v['vulnerability_rows']}:
        raise ValueError('Valuation and vulnerability row coverage differs or has duplicate keys')
    details_path = vp.parent / 'intensity_assessments.json'
    details = json.loads(details_path.read_text())
    rows = []
    cutoffs = v.get('config', {}).get('flood_damage_depth_cutoffs_ft')
    groups = flood_depth_groups(details, cutoffs) if cutoffs is not None else {}
    acres_factor = json.loads(ep.read_text()).get('m2_per_acre', 4046.8564224)
    report_rows = []
    for r in v['vulnerability_rows']:
        strata = [d for d in details if key(d) == key(r)]
        result = loss_result(r, values[key(r)], strata)
        threshold = r.get('threshold')
        if r['hazard'] == 'flood_depth' and threshold == 'Depth >0 m':
            threshold = 'Depth >0 ft'  # Equivalent cutoff for a historical exposure row.
        rows.append({**r, 'pct_crop_type_exposed':r.get('pct_crop_type_exposed',r.get('exposed_pct')),
                     'reported_threshold':threshold,
                     **result, 'synthetic_data': True, 'data_label': LABEL,
                     'insurance_recommendations_allowed': False,
                     'intensity_strata_json': json.dumps(strata, allow_nan=False),
                     'loss_units': 'USD', 'damage_fraction_units': 'dimensionless'})
        report_rows.extend(report_rows_for_exposure(rows[-1], groups.get(key(r)), values[key(r)], acres_factor))
    root = Path(output_root) if output_root else Path(__file__).resolve().parents[2] / 'outputs/multihazard'
    out = root / '04_risk' / (datetime.now(timezone.utc).strftime('%Y%m%dT%H%M%SZ') + '_' + uuid4().hex[:6])
    out.mkdir(parents=True)
    visible_rows = [row for row in report_rows if include_zero_exposure or row.get('exposed_acres') != 0]
    with (out / 'simulated_loss.csv').open('w', newline='', encoding='utf-8') as stream:
        writer = csv.writer(stream)
        writer.writerow(LOSS_REPORT_FIELDS)
        writer.writerows([row.get(field) for field in LOSS_REPORT_FIELDS.values()] for row in visible_rows)
    report = {'agent': 'risk', 'report': 'simulated_loss', 'synthetic_data': True,
              'assessment_status': 'simulated', 'data_label': LABEL,
              'insurance_recommendations_allowed': False, 'aoi': v['aoi'],
              'vulnerability_handoff': str(vp), 'vulnerability_handoff_sha256': sha(vp),
              'intensity_assessments_sha256': sha(details_path),
              'exposed_value_handoff': str(bp), 'exposed_value_handoff_sha256': sha(bp),
              'valuation_audit_sha256': sha(bp.parent / 'exposed_crop_value_audit.csv'),
              'loss_csv_sha256':sha(out/'simulated_loss.csv'),
              'loss_csv_area_units':'acres',
              'loss_csv_fields':LOSS_REPORT_FIELDS,
              'loss_csv_definitions': {
                  'exposure percent':'Exposed acres divided by all mapped acres of the same crop, multiplied by 100.',
                  'hazard intensity':'Agent 3 flood-depth band in feet when available, otherwise the exposure threshold.',
                  'vulnerability factor':'Area-weighted synthetic damage fraction on a 0–1 scale.',
                  'vulnerability curve estimated crop loss':'Exposed acres times vulnerability factor, expressed in acre-equivalents.',
                  'estimated dollars loss':'Simulated exposed crop value times vulnerability factor, in USD. Unavailable benchmarks leave this field blank.'
              },
              'exposure_handoff': str(ep), 'exposure_handoff_sha256': sha(ep),
              'loss_rows': rows, 'loss_report_rows': report_rows, 'flood_depth_cutoffs_ft': cutoffs,
              'include_zero_exposure': include_zero_exposure,
              'combined_multihazard_loss_usd': None, 'next_agent_started': False,
              'upstream_hazard_statuses':v['upstream_hazard_statuses'],
              'limitations': [LABEL, 'D = S^2 is an engineering test, not crop science.',
                  'No insurance recommendations, premiums or coverage decisions may use these results.',
                  'No annual expected loss: event probabilities are not supplied.',
                  'Do not sum overlapping hazards, repeated periods, or nested drought thresholds.',
                  'Loss requires full damage and benchmark coverage. Variable damage across variable geographic values needs spatial allocation.']}
    (out / 'handoff.json').write_text(json.dumps(report, indent=2, allow_nan=False) + '\n')
    (out / 'summary.txt').write_text(LABEL + '\nCalculated rows: ' + str(sum(r['simulated_economic_loss_usd'] is not None for r in visible_rows)) +
                                   '\nCrop loss is in acre-equivalents. Dollar loss is in USD. Unknown inputs retain blank losses.\n',
                                   encoding='utf-8')
    print('Simulated loss:', out / 'handoff.json')
    return out
