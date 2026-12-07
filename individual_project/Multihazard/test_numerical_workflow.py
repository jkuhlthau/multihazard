"""Infrastructure checks without creating numerical vulnerability parameters."""
import csv
from decimal import Decimal
from pathlib import Path
from contextlib import contextmanager
import shutil
from uuid import uuid4
import unittest
from unittest.mock import patch

from numerical_workflow import execute, load, read_csv, sha, automatic, assess_exposure
from vulnerability.reference import DEFAULT_REFERENCE, FIELDS, evaluate, read_reference, equation
from risk.numerical_loss import potential_loss
from validation.numerical import validate

BASE = Path(__file__).resolve().parent
SAVED = BASE.parent / 'outputs/multihazard/04_risk/20261128T173209Z_5b1164/exposed_crop_value_by_intensity.handoff.json'


def blank_reference(folder):
    path = Path(folder) / 'blank_reference.csv'
    with path.open('w', encoding='utf-8', newline='') as stream:
        writer = csv.DictWriter(stream, FIELDS)
        writer.writeheader()
        for hazard in ('flood', 'heat', 'drought', 'hail'):
            writer.writerow({'hazard': hazard, 'enabled': 'false'})
    return path


@contextmanager
def workspace_temp():
    root = (BASE.parent / 'outputs/multihazard/numerical_tests').resolve()
    folder = root / uuid4().hex
    folder.mkdir(parents=True)
    try:
        yield folder
    finally:
        resolved = folder.resolve()
        if resolved.parent != root or not resolved.is_relative_to(root):
            raise ValueError('Test cleanup escaped its dedicated root')
        shutil.rmtree(resolved)


