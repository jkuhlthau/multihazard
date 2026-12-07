"""Validate the Agent 3 to Agent 4 intensity report against the selected Agent 2 run."""
import argparse
from collections import Counter, defaultdict
from decimal import Decimal
import hashlib
import json
import math
from pathlib import Path
import re

TOLERANCE_ACRES = 0.02


def load(path):
    return json.loads(Path(path).read_text(encoding='utf-8-sig'))


def verify(path, expected):
    if hashlib.sha256(Path(path).read_bytes()).hexdigest() != expected:
        raise ValueError(f'File changed after handoff: {path}')


def interval(label, unit):
    if unit == 'ft':
        label = label.removesuffix(' ft')
    if unit == 'in':
        label = label.removesuffix(' in')
        match = re.fullmatch(r'(>?)([\d.]+) to <([\d.]+)', label)
        if match:
            return float(match[2]), float(match[3]), not bool(match[1]), False
    match = re.fullmatch(r'\(([\d.]+), ([\d.]+)\]', label)
    if match:
        return float(match[1]), float(match[2]), False, True
    match = re.fullmatch(r'>(=?)([\d.]+)', label)
    if match:
        return float(match[2]), math.inf, bool(match[1]), False
    raise ValueError(f'Invalid intensity band: {label} {unit}')


def require(condition, message):
    if not condition:
        raise ValueError(message)


def execute(risk_path, output):
    import csv

    def rows(path):
        with Path(path).open(encoding='utf-8-sig', newline='') as stream:
            return list(csv.DictReader(stream))

    risk = load(risk_path)
    verify(risk['intensity_handoff'], risk['intensity_sha256'])
    verify(risk['table'], risk['table_sha256'])
    h = load(risk['intensity_handoff'])
    verify(h['exposure_handoff'], h['exposure_sha256'])
    verify(h['table'], h['table_sha256'])
    for source in h['source_tables'].values():
        verify(source['handoff'], source['sha256'])
        verify(source['table'], source['table_sha256'])
    for path, checksum in risk['benchmark_sources'].items():
        verify(path, checksum)
    exposure = load(h['exposure_handoff'])
    acre = exposure['m2_per_acre']
    parents = {(r['hazard'], r['period'], str(r['crop_code'])): r
               for r in exposure['exposure_rows'] if r['hazard'] != 'USDM' or r['threshold'] == 'D0+'}
    bands = defaultdict(list)
    coverage = Counter()
    valued = Counter()
    incoming, report = rows(h['table']), rows(risk['table'])
    require(len(incoming) == len(report), 'Agent 4 dropped or added Agent 3 rows')
    for sent, row in zip(incoming, report):
        k = row['hazard'], row['date_or_scenario'], row['crop_code']
        require(k in parents and all(row[f] == v for f, v in sent.items()), f'Handoff mismatch for {k}')
        parent = parents[k]
        a = float(row['exposed_acres'])
        require(0 < a <= parent['crop_acres'] + TOLERANCE_ACRES, f'Invalid acreage for {k}')
        require(math.isclose(float(row['percent_of_crop_acres']),
                             a / parent['crop_acres'] * 100), f'Invalid crop percentage for {k}')
        unknown = parent.get('unmapped_m2')
        if unknown is None:
            require(row['unknown_coverage_acres'] == '' and row['coverage_status'] == 'coverage_unverified',
                    f'Unverified coverage converted to a measurement for {k}')
        else:
            require(bool(row['unknown_coverage_acres'])
                    and math.isclose(float(row['unknown_coverage_acres']), unknown / acre),
                    f'Unknown acreage changed for {k}')
            expected = 'partial_coverage' if unknown / acre > TOLERANCE_ACRES else 'mapped_coverage_complete'
            require(row['coverage_status'] == expected, f'Invalid coverage label for {k}')
        coverage[row['coverage_status']] += 1
        if row['yield_value'] and row['price_value']:
            unit = row['yield_unit'].removesuffix(' / ACRE')
            require(unit != row['yield_unit'] and row['price_unit'] == '$ / ' + ('TON' if unit == 'TONS' else unit),
                    f'Incompatible benchmark units for {k}')
            expected = Decimal(row['exposed_acres']) * Decimal(row['yield_value']) * Decimal(row['price_value'])
            require(bool(row['exposed_crop_value_usd']) and Decimal(row['exposed_crop_value_usd']) == expected,
                    f'Incorrect valuation for {k}')
            valued['valued'] += 1
        else:
            require(row['exposed_crop_value_usd'] == '', f'Missing benchmark produced dollars for {k}')
            valued['benchmark_unavailable'] += 1
        bands[k].append(row)

    units = {'flood_depth': 'ft', 'hail': 'in', 'heat': '°F', 'USDM': 'USDM category',
             'FEMA_SFHA': 'zone designation'}
    for k, parent in parents.items():
        group = bands[k]
        total = sum(float(row['exposed_acres']) for row in group)
        require(math.isclose(total, parent['exposed_acres'], abs_tol=TOLERANCE_ACRES),
                f'Bands do not reconcile to mapped parent for {k}')
        labels = {row['intensity_band'] for row in group}
        require(len(labels) == len(group) and all(row['intensity_unit'] == units[k[0]] for row in group),
                f'Duplicate intensity band or incorrect unit for {k}')
        if k[0] == 'USDM':
            require(labels <= {f'D{i}' for i in range(5)}, f'Expected exclusive USDM categories for {k}')
        elif k[0] == 'FEMA_SFHA':
            require(labels <= {'Inside SFHA'}, f'Invalid FEMA category for {k}')
        else:
            bounds = sorted(interval(label, units[k[0]]) for label in labels)
            for left, right in zip(bounds, bounds[1:]):
                require(left[1] < right[0] or (left[1] == right[0] and not (left[3] and right[2])),
                        f'Intensity intervals overlap for {k}')
    summary = {'agent': 'validation', 'assessment': 'exposure_by_intensity',
               'status': 'passed_internal_checks', 'risk_handoff': str(Path(risk_path).resolve()),
               'export_rows': len(report), 'mapped_parent_groups_reconciled': len(parents),
               'row_counts_by_hazard': dict(Counter(r['hazard'] for r in report)),
               'coverage_rows': dict(coverage), 'valuation_rows': dict(valued),
               'acreage_tolerance': TOLERANCE_ACRES,
               'limitations': ['Interval disjointness and acreage reconciliation are internal checks.',
                               'Independent GIS recomputation was not performed.',
                               'USDM coverage outside the mapped categories was not established.']}
    Path(output).write_text(json.dumps(summary, indent=2), encoding='utf-8')
    return summary


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--handoff', required=True, type=Path)
    parser.add_argument('--output', required=True, type=Path)
    args = parser.parse_args()
    print(json.dumps(execute(args.handoff, args.output), indent=2))
