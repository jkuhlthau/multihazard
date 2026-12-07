"""Audit county-year drought denominator, weekly exclusivity, missingness and arithmetic."""
import json
import math
from pathlib import Path
import sys
from decimal import Decimal
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from vulnerability.drought_yield_loss import CATEGORIES, CROPS, load, sha, assess, write


def validate(handoff, output, risk_rows=None):
    h = load(handoff)
    checks = []
    def add(name, passed, detail):
        checks.append({'check': name, 'status': 'PASS' if passed else 'FAIL', 'detail': detail})
    for path_key, hash_key in [('exposure_handoff', 'exposure_sha256'), ('table', 'table_sha256'),
                              ('weekly_table', 'weekly_sha256'), ('model_snapshot', 'model_sha256'),
                              ('exposure_table', 'exposure_table_sha256')]:
        add(path_key + '_integrity', sha(h[path_key]) == h[hash_key], 'Recorded input/output SHA256')
    for path, digest in h['input_artifacts'].items():
        add('inventory_artifact_' + Path(path).name, sha(path) == digest, 'AOI/county/crop/preparation artifact SHA256')
    import csv
    with Path(h['table']).open(encoding='utf-8-sig', newline='') as stream:
        csv_rows = list(csv.DictReader(stream))
    add('table_matches_handoff', len(csv_rows) == len(h['rows']) and all(
        str(value) == row.get(key) if value is not None else row.get(key) == ''
        for row, original in zip(csv_rows, h['rows']) for key, value in original.items()), 'Every county-year row matches the reported values')
    model = load(h['model_snapshot'])
    exposure = load(h['exposure_handoff'])
    crop_areas = {int(r['crop_code']): r['county_crop_acres'] for r in h['rows'] if r['county_crop_acres'] is not None}
    denominator = h['rows'][0]['county_agricultural_acres']
    original_areas = {}
    for r in exposure['exposure_rows']:
        if r.get('crop_acres') is not None:
            original_areas.setdefault(int(r['crop_code']), set()).add(float(r['crop_acres']))
    areas_valid = all(len(values) == 1 for values in original_areas.values())
    if denominator is not None:
        areas_valid = (areas_valid and set(original_areas) == set(crop_areas)
                       and all(math.isclose(next(iter(values)), crop_areas[code], abs_tol=1e-6) for code, values in original_areas.items())
                       and math.isclose(math.fsum(crop_areas.values()), denominator, abs_tol=1e-6))
    add('shared_denominator_matches_original_inventory', areas_valid,
        'Reconcile all crop acreages to original exposure inventory; same all-crop denominator for corn and soybeans')
    expected, weeks = assess(exposure, h['crop_year'], h['county_geoid'], denominator, crop_areas,
                             h.get('coverage_evidence'), model)
    with Path(h['weekly_table']).open(encoding='utf-8-sig', newline='') as stream:
        weekly_csv = list(csv.DictReader(stream))
    add('weekly_table_recomputes', len(weekly_csv) == len(weeks) and all(
        str(value) == row.get(key) if value is not None else row.get(key) == ''
        for row, original in zip(weekly_csv, weeks) for key, value in original.items()),
        'Recompute exclusive agricultural acreage, no-drought versus unknown, shares and required weekly dates')
    key_fields = ['crop_code', 'crop_year', 'county_geoid', 'status', 'drought_yield_loss_fraction', 'log_yield_effect', 'weighted_weeks_complete'] + ['W_' + c for c in CATEGORIES]
    add('recompute_from_exposure', len(expected) == len(h['rows']) and all(
        all(a.get(k) == b.get(k) for k in key_fields) for a, b in zip(expected, h['rows'])), 'Sum all agricultural crop classes with one denominator; reconcile weekly inputs')
    add('all_requested_crops', set(CROPS).issubset({r['crop_code'] for r in h['rows']}), 'All 22 requested crop classes retained')
    add('unique_county_crop_year', len({(r['county_geoid'], r['crop_year'], r['crop_code']) for r in h['rows']}) == len(h['rows']), 'One fraction per county/crop/year')
    errors = []
    for row in h['rows']:
        code = str(row['crop_code'])
        if code not in model['coefficients']:
            if row['drought_yield_loss_fraction'] is not None or row['status'] != 'no_matching_published_coefficient':
                errors.append('unsupported_crop')
        elif row['status'] == 'calculated':
            log_effect = sum(model['coefficients'][code][c] * row['W_' + c] for c in CATEGORIES)
            independent = 1. - math.exp(log_effect)
            if not row['weighted_weeks_complete'] or not math.isclose(independent, row['drought_yield_loss_fraction'], abs_tol=1e-14):
                errors.append('yield_arithmetic')
        elif row['drought_yield_loss_fraction'] is not None:
            errors.append('incomplete_fraction')
    add('fractions_and_unsupported_classes', not errors, ';'.join(errors) or 'Independent exponential calculation; unknown is not zero; Sweet Corn unsupported')
    check_fraction = 1. - math.exp(model['coefficients']['1']['D1'] * .5)
    add('user_half_week_check', abs(check_fraction - .001589) < .0000005, f'Corn 0.5 weighted D1 weeks: {check_fraction:.12f}')
    if risk_rows is not None:
        economic_errors = []
        if len(risk_rows) != len(h['rows']):
            economic_errors.append('row_count')
        for row in risk_rows:
            loss = row.get('potential_economic_loss_usd')
            if row['status'] != 'calculated' or row.get('baseline_status') != 'available':
                if loss not in ('', None):
                    economic_errors.append('unknown_to_value')
            else:
                if row.get('baseline_scope') != 'entire_county_crop' or row.get('value_units') != 'USD':
                    economic_errors.append('baseline_scope')
                value = Decimal(str(row['baseline_countywide_crop_value_usd']))
                fraction = Decimal(str(row['drought_yield_loss_fraction']))
                if loss in ('', None) or Decimal(str(loss)) != value * fraction:
                    economic_errors.append('double_weighting_or_dollar_arithmetic')
        add('countywide_baseline_loss', not economic_errors, ';'.join(economic_errors) or 'Countywide baseline value times county-year fraction exactly once; no weekly/exposed-value multiplication')
    checks.append({'check': 'window_and_coverage', 'status': 'PASS' if all(w['status'] == 'complete' for w in weeks) else 'NOT CHECKED',
                   'detail': 'Incomplete weeks/coverage withhold supported fractions' if any(w['status'] != 'complete' for w in weeks) else 'All required weekly releases complete'})
    checks.append({'check': 'scientific_and_independent_GIS_validation', 'status': 'NOT CHECKED', 'detail': 'User-supplied model selection; paper not independently retrieved; audit is internal'})
    status = 'FAIL' if any(c['status'] == 'FAIL' for c in checks) else 'INCOMPLETE'
    out = Path(output)
    out.mkdir(parents=True, exist_ok=True)
    write(out / 'drought_yield_checks.csv', checks)
    report = {'agent': 'validation', 'assessment': 'county_year_drought_yield_loss', 'status': status,
              'vulnerability_handoff': str(Path(handoff).resolve()), 'vulnerability_sha256': sha(handoff), 'checks': checks}
    (out / 'drought_yield_validation.json').write_text(json.dumps(report, indent=2) + '\n', encoding='utf-8')
    return report
