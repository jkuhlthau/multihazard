"""Offline update checks; supplied response coefficients, fabricated cache records."""
import json
from pathlib import Path
import sys
import unittest
from update_drought_costs import cached_benchmark, fraction, partial_period
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from test_numerical_workflow import workspace_temp
from vulnerability.drought_yield_loss import exclusive_acres


class DroughtCostsTests(unittest.TestCase):
    def test_requested_half_week_checks(self):
        self.assertAlmostEqual(fraction(1,0,.5)[1],.001589,delta=.0000005)
        self.assertAlmostEqual(fraction(5,0,.5)[1],.003005,delta=.0000005)
        self.assertEqual(fraction(12,0,.5),(None,None))

    def test_zero_is_only_from_verified_zero_weights(self):
        self.assertEqual(fraction(1,0,0)[1],0.)
        self.assertEqual(fraction(5,0,0)[1],0.)
        with self.assertRaises(ValueError):
            fraction(1,float('nan'),0)

    def test_higher_category_areas_are_removed(self):
        exclusive=exclusive_acres([100.,60.,20.,0.,0.],100.)
        self.assertEqual(exclusive[:2],[40.,40.])

    def test_partial_period_does_not_bridge_unknown_week(self):
        weeks=[{'week':d,'status':s} for d,s in [
            ('2025-01-07','complete'),('2025-01-14','complete'),
            ('2025-01-21','unknown_coverage'),('2025-01-28','complete')]]
        selected=partial_period(weeks)
        self.assertEqual([r['week'] for r in selected],['2025-01-07','2025-01-14'])
        self.assertEqual(partial_period([{'week':'2025-01-07','status':'missing_week'}]),[])

    def test_complete_period_uses_all_dates(self):
        weeks=[{'week':d,'status':'complete'} for d in ['2025-01-07','2025-01-14','2025-01-21']]
        self.assertEqual(partial_period(weeks),weeks)

    def test_cache_matches_county_product_year_and_units(self):
        record={'year':2025,'short_desc':'CORN, GRAIN - YIELD, MEASURED IN BU / ACRE',
            'commodity_desc':'CORN','unit_desc':'BU / ACRE','reference_period_desc':'YEAR',
            'source_desc':'SURVEY','domain_desc':'TOTAL','domaincat_desc':'NOT SPECIFIED',
            'class_desc':'ALL CLASSES','freq_desc':'ANNUAL','prodn_practice_desc':'ALL PRODUCTION PRACTICES',
            'util_practice_desc':'GRAIN','state_ansi':'19','county_ansi':'015','agg_level_desc':'COUNTY','Value':'209.9'}
        with workspace_temp() as folder:
            path=folder/'cache.json'
            path.write_text(json.dumps({'data':[record],'retrieved_at_utc':'existing_record'}))
            value,reason=cached_benchmark(folder,1,2025,'19015','yield')
            self.assertEqual(str(value['value']),'209.9');self.assertEqual(reason,'')
            self.assertIsNone(cached_benchmark(folder,1,2025,'19169','yield')[0])
            self.assertIsNone(cached_benchmark(folder,1,2024,'19015','yield')[0])
            record['unit_desc']='TONS / ACRE'
            path.write_text(json.dumps({'data':[record]}))
            self.assertIsNone(cached_benchmark(folder,1,2025,'19015','yield')[0])


if __name__=='__main__':
    unittest.main()
