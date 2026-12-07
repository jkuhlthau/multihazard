"""Value the county-year hail response on full-county crop value exactly once."""
from decimal import Decimal
from .drought_loss import potential_loss as countywide_loss


def potential_loss(row, baseline):
    # Both models have the identical county/crop/year value denominator. This
    # adapter reuses the existing scope/unit/unknown guards, not exposure dollars.
    result = countywide_loss({**row, 'drought_yield_loss_fraction': row['hail_damage_fraction']}, baseline)
    if result['loss_status'] == 'drought_yield_fraction_unavailable':
        result['loss_status'] = 'hail_damage_fraction_unavailable'
    result['modeled_yield_gain_value_usd'] = ''
    if result['loss_status'] == 'calculated':
        result['modeled_yield_gain_value_usd'] = format(Decimal(str(baseline['baseline_countywide_crop_value_usd']))
                                                        * Decimal(str(row['hail_yield_gain_fraction'])), 'f')
    return result
