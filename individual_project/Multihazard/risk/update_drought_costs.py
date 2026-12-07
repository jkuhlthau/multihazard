"""Offline D0/D1-only update to an explicit county results CSV, preserving detail."""
import argparse
import csv
from datetime import date, timedelta, datetime, timezone
from decimal import Decimal, InvalidOperation
import json
import math
from pathlib import Path
import sys
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from vulnerability.drought_yield_loss import county_inventory, weekly_audit, load, sha, write

BETAS = {1: {'D0': -.00142, 'D1': -.00318}, 5: {'D0': -.00184, 'D1': -.00602}}
SOURCE = 'Kuwayama et al. (2019), DOI 10.1093/ajae/aay037; national dryland Drought monitor only, column (1); Corn Table 3 p.204; Soybeans Table 4 p.205. Coefficients supplied by user.'


def partial_period(weekly):
    """Longest continuous verified period; never bridge unknown/missing weeks.

    Explicitly report dataset dates and excluded observations separately, so this
    cannot be mistaken for complete coverage of the whole available dataset.
    """
    blocks, block = [], []
    for week in weekly:
        if week['status'] == 'complete':
            if block and date.fromisoformat(week['week']) - date.fromisoformat(block[-1]['week']) != timedelta(days=7):
                blocks.append(block)
                block = []
            block.append(week)
        elif block:
            blocks.append(block)
            block = []
    if block:
        blocks.append(block)
    return max(blocks, key=lambda b: (len(b), -date.fromisoformat(b[0]['week']).toordinal())) if blocks else []


def fraction(code, d0, d1):
    if code not in BETAS:
        return None, None
    if any(not math.isfinite(float(w)) or w < 0 for w in (d0, d1)):
        raise ValueError('Weighted weeks must be finite and nonnegative')
    effect = BETAS[code]['D0'] * d0 + BETAS[code]['D1'] * d1
    return effect, -math.expm1(effect)


def cached_benchmark(folder, code, year, geoid, kind):
    commodity = 'CORN' if code == 1 else 'SOYBEANS'
    product = 'CORN, GRAIN' if code == 1 else 'SOYBEANS'
    unit = 'BU / ACRE' if kind == 'yield' else '$ / BU'
    statistic = 'YIELD' if kind == 'yield' else 'PRICE RECEIVED'
    series = f'{product} - {statistic}, MEASURED IN {unit}'
    period = 'YEAR' if kind == 'yield' else 'MARKETING YEAR'
    candidates = []
    for path in sorted(Path(folder).glob('*.json')):
        try:
            data = load(path)
        except (OSError, ValueError):
            continue
        for index, r in enumerate(data.get('data', [])):
            if (str(r.get('year')) != str(year) or r.get('short_desc') != series
                or r.get('commodity_desc') != commodity or r.get('unit_desc') != unit
                or r.get('reference_period_desc') != period or r.get('source_desc') != 'SURVEY'
                or r.get('domain_desc') != 'TOTAL' or r.get('domaincat_desc') != 'NOT SPECIFIED'
                or r.get('class_desc') != 'ALL CLASSES' or r.get('freq_desc') != 'ANNUAL'
                or r.get('prodn_practice_desc') != 'ALL PRODUCTION PRACTICES'
                or r.get('util_practice_desc') != ('GRAIN' if code == 1 else 'ALL UTILIZATION PRACTICES')
                or r.get('state_ansi') != geoid[:2]):
                continue
            level = r.get('agg_level_desc')
            if level == 'COUNTY' and r.get('county_ansi') == geoid[2:]:
                rank = 0 if kind == 'yield' else 1
            elif level == 'STATE' and not r.get('county_ansi'):
                rank = 1 if kind == 'yield' else 0
            else:
                continue
            try:
                value = Decimal(str(r['Value']).replace(',', ''))
                if not value.is_finite() or value < 0:
                    raise InvalidOperation
            except (InvalidOperation, ValueError):
                value = None
            candidates.append({'rank': rank, 'value': value, 'units': unit, 'series': series,
                'geography': level, 'state_ansi': geoid[:2], 'county_ansi': r.get('county_ansi'),
                'cache_path': str(path.resolve()), 'cache_sha256': sha(path), 'data_record_index': index,
                'retrieved_at_utc': data.get('retrieved_at_utc'), 'year': year,
                'source': 'Existing local USDA NASS Quick Stats API response; https://quickstats.nass.usda.gov/api/api_GET/; no retrieval by this update'})
    if not candidates:
        return None, f'missing_compatible_{kind}_for_crop_year_and_geography'
    rank = min(r['rank'] for r in candidates)
    selected = [r for r in candidates if r['rank'] == rank]
    if any(r['value'] is None for r in selected) or len({r['value'] for r in selected}) != 1:
        return None, f'ambiguous_or_suppressed_{kind}'
    result = dict(selected[0])
    result['agreeing_source_records'] = [{k: v for k, v in r.items() if k != 'value'} for r in selected]
    return result, ''


