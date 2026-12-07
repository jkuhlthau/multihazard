"""Value an Agent 3 intensity export using explicitly selected saved USDA benchmarks."""
import argparse
import csv
import hashlib
import json
from decimal import Decimal
from pathlib import Path


def read_csv(path):
    with Path(path).open(encoding='utf-8-sig', newline='') as stream:
        return list(csv.DictReader(stream))


def load(path):
    return json.loads(Path(path).read_text(encoding='utf-8-sig'))


def digest(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def benchmark_table(paths, override_crops):
    benchmarks = {}
    for index, path in enumerate(paths):
        candidates = {}
        for row in read_csv(path):
            code = row['crop_code']
            if index and code not in override_crops:
                continue
            if not row['yield_value'] and not row['price_value']:
                continue
            fields = ('yield_value', 'yield_unit', 'price_value', 'price_unit',
                      'yield_benchmark_used', 'price_benchmark_used')
            item = {field: row[field] for field in fields}
            if row.get('price_published_unit') == '$ / CWT' and item['price_unit'] == '$ / LB':
                item['price_value'] = str(Decimal(row['price_published_value']) / 100)
            if code in candidates and candidates[code] != item:
                raise ValueError(f'Conflicting benchmarks for crop {code} in {path}')
            candidates[code] = item
        benchmarks.update(candidates)
    return benchmarks


def execute(handoff_path, risk_handoff_path, benchmark_paths, output, override_crops=()):
    h = load(handoff_path)
    risk = load(risk_handoff_path)
    if h['assessment'] != 'all_crop_exposure_by_intensity':
        raise ValueError('Wrong Agent 3 assessment')
    if (Path(risk['exposure_handoff']).resolve() != Path(h['exposure_handoff']).resolve()
            or digest(h['exposure_handoff']) != h['exposure_sha256']):
        raise ValueError('Benchmark run and intensity handoff require the same Agent 2 lineage')
    county = h['aoi'].get('selection', {})
    if county.get('field') != 'GEOID' or len(str(county.get('value', ''))) != 5:
        raise ValueError('Saved county-wide benchmarks require a single county AOI')
    if digest(h['table']) != h['table_sha256']:
        raise ValueError('Intensity export changed')
    rows = read_csv(h['table'])
    if not rows:
        raise ValueError('Empty intensity export')
    benchmarks = benchmark_table(benchmark_paths, override_crops)
    extra = ['yield_value', 'yield_unit', 'price_value', 'price_unit', 'yield_benchmark_used',
             'price_benchmark_used', 'exposed_crop_value_usd', 'valuation_status']
    valued = []
    for row in rows:
        b = benchmarks.get(row['crop_code'], {})
        dollars = ''
        if b.get('yield_value') and b.get('price_value'):
            unit = b['yield_unit'].removesuffix(' / ACRE')
            price_unit = '$ / ' + ('TON' if unit == 'TONS' else unit)
            if b['yield_unit'] == unit or b['price_unit'] != price_unit:
                raise ValueError(f"Incompatible yield and price units for {row['crop']}")
            dollars = format(Decimal(row['exposed_acres']) * Decimal(b['yield_value'])
                             * Decimal(b['price_value']), 'f')
        valued.append({**row, **b, 'exposed_crop_value_usd': dollars,
                       'valuation_status': 'valued' if dollars else 'benchmark_unavailable'})
    with Path(output).open('x', encoding='utf-8', newline='') as stream:
        writer = csv.DictWriter(stream, list(rows[0]) + extra)
        writer.writeheader()
        writer.writerows(valued)
    audit = {'agent': 'risk', 'assessment': 'exposed_crop_value_by_intensity',
             'intensity_handoff': str(Path(handoff_path).resolve()),
             'intensity_sha256': digest(handoff_path),
             'benchmark_run_handoff': str(Path(risk_handoff_path).resolve()),
             'benchmark_sources': {str(Path(p).resolve()): digest(p) for p in benchmark_paths},
             'override_crop_codes': list(override_crops),
             'table': str(Path(output).resolve()), 'table_sha256': digest(output)}
    Path(output).with_suffix('.handoff.json').write_text(json.dumps(audit, indent=2), encoding='utf-8')
    import sys
    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
    from numerical_workflow import automatic
    automatic(Path(output).with_suffix('.handoff.json'))


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--handoff', required=True, type=Path)
    parser.add_argument('--benchmark-handoff', required=True, type=Path)
    parser.add_argument('--benchmarks', required=True, type=Path, nargs='+')
    parser.add_argument('--override-crops', nargs='+', default=())
    parser.add_argument('--output', required=True, type=Path)
    args = parser.parse_args()
    execute(args.handoff, args.benchmark_handoff, args.benchmarks, args.output, args.override_crops)