class ReferenceTests(unittest.TestCase):
    def setUp(self):
        self.row = {'crop_code': 'provided-crop', 'hazard': 'flood_depth',
                    'intensity_band': 'provided-category', 'intensity_unit': 'ft'}
        self.parameter = dict.fromkeys(FIELDS, '')
        self.parameter.update(parameter_id='user-entry', enabled='true', crop_code='provided-crop',
                              hazard='flood', intensity_category='provided-category', intensity_units='ft',
                              applicability_reviewed='true', scientific_reference='User supplied citation',
                              relationship='constant', output_kind='damage_fraction', output_units='fraction',
                              damage_endpoint='crop_value_loss_fraction')

    def test_reference_preserves_blank_templates_and_inactive_supplied_values(self):
        for p in read_reference():
            fields = ('points_json', 'equation', 'intensity_min', 'intensity_max')
            if not p['parameter_id']:
                self.assertEqual(p['enabled'], 'false')
                fields += ('value',)
            elif p['parameter_id'].startswith('user_flood_'):
                self.assertEqual(p['enabled'], 'false')
                self.assertEqual(p['applicability_reviewed'], 'false')
                self.assertIn('transcription retained INACTIVE', p['notes'])
            elif p['parameter_id'].startswith('nrcs_table27_'):
                self.assertTrue(p['parameter_id'].startswith('nrcs_table27_'))
                self.assertIn('Table 27', p['scientific_reference'])
                self.assertIn(p['crop_code'], ('1', '5', '36'))
                self.assertEqual(p['enabled'], 'false')
            elif p['hazard'] == 'heat':
                self.assertEqual(p['enabled'], 'false')
                self.assertEqual(p['reference_display_only'], 'true')
                self.assertEqual(p['output_kind'], 'vulnerability_factor')
                self.assertTrue(p['scientific_reference'])
            else:
                self.assertTrue(p['parameter_id'].startswith('nrdf2000_attachment12_'))
                self.assertIn('Attachment No. 12', p['scientific_reference'])
                self.assertEqual(p['enabled'], 'false' if p['crop_code'] == '37' else 'true')
            for field in fields:
                self.assertEqual(p[field], '')

    def test_heat_source_values_display_without_becoming_damage_or_dollars(self):
        parameters = read_reference()
        for code, value in [('1', 0.0377), ('5', 0.0346), ('36', 0.4041)]:
            row = {'crop_code': code, 'hazard': 'heat',
                   'intensity_band': '(95, 100]', 'intensity_unit': 'F',
                   'exposed_crop_value_usd': '100', 'valuation_status': 'valued'}
            result = evaluate(row, parameters)
            self.assertEqual(result['vulnerability_factor'], value)
            self.assertEqual(result['vulnerability_status'], 'reference_only_conditions_unverified')
            self.assertTrue(result['vulnerability_reference'])
            self.assertIn('Required study conditions', result['vulnerability_notes'])
            self.assertEqual(result['damage_fraction'], '')
            self.assertEqual(potential_loss({**row, **result})['potential_economic_loss_usd'], '')

    def test_heat_source_values_do_not_map_to_other_crops_or_hazards(self):
        parameters = read_reference()
        for code in ['12', '37', '58']:
            result = evaluate({'crop_code': code, 'hazard': 'heat'}, parameters)
            self.assertEqual(result['vulnerability_factor'], '')
        result = evaluate({'crop_code': '1', 'hazard': 'USDM'}, parameters)
        self.assertEqual(result['vulnerability_factor'], '')

    def test_multiple_heat_source_treatments_are_not_arbitrarily_selected(self):
        p = next(p for p in read_reference() if p['parameter_id'] == 'hogan_schlenker_2024_heat_1_prism_36c_24h')
        result = evaluate({'crop_code': '1', 'hazard': 'heat'}, [p, {**p, 'parameter_id': 'other-treatment'}])
        self.assertEqual(result['vulnerability_status'], 'ambiguous_reference_values')
        self.assertEqual(result['vulnerability_factor'], '')
        self.assertEqual(result['damage_fraction'], '')

    def test_missing_parameters_and_loss_stay_blank(self):
        result = evaluate(self.row, read_reference())
        self.assertEqual(result['vulnerability_status'], 'missing_parameters')
        self.assertEqual(result['damage_fraction'], '')
        self.assertEqual(potential_loss(result)['potential_economic_loss_usd'], '')

    def test_blank_enabled_value_is_flagged(self):
        result = evaluate(self.row, [self.parameter])
        self.assertEqual(result['vulnerability_status'], 'incompatible_parameters')
        self.assertEqual(result['damage_fraction'], '')

    def test_incompatible_units_are_not_converted(self):
        self.parameter['intensity_units'] = 'm'
        result = evaluate(self.row, [self.parameter])
        self.assertIn('units', result['vulnerability_reason'])
        self.assertEqual(result['damage_fraction'], '')

    def test_conditions_require_observed_context(self):
        self.parameter['conditions_json'] = '{"crop_stage":"user-stage"}'
        self.assertIn('condition', evaluate(self.row, [self.parameter])['vulnerability_reason'])

    def test_missing_review_and_citation_block_response(self):
        self.parameter['applicability_reviewed'] = ''
        self.assertIn('review', evaluate(self.row, [self.parameter])['vulnerability_reason'])

    def test_ambiguous_matches_do_not_choose_arbitrarily(self):
        result = evaluate(self.row, [self.parameter, {**self.parameter, 'parameter_id': 'other'}])
        self.assertEqual(result['vulnerability_status'], 'ambiguous_parameters')

    def test_factor_never_becomes_loss(self):
        result = potential_loss({'vulnerability_factor': 'provided-later', 'damage_fraction': ''})
        self.assertEqual(result['potential_economic_loss_usd'], '')

    def test_curve_needs_measured_intensity(self):
        self.parameter['relationship'] = 'curve'
        result = evaluate(self.row, [self.parameter])
        self.assertIn('Measured intensity', result['vulnerability_reason'])

    def test_unsafe_equations_rejected_without_evaluation(self):
        for expression in ('__import__("os")', 'x.__class__', 'x["secret"]', '[x for x in x]'):
            with self.assertRaises(ValueError):
                equation(expression, None)

    def test_disabled_parameter_is_ignored(self):
        self.parameter['enabled'] = 'false'
        self.assertEqual(evaluate(self.row, [self.parameter])['vulnerability_status'], 'missing_parameters')

    def test_explicit_hazard_wide_category_requires_normal_compatibility(self):
        self.parameter['crop_code'] = '*'
        self.parameter['intensity_category'] = '*'
        result = evaluate(self.row, [self.parameter])
        self.assertEqual(result['vulnerability_status'], 'incompatible_parameters')
        self.assertEqual(result['damage_fraction'], '')

    def test_drought_alias_uses_usdm(self):
        self.row['hazard'] = 'USDM'
        self.parameter['hazard'] = 'drought'
        self.assertEqual(evaluate(self.row, [self.parameter])['vulnerability_status'], 'incompatible_parameters')

    def test_nrdf_supplied_flood_mappings_and_proxy(self):
        values = {'1': (.246, .505, .505, .633, .633), '4': (.305, .479, .479, .577, .577),
                  '5': (.212, .430, .430, .527, .527), '23': (.195, .343, .343, .414, .414),
                  '24': (.195, .343, .343, .414, .414), '36': (.189, .319, .319, .388, .388)}
        bands = ['(0, 1] ft', '(1, 2] ft', '(2, 3] ft', '(3, 6] ft', '>6 ft']
        reference = read_reference()
        for code, fractions in values.items():
            for band, fraction in zip(bands, fractions):
                row = {'crop_code': code, 'hazard': 'flood_depth', 'intensity_band': band, 'intensity_unit': 'ft'}
                result = evaluate(row, reference)
                self.assertEqual(result['vulnerability_status'], 'available')
                self.assertEqual(result['damage_fraction'], fraction)
                self.assertIn('NET value', result['vulnerability_notes'])
                self.assertIn('GROSS crop value', result['vulnerability_notes'])
        for code in ('12', '37', '58'):
            result = evaluate({'crop_code': code, 'hazard': 'flood_depth', 'intensity_band': bands[0], 'intensity_unit': 'ft'}, reference)
            self.assertEqual(result['damage_fraction'], '')

    def test_optional_hay_proxy_requires_composition_even_after_activation(self):
        proxy = next(p for p in read_reference() if p['parameter_id'] == 'nrdf2000_attachment12_37_band_1')
        proxy = {**proxy, 'enabled': 'true', 'applicability_reviewed': 'true'}
        row = {'crop_code': '37', 'hazard': 'flood_depth', 'intensity_band': '(0, 1] ft', 'intensity_unit': 'ft'}
        self.assertEqual(evaluate(row, [proxy])['vulnerability_status'], 'incompatible_parameters')
        row['crop_composition'] = 'grass_dominant'
        self.assertEqual(evaluate(row, [proxy])['damage_fraction'], .133)

    def test_automatic_wrapper_respects_explicit_disable(self):
        with patch('numerical_workflow.execute') as runner:
            automatic('unused', {'numerical_vulnerability_enabled': False})
            runner.assert_not_called()