def execute(results, exposure_handoff, nass_cache, geoid='19015', year=2025):
    results, exposure_handoff = Path(results).resolve(), Path(exposure_handoff).resolve()
    out = results.with_name(results.stem + '_drought_costs' + results.suffix)
    if out.exists():
        raise FileExistsError('Updated copy already exists; preserve it or select another original explicitly')
    with results.open(encoding='utf-8-sig', newline='') as stream:
        reader = csv.DictReader(stream)
        fields, rows = list(reader.fieldnames), list(reader)
    required = {'row_type','crop_code','crop','crop_year','hazard','event_or_scenario','intensity_band_or_threshold'}
    if not required.issubset(fields):
        raise ValueError('Expected existing crop/hazard/period/threshold results CSV')
    if any(r['row_type'] == 'countywide_D0_D1_summary' for r in rows):
        raise ValueError('Select original results; countywide drought summaries are already present')
    exposure = load(exposure_handoff)
    if exposure.get('agent') != 'exposure':
        raise ValueError('Explicit Agent 2 exposure handoff required')
    selected, inventory_year, denominator, acres, artifacts = county_inventory(exposure_handoff, exposure)
    if selected != geoid or inventory_year != year:
        raise ValueError('County/crop year mismatch')
    # Source-row lineage is checked by exact crop/year/week/threshold/acres keys.
    lookup = {(str(r['crop_code']), r['period'], r['threshold']): r for r in exposure['exposure_rows'] if r['hazard'] == 'USDM'}
    drought_rows = [r for r in rows if r['hazard'] in ('USDM','drought')]
    if not drought_rows:
        raise ValueError('Original CSV has no drought detail')
    for r in drought_rows:
        source = lookup.get((r['crop_code'], r['event_or_scenario'], r['intensity_band_or_threshold']))
        if source is None or str(r['crop_year']) != str(year) or abs(float(r['exposed_acres']) - source['exposed_acres']) > 1e-6:
            raise ValueError('Results and selected county exposure disagree')
    weekly = weekly_audit(exposure, denominator, acres, year, exposure.get('weekly_agricultural_coverage'))
    selected_weeks = partial_period(weekly)
    full = len(selected_weeks) == len(weekly)
    coverage_status = 'complete_crop_year' if full else 'partial_crop_year' if selected_weeks else 'no_complete_observed_period'
    d0 = math.fsum(w['share_D0'] for w in selected_weeks) if selected_weeks else None
    d1 = math.fsum(w['share_D1'] for w in selected_weeks) if selected_weeks else None
    available = [w['week'] for w in weekly if w['status'] != 'missing_week']
    missing = [w['week'] for w in weekly if w['status'] == 'missing_week']
    unknown = [w['week'] for w in weekly if w['status'] not in ('missing_week','complete')]
    start, end = (selected_weeks[0]['week'], selected_weeks[-1]['week']) if selected_weeks else ('','')
    extension = ['county_geoid','drought_cost_status','drought_status_reason','drought_dollar_status',
        'drought_coverage_status','drought_observed_period_start','drought_observed_period_end',
        'drought_data_available_start','drought_data_available_end','drought_weeks_used',
        'county_agricultural_acres','countywide_acres_of_crop','d0_coefficient','d1_coefficient',
        'd0_weighted_weeks','d1_weighted_weeks','log_yield_effect','drought_yield_loss_fraction',
        'baseline_value_per_acre_usd','baseline_county_crop_value_usd','potential_drought_loss_usd',
        'drought_loss_label','drought_model_source','drought_exposure_handoff',
        'drought_yield_record_source','drought_price_record_source','drought_missing_weeks',
        'drought_unknown_coverage_weeks','drought_period_selection_rule']
    if set(extension) & set(fields):
        raise ValueError('Drought cost columns already present; inspect schema before reapplying')
    detail = []
    for r in rows:
        if r['hazard'] not in ('USDM','drought'):
            detail.append(dict(r))
            continue
        supported = int(r['crop_code']) in BETAS
        detail.append({**r, 'county_geoid': geoid,
            'drought_cost_status': 'see_countywide_D0_D1_summary' if supported else 'no_matching_published_coefficient',
            'drought_status_reason': 'Combined modeled D0/D1 loss is written once on countywide summary; original exposure retained' if supported else 'No matching user-supplied published coefficient; Sweet Corn is not Corn',
            'drought_exposure_handoff': str(exposure_handoff)})
    summaries, benchmark_audit = [], {}
    for code, crop in [(1,'Corn'), (5,'Soybeans')]:
        y, yield_reason = cached_benchmark(nass_cache, code, year, geoid, 'yield')
        p, price_reason = cached_benchmark(nass_cache, code, year, geoid, 'price')
        effect, loss = fraction(code, d0, d1) if selected_weeks else (None,None)
        vpa = y['value'] * p['value'] if y and p else None
        baseline = Decimal(str(acres[code])) * vpa if code in acres and vpa is not None else None
        dollars = baseline * Decimal(str(loss)) if baseline is not None and loss is not None else None
        reasons = [s for s in [yield_reason, price_reason, 'missing_countywide_crop_acres' if code not in acres else ''] if s]
        period_note = (f'Complete coverage only within selected {start} through {end} ({len(selected_weeks)} consecutive weekly releases). '
                       f'Full requested window is {year-1}-10-01 through {year}-09-30; {len(missing)} weeks missing and {len(unknown)} weeks have unresolved coverage. '
                       'This is an observed verified-block contribution only, not a complete crop-year estimate. '
                       'Later unknown weeks are excluded, not assigned zero. Agricultural denominator follows existing all-crop inventory, excluding pasture/fallow.')
        summary = {k:'' for k in fields}
        summary.update(row_id=f'drought_D0_D1_{geoid}_{year}_{code}', row_type='countywide_D0_D1_summary',
            aoi=exposure['aoi']['output'], hazard='USDM', event_or_scenario=f'{start} to {end} ({coverage_status})',
            intensity_band_or_threshold='D0 only + D1 only; countywide summary', crop_code=str(code), crop=crop,
            crop_year=str(year), valuation_year=str(year), vulnerability_type='countywide_D0_D1_log_yield_model',
            county_geoid=geoid, drought_cost_status=coverage_status, drought_coverage_status=coverage_status,
            drought_status_reason=period_note + (' ' + '; '.join(reasons) if reasons else ''),
            drought_dollar_status='calculated_countywide_baseline' if dollars is not None else ';'.join(reasons) or 'yield_loss_fraction_unavailable',
            drought_observed_period_start=start,drought_observed_period_end=end,
            drought_data_available_start=min(available) if available else '',drought_data_available_end=max(available) if available else '',
            drought_weeks_used=len(selected_weeks),county_agricultural_acres=denominator,countywide_acres_of_crop=acres.get(code),
            d0_coefficient=BETAS[code]['D0'],d1_coefficient=BETAS[code]['D1'],d0_weighted_weeks=d0,d1_weighted_weeks=d1,
            log_yield_effect=effect,drought_yield_loss_fraction=loss,baseline_value_per_acre_usd=str(vpa) if vpa is not None else None,
            baseline_county_crop_value_usd=str(baseline) if baseline is not None else None,potential_drought_loss_usd=str(dollars) if dollars is not None else None,
            drought_loss_label='modeled D0/D1 drought loss',drought_model_source=SOURCE,drought_exposure_handoff=str(exposure_handoff),
            drought_yield_record_source=f"{y['cache_path']}#data[{y['data_record_index']}]" if y else '',
            drought_price_record_source=f"{p['cache_path']}#data[{p['data_record_index']}]" if p else '',
            drought_missing_weeks=';'.join(missing),drought_unknown_coverage_weeks=';'.join(unknown),
            drought_period_selection_rule='Longest contiguous complete-coverage block within requested window; earliest on ties. Dataset spans and excluded weeks are reported separately.',
            explanation=period_note,valuation_status='baseline_countywide_valued' if baseline is not None else 'baseline_unavailable',
            valuation_source='REUSED LOCAL USDA QUICK STATS API CACHE; NO RETRIEVAL',
            benchmark_crop_value_per_acre=str(vpa) if vpa is not None else '',
            yield_value=str(y['value']) if y else '',yield_unit=y['units'] if y else '',yield_series=y['series'] if y else '',
            price_value=str(p['value']) if p else '',price_unit=p['units'] if p else '',price_series=p['series'] if p else '',
            yield_geography=json.dumps({k:y[k] for k in ['geography','state_ansi','county_ansi']}) if y else '',
            price_geography=json.dumps({k:p[k] for k in ['geography','state_ansi','county_ansi']}) if p else '',
            yield_retrieved_at_utc=y['retrieved_at_utc'] if y else '',price_retrieved_at_utc=p['retrieved_at_utc'] if p else '')
        summaries.append(summary)
        benchmark_audit[str(code)] = {'yield':y, 'price':p, 'yield_reason':yield_reason,'price_reason':price_reason}
    # Preserve all original cells; losses appear only on two new labeled rows.
    all_fields = fields + extension
    if any(set(r) - set(all_fields) for r in detail + summaries):
        raise ValueError('Unexpected field outside reviewed output schema')
    with out.open('x',encoding='utf-8',newline='') as stream:
        writer = csv.DictWriter(stream,all_fields);writer.writeheader();writer.writerows(detail+summaries)
    with out.open(encoding='utf-8-sig',newline='') as stream:
        actual = list(csv.DictReader(stream))
    assert len(actual) == len(rows)+2
    assert all(all(actual[i][k] == v for k,v in row.items()) for i,row in enumerate(rows))
    summary_rows = [r for r in actual if r['row_type']=='countywide_D0_D1_summary']
    assert len(summary_rows)==2 and {r['crop_code'] for r in summary_rows}=={'1','5'}
    for row in actual[:len(rows)]:
        assert row['drought_yield_loss_fraction']=='' and row['potential_drought_loss_usd']==''
    for row in summary_rows:
        if row['drought_yield_loss_fraction']:
            independent = 1.-math.exp(float(row['d0_coefficient'])*float(row['d0_weighted_weeks'])+float(row['d1_coefficient'])*float(row['d1_weighted_weeks']))
            assert math.isclose(float(row['drought_yield_loss_fraction']),independent,abs_tol=1e-14)
        if row['potential_drought_loss_usd']:
            assert Decimal(row['potential_drought_loss_usd'])==Decimal(row['baseline_county_crop_value_usd'])*Decimal(row['drought_yield_loss_fraction'])
    audit = {'original_csv':str(results),'original_sha256':sha(results),'updated_csv':str(out),'updated_sha256':sha(out),
        'county_geoid':geoid,'crop_year':year,'original_rows':len(rows),'output_rows':len(actual),
        'row_meaning':'Original crop/hazard/date/threshold detail preserved; combined modeled D0/D1 amounts only on two appended countywide summary rows.',
        'requested_window':[f'{year-1}-10-01',f'{year}-09-30'],'selected_complete_period':[start,end],
        'partial_period_policy':'Longest continuous verified block; not the full Jan-Sep dataset when later coverage is unknown.',
        'weekly_audit':weekly,'input_artifacts':{str(p):sha(p) for p in [exposure_handoff]+artifacts},
        'benchmarks':benchmark_audit,'coefficients':BETAS,'source':SOURCE,
        'verification':{'original_cells_preserved':True,'one_summary_per_supported_crop':True,
                        'corn_half_D1_week':fraction(1,0,.5)[1],'soybeans_half_D1_week':fraction(5,0,.5)[1]},
        'created_at_utc':datetime.now(timezone.utc).isoformat()}
    audit_path=out.with_suffix('.audit.json')
    audit_path.write_text(json.dumps(audit,indent=2,default=str,allow_nan=False)+'\n',encoding='utf-8')
    print('Updated CSV:',out)
    for r in summary_rows:
        print(r['crop'],r['drought_cost_status'],r['drought_observed_period_start'],r['drought_observed_period_end'],
              'D0 weeks',r['d0_weighted_weeks'],'D1 weeks',r['d1_weighted_weeks'],
              'fraction',r['drought_yield_loss_fraction'],'modeled D0/D1 drought loss USD',r['potential_drought_loss_usd'],r['drought_dollar_status'])
    return out


if __name__=='__main__':
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--results',type=Path,required=True)
    parser.add_argument('--exposure-handoff',type=Path,required=True)
    parser.add_argument('--nass-cache',type=Path,required=True)
    parser.add_argument('--county-geoid',default='19015')
    parser.add_argument('--crop-year',type=int,default=2025)
    args=parser.parse_args()
    execute(args.results,args.exposure_handoff,args.nass_cache,args.county_geoid,args.crop_year)
