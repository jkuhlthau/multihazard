"""Read-only parameter, lineage, preservation and economic arithmetic audit."""
import argparse
from decimal import Decimal, InvalidOperation
import importlib.util
import sys
from pathlib import Path

# Load a uniquely named workflow module; avoid the stage runners' module names.
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
spec = importlib.util.spec_from_file_location('multihazard_numerical_workflow', Path(__file__).resolve().parents[1] / 'numerical_workflow.py')
w = importlib.util.module_from_spec(spec)
spec.loader.exec_module(w)


def validate(handoff, output):
    handoff, output = Path(handoff).resolve(), Path(output)
    output.mkdir(parents=True, exist_ok=True)
    h = w.load(handoff)
    checks = []
    def check(name, passed, detail):
        checks.append({'check': name, 'status': 'PASS' if passed else 'FAIL', 'detail': detail})
    for name, pathkey, hashkey in [
        ('source_handoff', 'source_handoff', 'source_handoff_sha256'),
        ('source_table', 'source_table', 'source_table_sha256'),
        ('exposure', 'exposure_handoff', 'exposure_sha256'),
        ('reference_snapshot', 'reference_snapshot', 'reference_sha256'),
        ('vulnerability_handoff', 'vulnerability_handoff', 'vulnerability_sha256'),
        ('risk_table', 'table', 'table_sha256')]:
        check(name + '_integrity', w.sha(h[pathkey]) == h[hashkey], 'SHA256 of exact input artifact')
    _, _, _, fields, originals = w.source_table(h['source_handoff'])
    _, rows = w.read_csv(h['table'])
    parameters = w.read_reference(h['reference_snapshot'])
    v = w.load(h['vulnerability_handoff'])
    check('vulnerability_table_integrity', w.sha(v['table']) == v['table_sha256'], 'Agent 3 artifact hash')
    _, vulnerability = w.read_csv(v['table'])
    check('row_count', len(rows) == len(originals) == len(vulnerability) == h['row_count'], 'All source rows retained in order')
    preserved = parameter_errors = loss_errors = 0
    for index, (original, row) in enumerate(zip(originals, rows)):
        preserved += any(row.get(k) != original[k] for k in fields)
        expected = w.evaluate(original, parameters)
        parameter_errors += any(str(row.get(k, '')) != str(value) for k, value in expected.items()
                                if k != 'vulnerability_notes' or k in row)
        if index < len(vulnerability):
            parameter_errors += any(vulnerability[index].get(k) != row.get(k) for k in fields + w.OUTPUT_FIELDS)
        # Independent Decimal calculation, separate from Agent 4's loss function.
        loss, fraction = row.get('potential_economic_loss_usd', ''), row.get('damage_fraction', '')
        eligible = (fraction != '' and row.get('damage_endpoint') == 'crop_value_loss_fraction'
                    and row.get('valuation_status') == 'valued' and row.get('exposed_crop_value_usd') != '')
        try:
            if eligible:
                d, value = Decimal(fraction), Decimal(row['exposed_crop_value_usd'])
                eligible = d.is_finite() and value.is_finite() and 0 <= d <= 1 and value >= 0
            if eligible:
                loss_errors += not loss or Decimal(loss) != value * d or row['loss_status'] != 'calculated'
            else:
                loss_errors += loss != '' or row['loss_status'] == 'calculated'
        except InvalidOperation:
            loss_errors += 1
    check('original_fields_preserved', not preserved, 'Crop/year/hazard/band/coverage/acres/values retained exactly')
    check('parameters_units_conditions_and_fractions', not parameter_errors, 'Reevaluate exact reference, applicability, endpoint, units and fraction bounds')
    check('economic_loss_and_missingness', not loss_errors, 'USD times dimensionless damage fraction; no factor substitution or missing-to-zero conversion')
    missing = sum(r['vulnerability_status'] != 'available' for r in rows)
    factors = sum(r['damage_fraction'] == '' for r in rows)
    checks.append({'check': 'numerical_parameter_availability', 'status': 'NOT CHECKED' if missing or factors else 'PASS',
                   'detail': f'{missing} rows missing compatible parameters; {factors} rows lack damage fractions'})
    checks.append({'check': 'scientific_and_independent_GIS_validation', 'status': 'NOT CHECKED',
                   'detail': 'User applicability declaration is recorded; scientific evidence and independent GIS are not validated by this arithmetic audit'})
    status = 'FAIL' if any(c['status'] == 'FAIL' for c in checks) else 'INCOMPLETE'
    report = {'agent': 'validation', 'assessment': 'numerical_vulnerability_and_loss', 'status': status,
              'risk_handoff': str(handoff), 'risk_sha256': w.sha(handoff), 'checks': checks}
    w.write_csv(output / 'checks.csv', ['check', 'status', 'detail'], checks)
    w.save(output / 'handoff.json', report)
    return report


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--risk-handoff', type=Path, required=True)
    parser.add_argument('--output', type=Path, required=True)
    args = parser.parse_args()
    result = validate(args.risk_handoff, args.output)
    print(result['status'])
    raise SystemExit(1 if result['status'] == 'FAIL' else 0)
