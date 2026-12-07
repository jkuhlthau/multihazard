"""Loss on the exact exposed-value population; missing is never zero."""
from decimal import Decimal, InvalidOperation


def potential_loss(row):
    if row.get('damage_fraction') in ('', None):
        return {'potential_economic_loss_usd': '', 'loss_status': 'damage_fraction_unavailable'}
    if row.get('damage_endpoint') != 'crop_value_loss_fraction':
        return {'potential_economic_loss_usd': '', 'loss_status': 'incompatible_damage_endpoint'}
    if row.get('exposed_crop_value_usd') in ('', None) or row.get('valuation_status') != 'valued':
        return {'potential_economic_loss_usd': '', 'loss_status': 'complete_exposed_value_unavailable'}
    try:
        fraction = Decimal(str(row['damage_fraction']))
        value = Decimal(str(row['exposed_crop_value_usd']))
        if not fraction.is_finite() or not value.is_finite() or not 0 <= fraction <= 1 or value < 0:
            raise ValueError('Invalid damage fraction or exposed value')
        return {'potential_economic_loss_usd': format(value * fraction, 'f'), 'loss_status': 'calculated'}
    except (ValueError, InvalidOperation):
        return {'potential_economic_loss_usd': '', 'loss_status': 'invalid_damage_or_value'}
