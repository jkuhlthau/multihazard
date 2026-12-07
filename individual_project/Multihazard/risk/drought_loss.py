"""One county/crop/year loss on baseline countywide value; no second exposure weighting."""
from decimal import Decimal, InvalidOperation


def baseline_values(rows, drought_rows, source_table):
    """Reuse only consistent, compatible saved yield/price benchmarks; no API access."""
    output = {}
    for crop in drought_rows:
        code = str(crop['crop_code'])
        candidates, indices = set(), []
        for index, row in enumerate(rows):
            if str(row['crop_code']) != code or str(row['crop_year']) != str(crop['crop_year']) or row.get('valuation_status') != 'valued':
                continue
            if str(row.get('valuation_year', row['crop_year'])) != str(crop['crop_year']):
                continue
            if row.get('yield_value') in ('', None) or row.get('price_value') in ('', None):
                continue
            yield_unit = row.get('yield_unit', '')
            if not yield_unit.endswith(' / ACRE'):
                continue
            product = yield_unit.removesuffix(' / ACRE')
            if row.get('price_unit') != '$ / ' + ('TON' if product == 'TONS' else product):
                continue
            try:
                y, p = Decimal(str(row['yield_value'])), Decimal(str(row['price_value']))
                if not y.is_finite() or not p.is_finite() or min(y, p) < 0:
                    continue
                candidates.add(y * p)
                indices.append(index)
            except InvalidOperation:
                continue
        value = None
        if len(candidates) == 1 and crop.get('county_crop_acres') is not None:
            value = Decimal(str(crop['county_crop_acres'])) * next(iter(candidates))
        output[code] = {'county_geoid': crop['county_geoid'], 'crop_year': crop['crop_year'],
                        'crop_code': crop['crop_code'], 'baseline_countywide_crop_value_usd': str(value) if value is not None else '',
                        'baseline_value_source': str(source_table), 'baseline_source_rows_zero_based': ';'.join(map(str, indices)),
                        'baseline_status': 'available' if value is not None else 'missing_or_conflicting_compatible_benchmark',
                        'baseline_scope': 'entire_county_crop', 'value_units': 'USD'}
    return output


def potential_loss(row, baseline):
    result = {**baseline, 'potential_economic_loss_usd': '', 'loss_status': 'drought_yield_fraction_unavailable'}
    if row.get('status') != 'calculated' or row.get('drought_yield_loss_fraction') in ('', None):
        return result
    if any(str(row.get(k)) != str(baseline.get(k)) for k in ('county_geoid', 'crop_year', 'crop_code')):
        return {**result, 'loss_status': 'baseline_scope_mismatch'}
    if baseline.get('baseline_scope') != 'entire_county_crop' or baseline.get('value_units') != 'USD':
        return {**result, 'loss_status': 'baseline_scope_mismatch'}
    if baseline.get('baseline_status') != 'available' or baseline.get('baseline_countywide_crop_value_usd') in ('', None):
        return {**result, 'loss_status': 'baseline_countywide_value_unavailable'}
    try:
        fraction = Decimal(str(row['drought_yield_loss_fraction']))
        value = Decimal(str(baseline['baseline_countywide_crop_value_usd']))
        if not fraction.is_finite() or not value.is_finite() or not 0 <= fraction <= 1 or value < 0:
            raise ValueError('Invalid yield fraction or baseline value')
        return {**result, 'potential_economic_loss_usd': format(value * fraction, 'f'), 'loss_status': 'calculated'}
    except (ValueError, InvalidOperation):
        return {**result, 'loss_status': 'invalid_yield_fraction_or_value'}