@unittest.skipUnless(SAVED.is_file(), 'Local completed pilot is not present')
class CompletedRunTests(unittest.TestCase):
    def test_completed_run_preserved_and_tampering_detected(self):
        original_hash = sha(SAVED)
        source = load(SAVED)
        table_hash = sha(source['table'])
        with workspace_temp() as folder:
            final = execute(SAVED, reference=blank_reference(folder), output_root=folder)
            _, rows = read_csv(final / 'final_results.csv')
            annual_hail = [r for r in rows if r['row_type'] == 'county_year_hail']
            self.assertEqual(len(annual_hail), 22)
            self.assertEqual(sum(r['damage_fraction'] != '' for r in annual_hail), 2)
            size_rows = [r for r in rows if r['row_type'] == 'county_year_hail_size']
            self.assertEqual(len(size_rows), 10)
            self.assertTrue(all(r['aggregation_role'] == 'nonadditive_size_diagnostic_do_not_sum' for r in size_rows))
            rows = [r for r in rows if not r['row_type'].startswith('county_year_hail')]
            _, originals = read_csv(source['table'])
            self.assertEqual(len(rows), len(originals))
            for row, original in zip(rows, originals):
                self.assertTrue(all(row[key] == value for key, value in original.items()))
                self.assertEqual(row['damage_fraction'], '')
                self.assertEqual(row['potential_economic_loss_usd'], '')
            fh = load(final / 'handoff.json')
            self.assertEqual(fh['validation_status'], 'INCOMPLETE')
            risk = load(fh['risk_handoff'])
            path = Path(risk['table'])
            text = path.read_text(encoding='utf-8')
            path.write_text(text.replace('missing_parameters', 'tampered', 1), encoding='utf-8')
            audit = validate(fh['risk_handoff'], Path(folder) / 'tampered_audit')
            self.assertEqual(audit['status'], 'FAIL')
        self.assertEqual(sha(SAVED), original_hash)
        self.assertEqual(sha(source['table']), table_hash)

    def test_agent3_entry_point_with_no_parameters(self):
        source = load(SAVED)
        intensity = load(source['intensity_handoff'])
        with workspace_temp() as folder:
            out = assess_exposure(intensity['exposure_handoff'], reference=blank_reference(folder), output_root=folder)
            h = load(out / 'handoff.json')
            self.assertTrue(h['vulnerability_rows'])
            self.assertTrue(all(r['damage_fraction'] == '' for r in h['vulnerability_rows']))
            self.assertFalse(h['next_agent_started'])

    def test_standard_valuation_path_preserves_complete_audit(self):
        with workspace_temp() as folder:
            final = execute(SAVED.parent / 'handoff.json', reference=blank_reference(folder), output_root=folder)
            _, rows = read_csv(final / 'final_results.csv')
            rows = [r for r in rows if not r['row_type'].startswith('county_year_hail')]
            _, original = read_csv(SAVED.parent / 'exposed_crop_value_audit.csv')
            self.assertEqual(len(rows), len(original))
            self.assertTrue(all(r['potential_economic_loss_usd'] == '' for r in rows))

    def test_source_verified_flood_responses_and_economic_losses(self):
        source_values = {'1': ('0.246', '0.505', '0.633'),
                         '4': ('0.305', '0.479', '0.577'),
                         '5': ('0.212', '0.430', '0.527'),
                         '23': ('0.195', '0.343', '0.414'),
                         '24': ('0.195', '0.343', '0.414'),
                         '36': ('0.189', '0.319', '0.388')}
        categories = {'(0, 1] ft': 0, '(1, 2] ft': 1, '(2, 3] ft': 1,
                      '(3, 6] ft': 2, '>6 ft': 2}
        with workspace_temp() as folder:
            final = execute(SAVED, output_root=folder)
            _, rows = read_csv(final / 'final_results.csv')
            annual_hail = [r for r in rows if r['row_type'] == 'county_year_hail']
            self.assertEqual(len(annual_hail), 22)
            self.assertEqual(sum(r['loss_status'] == 'calculated' for r in annual_hail), 2)
            heat_values = {'1': '0.0377', '5': '0.0346', '36': '0.4041'}
            heat_rows = [r for r in rows if r['hazard'] == 'heat' and r['crop_code'] in heat_values]
            self.assertEqual({r['crop_code'] for r in heat_rows}, set(heat_values))
            for row in heat_rows:
                self.assertEqual(row['vulnerability_factor'], heat_values[row['crop_code']])
                self.assertEqual(row['vulnerability_status'], 'reference_only_conditions_unverified')
                self.assertTrue(row['vulnerability_reference'])
                self.assertEqual(row['damage_fraction'], '')
                self.assertEqual(row['potential_economic_loss_usd'], '')
            rows = [r for r in rows if not r['row_type'].startswith('county_year_hail')]
            applied = 0
            for row in rows:
                compatible = row['hazard'] == 'flood_depth' and row['crop_code'] in source_values
                if compatible:
                    expected = Decimal(source_values[row['crop_code']][categories[row['intensity_band']]])
                    self.assertEqual(Decimal(row['damage_fraction']), expected)
                    if row['valuation_status'] == 'valued':
                        self.assertEqual(Decimal(row['potential_economic_loss_usd']),
                                         Decimal(row['exposed_crop_value_usd']) * expected)
                    else:
                        self.assertEqual(row['potential_economic_loss_usd'], '')
                    applied += 1
                else:
                    self.assertEqual(row['damage_fraction'], '')
                    self.assertEqual(row['potential_economic_loss_usd'], '')
            self.assertGreater(applied, 0)
            self.assertEqual(load(final / 'handoff.json')['validation_status'], 'INCOMPLETE')


if __name__ == '__main__':
    unittest.main()
