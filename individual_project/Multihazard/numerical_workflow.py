"""Enrich an explicit completed value handoff, audit it, and generate final results.

Reuses saved exposure/value rows. Never retrieves data or launches spatial stages.
"""
import argparse
from collections import Counter
import csv
from datetime import datetime, timezone
import hashlib
import json
from pathlib import Path
from uuid import uuid4

if __package__:
    from .vulnerability.reference import DEFAULT_REFERENCE, OUTPUT_FIELDS, evaluate, read_reference
    from .risk.numerical_loss import potential_loss
else:
    from vulnerability.reference import DEFAULT_REFERENCE, OUTPUT_FIELDS, evaluate, read_reference
    from risk.numerical_loss import potential_loss

BASE = Path(__file__).resolve().parent
DEFAULT_ROOT = BASE.parent / 'outputs/multihazard'


def sha(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def load(path):
    return json.loads(Path(path).read_text(encoding='utf-8-sig'))


def save(path, data):
    Path(path).write_text(json.dumps(data, indent=2, allow_nan=False) + '\n', encoding='utf-8')


def read_csv(path):
    with Path(path).open(encoding='utf-8-sig', newline='') as stream:
        reader = csv.DictReader(stream)
        return list(reader.fieldnames or []), list(reader)


def write_csv(path, fields, rows):
    with Path(path).open('x', encoding='utf-8', newline='') as stream:
        writer = csv.DictWriter(stream, fields)
        writer.writeheader()
        writer.writerows(rows)


def source_table(handoff):
    handoff = Path(handoff).resolve()
    h = load(handoff)
    if h.get('agent') != 'risk' or h.get('example_only') or h.get('synthetic_data'):
        raise ValueError('Select a real Agent 4 exposed crop value handoff')
    if h.get('assessment') == 'exposed_crop_value_by_intensity':
        table = Path(h['table'])
        if sha(table) != h['table_sha256']:
            raise ValueError('Intensity valuation table hash mismatch')
        parent = Path(h['intensity_handoff'])
        if sha(parent) != h['intensity_sha256']:
            raise ValueError('Intensity handoff hash mismatch')
        ih = load(parent)
        if sha(ih['table']) != ih['table_sha256']:
            raise ValueError('Intensity source table hash mismatch')
        if sha(ih['exposure_handoff']) != ih['exposure_sha256']:
            raise ValueError('Exposure handoff hash mismatch')
        risk = load(h['benchmark_run_handoff'])
        if sha(risk['exposure_handoff']) != risk['exposure_handoff_sha256']:
            raise ValueError('Benchmark exposure hash mismatch')
        if Path(risk['exposure_handoff']).resolve() != Path(ih['exposure_handoff']).resolve():
            raise ValueError('Valuation and intensity exposure lineage mismatch')
        for path, digest in h['benchmark_sources'].items():
            if sha(path) != digest:
                raise ValueError('Saved benchmark hash mismatch')
        for item in ih.get('source_tables', {}).values():
            if sha(item['handoff']) != item['sha256'] or sha(item['table']) != item['table_sha256']:
                raise ValueError('Intensity source hash mismatch')
        exposure = Path(ih['exposure_handoff'])
    elif h.get('report') == 'exposed_crop_value':
        exposure = Path(h['exposure_handoff'])
        if sha(exposure) != h['exposure_handoff_sha256']:
            raise ValueError('Exposure handoff hash mismatch')
        table = handoff.parent / 'exposed_crop_value_audit.csv'
    else:
        raise ValueError('Unsupported value handoff; simulated reports are excluded')
    fields, rows = read_csv(table)
    if not {'crop_code', 'hazard', 'exposed_crop_value_usd', 'valuation_status'}.issubset(fields):
        raise ValueError('Value table is missing required columns')
    if set(fields) & set(OUTPUT_FIELDS + ['potential_economic_loss_usd', 'loss_status']):
        raise ValueError('Select the original exposed value table, not an enriched table')
    return h, table, exposure, fields, rows


def execute(handoff, reference=DEFAULT_REFERENCE, output_root=None):
    handoff, reference = Path(handoff).resolve(), Path(reference).resolve()
    h, table, exposure, fields, rows = source_table(handoff)
    parameters = read_reference(reference)
    run = datetime.now(timezone.utc).strftime('%Y%m%dT%H%M%SZ') + '_numerical_' + uuid4().hex[:6]
    root = Path(output_root).resolve() if output_root else DEFAULT_ROOT
    folders = {stage: root / stage / run for stage in
               ['03_vulnerability', '04_risk', '05_validation', '06_final_results']}
    for folder in folders.values():
        folder.mkdir(parents=True, exist_ok=False)
    # Freeze the editable user reference so historical audits remain reproducible.
    snapshot = folders['03_vulnerability'] / 'vulnerability_reference.csv'
    snapshot.write_bytes(reference.read_bytes())
    enriched = [{**r, **evaluate(r, parameters)} for r in rows]
    vf = fields + OUTPUT_FIELDS
    vt = folders['03_vulnerability'] / 'numerical_vulnerability.csv'
    write_csv(vt, vf, enriched)
    common = {'source_handoff': str(handoff), 'source_handoff_sha256': sha(handoff),
              'source_table': str(table), 'source_table_sha256': sha(table),
              'exposure_handoff': str(exposure), 'exposure_sha256': sha(exposure),
              'reference_original': str(reference), 'reference_snapshot': str(snapshot),
              'reference_sha256': sha(snapshot), 'created_at_utc': datetime.now(timezone.utc).isoformat(),
              'assessment': 'user_provided_numerical_vulnerability', 'run_id': run,
              'row_count': len(rows), 'aoi': h.get('aoi', load(exposure).get('aoi')),
              'tool_sha256': {str(p): sha(p) for p in [Path(__file__), BASE/'vulnerability/reference.py', BASE/'risk/numerical_loss.py', BASE/'validation/numerical.py']},
              'limitations': ['No aggregate of repeated dates, nested thresholds or overlapping hazards.',
                              'Coverage qualifiers and original valuation fields are retained.',
                              'Internal parameter/arithmetic audit is not independent GIS or scientific validation.']}
    vh = folders['03_vulnerability'] / 'handoff.json'
    save(vh, {**common, 'agent': 'vulnerability', 'table': str(vt), 'table_sha256': sha(vt),
              'status_counts': dict(Counter(r['vulnerability_status'] for r in enriched))})
    valued = [{**r, **potential_loss(r)} for r in enriched]
    rf = vf + ['potential_economic_loss_usd', 'loss_status']
    rt = folders['04_risk'] / 'potential_economic_loss.csv'
    write_csv(rt, rf, valued)
    rh = folders['04_risk'] / 'handoff.json'
    save(rh, {**common, 'agent': 'risk', 'report': 'potential_economic_loss',
              'vulnerability_handoff': str(vh), 'vulnerability_sha256': sha(vh),
              'table': str(rt), 'table_sha256': sha(rt),
              'status_counts': dict(Counter(r['loss_status'] for r in valued))})
    if __package__:
        from .validation.numerical import validate
    else:
        from validation.numerical import validate
    validation = validate(rh, folders['05_validation'])
    final = folders['06_final_results']
    ft = final / 'final_results.csv'
    if validation['status'] == 'FAIL':
        raise ValueError('Numerical validation failed; see ' + str(folders['05_validation']))
    # This response is county/year based, not a fraction to repeat on weekly rows.
    if __package__:
        from .vulnerability.drought_yield_loss import execute as drought_yield
        from .risk.drought_loss import baseline_values, potential_loss as drought_loss
        from .validation.drought_yield import validate as drought_validate
    else:
        from vulnerability.drought_yield_loss import execute as drought_yield
        from risk.drought_loss import baseline_values, potential_loss as drought_loss
        from validation.drought_yield import validate as drought_validate
    drought_handoff = drought_yield(exposure, output=folders['03_vulnerability'])
    drought = load(drought_handoff)
    baselines = baseline_values(rows, drought['rows'], table)
    drought_risk = [{**r, **drought_loss(r, baselines[str(r['crop_code'])])} for r in drought['rows']]
    drought_risk_table = folders['04_risk'] / 'drought_county_year_risk.csv'
    write_csv(drought_risk_table, list(drought_risk[0]), drought_risk)
    drought_risk_handoff = folders['04_risk'] / 'drought_county_year_risk.handoff.json'
    save(drought_risk_handoff, {'agent': 'risk', 'assessment': 'county_year_drought_loss',
        'vulnerability_handoff': str(drought_handoff), 'vulnerability_sha256': sha(drought_handoff),
        'valuation_source_table': str(table), 'valuation_source_sha256': sha(table),
        'table': str(drought_risk_table), 'table_sha256': sha(drought_risk_table), 'rows': drought_risk,
        'loss_value_basis': 'baseline countywide crop value; county-year fraction applied once'})
    drought_validation = drought_validate(drought_handoff, folders['05_validation'], drought_risk)
    if drought_validation['status'] == 'FAIL':
        raise ValueError('Drought county-year validation failed; final handoff withheld')
    drought_final = final / 'drought_county_year_results.csv'
    write_csv(drought_final, list(drought_risk[0]), drought_risk)
    if __package__:
        from .vulnerability.hail_yield_loss import execute as hail_yield
        from .risk.hail_loss import potential_loss as hail_loss
        from .validation.hail_yield import validate as hail_validate
    else:
        from vulnerability.hail_yield_loss import execute as hail_yield
        from risk.hail_loss import potential_loss as hail_loss
        from validation.hail_yield import validate as hail_validate
    hail_handoff = hail_yield(exposure, output=folders['03_vulnerability'])
    hail = load(hail_handoff)
    hail_baselines = baseline_values(rows, hail['rows'], table)
    hail_risk = [{**r, **hail_loss(r, hail_baselines[str(r['crop_code'])])} for r in hail['rows']]
    hail_size_risk = [{**r, **hail_loss(r, hail_baselines[str(r['crop_code'])])} for r in hail['size_rows']]
    hail_size_risk_table = folders['04_risk'] / 'hail_risk_by_size.csv'
    write_csv(hail_size_risk_table, list(hail_size_risk[0]), hail_size_risk)
    hail_risk_table = folders['04_risk'] / 'hail_county_year_risk.csv'
    write_csv(hail_risk_table, list(hail_risk[0]), hail_risk)
    hail_risk_handoff = folders['04_risk'] / 'hail_county_year_risk.handoff.json'
    save(hail_risk_handoff, {'agent': 'risk', 'assessment': 'county_year_hail_loss',
        'vulnerability_handoff': str(hail_handoff), 'vulnerability_sha256': sha(hail_handoff),
        'valuation_source_table': str(table), 'valuation_source_sha256': sha(table),
        'table': str(hail_risk_table), 'table_sha256': sha(hail_risk_table), 'rows': hail_risk,
        'size_table': str(hail_size_risk_table), 'size_table_sha256': sha(hail_size_risk_table), 'size_rows': hail_size_risk,
        'loss_value_basis': 'baseline countywide crop value; county-year fraction applied once'})
    hail_validation = hail_validate(hail_handoff, folders['05_validation'], hail_risk, hail_size_risk)
    if hail_validation['status'] == 'FAIL':
        raise ValueError('Hail county-year validation failed; final handoff withheld')
    hail_final = final / 'hail_county_year_results.csv'
    write_csv(hail_final, list(hail_risk[0]), hail_risk)
    hail_size_final = final / 'hail_results_by_size.csv'
    write_csv(hail_size_final, list(hail_size_risk[0]), hail_size_risk)
    # Append annual hail rows, rather than misapplying an annual fraction to each
    # MESH footprint. Original source records/values remain in their original order.
    final_rows = [{**r, 'row_type': r.get('row_type', 'detail')} for r in valued] + hail_risk + hail_size_risk
    final_fields = list(dict.fromkeys(rf + [k for r in final_rows for k in r]))
    write_csv(ft, final_fields, final_rows)
    save(final / 'handoff.json', {**common, 'agent': 'final_results',
         'risk_handoff': str(rh), 'risk_sha256': sha(rh),
         'validation_handoff': str(folders['05_validation'] / 'handoff.json'),
         'validation_sha256': sha(folders['05_validation'] / 'handoff.json'),
         'validation_status': validation['status'], 'table': str(ft), 'table_sha256': sha(ft),
         'final_row_count': len(final_rows), 'annual_hail_row_type': 'county_year_hail',
         'county_year_hail': {'table': str(hail_final), 'table_sha256': sha(hail_final),
            'size_table': str(hail_size_final), 'size_table_sha256': sha(hail_size_final),
            'size_row_type': 'county_year_hail_size', 'size_aggregation': 'nonadditive size-only diagnostics; do not sum with annual totals',
            'risk_handoff': str(hail_risk_handoff), 'risk_sha256': sha(hail_risk_handoff),
            'validation': str(folders['05_validation']/'hail_yield_validation.json'),
            'validation_sha256': sha(folders['05_validation']/'hail_yield_validation.json'),
            'status': hail_validation['status']},
         'county_year_drought': {'table': str(drought_final), 'table_sha256': sha(drought_final),
            'risk_handoff': str(drought_risk_handoff), 'risk_sha256': sha(drought_risk_handoff),
            'validation': str(folders['05_validation']/'drought_yield_validation.json'),
            'validation_sha256': sha(folders['05_validation']/'drought_yield_validation.json'),
            'status': drought_validation['status']}})
    (final / 'summary.txt').write_text(
        'Numerical vulnerability preparation: ' + validation['status'] + '\n'
        + str(len(rows)) + ' original valuation rows preserved.\n'
        + json.dumps(dict(Counter(r['vulnerability_status'] for r in enriched))) + '\n'
        + json.dumps(dict(Counter(r['loss_status'] for r in valued))) + '\n'
        + 'Blank loss means unavailable, never zero. No combined loss total.\n'
        + 'Original results and production latest pointers preserved.\n', encoding='utf-8')
    with (final / 'summary.txt').open('a', encoding='utf-8') as stream:
        stream.write('County-year drought results: drought_county_year_results.csv\n'
                     + json.dumps(drought['status_counts']) + '\n'
                     + 'Annual drought fractions are separate from weekly exposure rows; no double weighting.\n')
        stream.write('County-year hail results: hail_county_year_results.csv; also appended to final_results.csv with row_type=county_year_hail.\n'
                     + json.dumps(hail['status_counts']) + '\n'
                     + 'Hail loss/gain are county-year effects on baseline county crop value, not per-MESH-acre losses.\n')
        stream.write('Hail size breakdown: hail_results_by_size.csv; also in final_results.csv as row_type=county_year_hail_size.\n'
                     + 'Size-only fractions and dollars are nonadditive diagnostics; only log contributions add.\n')
    print('Final results:', ft)
    print('Validation:', validation['status'])
    return final


def automatic(handoff, config=None, output_root=None):
    config = config or {}
    if config.get('numerical_vulnerability_enabled', True):
        return execute(handoff, config.get('vulnerability_reference_file') or DEFAULT_REFERENCE, output_root)


def assess_exposure(handoff, reference=DEFAULT_REFERENCE, output_root=None):
    """Agent 3 entry point before valuation; preserve explicit Agent 2 rows."""
    handoff, reference = Path(handoff).resolve(), Path(reference).resolve()
    h = load(handoff)
    if h.get('agent') != 'exposure':
        raise ValueError('Explicit Agent 2 handoff required')
    rows = h['exposure_rows']
    parameters = read_reference(reference)
    out = (Path(output_root) if output_root else DEFAULT_ROOT) / '03_vulnerability' / (
        datetime.now(timezone.utc).strftime('%Y%m%dT%H%M%SZ') + '_reference_' + uuid4().hex[:6])
    out.mkdir(parents=True, exist_ok=False)
    snapshot = out / 'vulnerability_reference.csv'
    snapshot.write_bytes(reference.read_bytes())
    results = [{**r, **evaluate(r, parameters)} for r in rows]
    # Preserve square-meter calculations in JSON only; report acreage in CSV.
    fields = list(dict.fromkeys(k for r in results for k in r if not k.endswith('_m2')))
    table = out / 'numerical_vulnerability.csv'
    write_csv(table, fields, [{k: r.get(k, '') for k in fields} for r in results])
    if __package__:
        from .vulnerability.drought_yield_loss import execute as drought_yield
    else:
        from vulnerability.drought_yield_loss import execute as drought_yield
    drought_handoff = drought_yield(handoff, output=out)
    if __package__:
        from .vulnerability.hail_yield_loss import execute as hail_yield
    else:
        from vulnerability.hail_yield_loss import execute as hail_yield
    hail_handoff = hail_yield(handoff, output=out)
    save(out / 'handoff.json', {'agent': 'vulnerability', 'assessment': 'user_provided_numerical_vulnerability',
         'input_handoff': str(handoff), 'input_handoff_sha256': sha(handoff),
         'aoi': h['aoi'], 'reference_snapshot': str(snapshot), 'reference_sha256': sha(snapshot),
         'table': str(table), 'table_sha256': sha(table), 'vulnerability_rows': results,
         'county_year_drought_handoff': str(drought_handoff), 'county_year_drought_sha256': sha(drought_handoff),
         'county_year_hail_handoff': str(hail_handoff), 'county_year_hail_sha256': sha(hail_handoff),
         'status_counts': dict(Counter(r['vulnerability_status'] for r in results)),
         'next_agent_started': False})
    print('Numerical vulnerability handoff:', out / 'handoff.json')
    return out


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--risk-handoff', type=Path)
    parser.add_argument('--config', type=Path, help='Explicit saved-run config; paths relative to this file')
    parser.add_argument('--reference', type=Path, default=DEFAULT_REFERENCE)
    parser.add_argument('--output-root', type=Path)
    args = parser.parse_args()
    if args.config:
        config_path = args.config.resolve()
        config = load(config_path)
        if args.risk_handoff is None:
            args.risk_handoff = (config_path.parent / config['risk_handoff']).resolve()
        if args.reference == DEFAULT_REFERENCE and config.get('vulnerability_reference_file'):
            args.reference = (config_path.parent / config['vulnerability_reference_file']).resolve()
    if args.risk_handoff is None:
        parser.error('Provide --risk-handoff or --config with an explicit risk_handoff')
    execute(args.risk_handoff, args.reference, args.output_root)
