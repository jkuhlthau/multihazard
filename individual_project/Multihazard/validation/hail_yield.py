"""Audit source event counts, county normalization, signed effects and dollar scope."""
import csv
from decimal import Decimal
import json
import math
from pathlib import Path
import sys
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from data_prep.hail_frequency import BINS, prepare
from vulnerability.drought_yield_loss import CROPS, load, sha, write


def validate(handoff, output, risk_rows=None, size_risk_rows=None):
    h = load(handoff)
    checks = []
    def add(name, passed, detail):
        checks.append({'check': name, 'status': 'PASS' if passed else 'FAIL', 'detail': detail})
    for path, digest in [(h['exposure_handoff'], h['exposure_sha256']),
                         (h['preparation_handoff'], h['preparation_sha256']),
                         (h['model_snapshot'], h['model_sha256']),
                         (h['event_audit'], h['event_audit_sha256']), (h['table'], h['table_sha256'])] + list(h['input_artifacts'].items()):
        add('artifact_' + Path(path).name, sha(path) == digest, 'Exact input/output SHA256')
    model = load(h['model_snapshot'])
    prep = load(h['preparation_handoff'])
    recorded = load(h['event_audit'])
    if h['county_area_sqmi'] is not None and not h['issues']:
        import geopandas as gpd
        exposure = load(h['exposure_handoff'])
        county_area = gpd.read_file(exposure['aoi']['output']).to_crs(5070).geometry.union_all().area / 2589988.110336
        add('full_county_area', math.isclose(county_area, h['county_area_sqmi'], abs_tol=1e-9),
            'Full county area in square miles, distinct from agricultural acres and MESH footprints')
    repeated = prepare(prep.get('hail_discovery', {}).get('files', []), h['county_geoid'], h['crop_year'])
    add('local_event_inventory', repeated == recorded, 'Re-read local report IDs, seasons, official county FIPS, diameters, duplicates and coverage')
    with Path(h['table']).open(encoding='utf-8-sig', newline='') as stream:
        table = list(csv.DictReader(stream))
    add('vulnerability_csv', len(table) == len(h['rows']) and all(
        row.get(key) == ('' if value is None else str(value))
        for row, original in zip(table, h['rows']) for key, value in original.items()), 'Every CSV field matches handoff')
    keys = [(r['county_geoid'], r['crop_year'], r['crop_code']) for r in h['rows']]
    add('county_crop_year_uniqueness', len(set(keys)) == len(keys) and set(CROPS).issubset({r['crop_code'] for r in h['rows']}), 'All 22 classes; one annual row each')
    errors = []
    for row in h['rows']:
        if row['crop_code'] not in (1, 5):
            if row['damage_fraction'] is not None or row['status'] != 'no_matching_published_coefficient':
                errors.append('unsupported_crop')
            continue
        if row['status'] != 'calculated':
            if row['damage_fraction'] is not None:
                errors.append('missing_to_fraction')
            continue
        if recorded['status'] != 'ready_reported_event_inventory' or h['issues']:
            errors.append('unknown_input')
        area = row['county_area_sqmi']
        effect = sum(c[row['crop']]['reported_coefficient'] / 100.
                     * recorded['counts'][c['category_id']] / (area / 100.) for c in model['categories'])
        change = math.exp(effect) - 1.
        expected = {'log_yield_effect': effect, 'signed_yield_change_fraction': change,
                    'signed_hail_loss_fraction': -change, 'hail_damage_fraction': max(0., -change),
                    'hail_yield_gain_fraction': max(0., change), 'damage_fraction': max(0., -change)}
        if any(not math.isclose(row[k], value, rel_tol=1e-12, abs_tol=1e-14) for k, value in expected.items()):
            errors.append('signed_response_arithmetic')
        for b in BINS:
            if row['event_count_' + b] != recorded['counts'][b] or not math.isclose(row['event_frequency_' + b], recorded['counts'][b] * 100. / area, abs_tol=1e-14):
                errors.append('event_frequency')
        if row['damage_endpoint'] != 'countywide_crop_yield_loss_fraction':
            errors.append('wrong_loss_population')
    add('regression_scaling_and_signs', not errors, ';'.join(errors) or 'Independent exponential calculation; reported coefficient /100; frequency per 100 sq mi; separate gain/loss')
    if 'size_rows' in h:
        add('size_table_integrity', sha(h['size_table']) == h['size_table_sha256'], 'Exact size-breakdown artifact')
        size_errors = []
        sizes = h['size_rows']
        size_keys = {(r['crop_code'], r['hail_size_category_id']) for r in sizes}
        if len(sizes) != 10 or len(size_keys) != 10 or size_keys != {(code, b) for code in (1, 5) for b in BINS}:
            size_errors.append('five_bins_for_each_supported_crop')
        for r in sizes:
            if r['status'] != 'calculated':
                if r['damage_fraction'] is not None:
                    size_errors.append('unknown_size_to_zero')
                continue
            category = next(c for c in model['categories'] if c['category_id'] == r['hail_size_category_id'])
            expected_log = category[r['crop']]['reported_coefficient'] / 100. * r['hail_size_event_count'] * 100. / r['county_area_sqmi']
            damage = max(0., 1. - math.exp(expected_log))
            if not math.isclose(r['size_log_yield_contribution'], expected_log, abs_tol=1e-14) or not math.isclose(r['damage_fraction'], damage, abs_tol=1e-14):
                size_errors.append('size_only_response')
            if r['aggregation_role'] != 'nonadditive_size_diagnostic_do_not_sum':
                size_errors.append('missing_nonadditive_label')
        for annual in h['rows']:
            if annual['status'] == 'calculated':
                group = [r for r in sizes if r['crop_code'] == annual['crop_code']]
                if not math.isclose(math.fsum(r['size_log_yield_contribution'] for r in group), annual['log_yield_effect'], abs_tol=1e-14):
                    size_errors.append('size_log_contributions_do_not_reconcile')
        with Path(h['size_table']).open(encoding='utf-8-sig', newline='') as stream:
            size_csv = list(csv.DictReader(stream))
        if len(size_csv) != len(sizes) or any(row.get(k) != ('' if v is None else str(v)) for row, original in zip(size_csv, sizes) for k,v in original.items()):
            size_errors.append('size_csv_handoff_mismatch')
        add('five_size_categories_and_joint_reconciliation', not size_errors, ';'.join(size_errors) or 'Five published bins per crop, independent size-only exponential calculation; log contributions reconcile to joint model')
    if risk_rows is not None:
        money_errors = []
        if len(risk_rows) != len(h['rows']):
            money_errors.append('risk_row_count')
        for row in risk_rows:
            if row['status'] != 'calculated' or row['baseline_status'] != 'available':
                if row['potential_economic_loss_usd'] not in ('', None):
                    money_errors.append('unknown_to_dollars')
            else:
                if row['baseline_scope'] != 'entire_county_crop' or row['value_units'] != 'USD':
                    money_errors.append('wrong_value_scope')
                value = Decimal(row['baseline_countywide_crop_value_usd'])
                if Decimal(row['potential_economic_loss_usd']) != value * Decimal(str(row['hail_damage_fraction'])):
                    money_errors.append('loss_arithmetic_or_exposure_reweighting')
                if Decimal(row['modeled_yield_gain_value_usd']) != value * Decimal(str(row['hail_yield_gain_fraction'])):
                    money_errors.append('gain_arithmetic')
        add('baseline_countywide_dollar_loss', not money_errors, ';'.join(money_errors) or 'County baseline crop value applied once; no MESH exposed acreage weight')
    if size_risk_rows is not None:
        size_money_errors = []
        if len(size_risk_rows) != len(h.get('size_rows', [])):
            size_money_errors.append('size_risk_row_count')
        for r in size_risk_rows:
            if r['status'] == 'calculated' and r['baseline_status'] == 'available':
                expected_loss = Decimal(r['baseline_countywide_crop_value_usd']) * Decimal(str(r['size_only_damage_fraction']))
                if Decimal(r['potential_economic_loss_usd']) != expected_loss:
                    size_money_errors.append('size_dollar_arithmetic')
            elif r['potential_economic_loss_usd'] not in ('', None):
                size_money_errors.append('unknown_size_to_dollars')
            if r['aggregation_role'] != 'nonadditive_size_diagnostic_do_not_sum':
                size_money_errors.append('size_total_double_count_risk')
        add('size_only_dollars_and_labels', not size_money_errors, ';'.join(size_money_errors) or 'Size-only dollar calculations and nonadditive labels retained')
    checks.append({'check': 'physical_event_coverage_and_scientific_transfer', 'status': 'NOT CHECKED',
                   'detail': 'Model conditional on reported events; unreported hail, actual crop damage and site-specific validity are not independently verified'})
    status = 'FAIL' if any(c['status'] == 'FAIL' for c in checks) else 'INCOMPLETE'
    out = Path(output)
    out.mkdir(parents=True, exist_ok=True)
    write(out / 'hail_yield_checks.csv', checks)
    result = {'agent': 'validation', 'assessment': 'county_year_hail_yield_loss', 'status': status,
              'vulnerability_handoff': str(Path(handoff).resolve()), 'vulnerability_sha256': sha(handoff), 'checks': checks}
    (out / 'hail_yield_validation.json').write_text(json.dumps(result, indent=2) + '\n', encoding='utf-8')
    return result
