"""SYNTHETIC examples only; these are not USDA observations."""
import unittest
from exposed_value import aggregate,benchmarks,select,split_acres,QuickStats,valuation_geographies,compact_heat_report
from pathlib import Path
import json
from unittest.mock import patch
import geopandas as gpd
from shapely.geometry import box

PRODUCT={'commodity_desc':'SOYBEANS','class_desc':'ALL CLASSES','util_practice_desc':'ALL UTILIZATION PRACTICES',
    'production_unit':'BU'}

class ExampleClient:
    def __init__(self,missing=None):self.missing=missing;self.queries=[]
    def get(self,params):
        self.queries.append(params)
        value='(D)' if params['agg_level_desc']==self.missing else '50' if params['statisticcat_desc']=='YIELD' else '10'
        return {'data':[{**params,'short_desc':'SYNTHETIC EXAMPLE ONLY','Value':value}], 'retrieved_at_utc':'EXAMPLE', 'error':None}

class ExposedValueTests(unittest.TestCase):
    def test_grain_hundredweight_prices_match_yield_units(self):
        products=json.loads(Path(__file__).with_name('approved_crop_products.json').read_text())
        for crop,unit,value in [('4','$ / BU',5.6),('42','$ / LB',.1)]:
            result=benchmarks(ExampleClient('STATE'),products[crop],'19','015',2025,
                              price_policy='state',allow_national=True)
            self.assertTrue(result['national_price_fallback'])
            self.assertEqual(result['price']['published_unit'],'$ / CWT')
            self.assertEqual(result['price']['published_value'],10)
            self.assertEqual(result['price']['unit'],unit)
            self.assertAlmostEqual(result['price']['value'],value)

    def test_national_fallback_requires_opt_in_and_preserves_preferred_price(self):
        class MissingLocalYield(ExampleClient):
            def get(self, params):
                result = super().get(params)
                if params['statisticcat_desc']=='YIELD' and params['agg_level_desc']!='NATIONAL':
                    result['data'][0]['Value']='(D)'
                return result

        client=MissingLocalYield()
        result=benchmarks(client,PRODUCT,'19','015',2025,price_policy='state',allow_national=True)
        self.assertIsNone(result['county_yield']['value'])
        self.assertTrue(result['national_yield_fallback'])
        self.assertEqual(result['yield_used']['geography'],{'agg_level_desc':'NATIONAL'})
        self.assertEqual(result['yield_used']['query']['year'],'2025')
        self.assertFalse(result['national_price_fallback'])
        self.assertEqual(result['price']['geography']['agg_level_desc'],'STATE')
        self.assertIsNone(benchmarks(MissingLocalYield(),PRODUCT,'19','015',2025)['yield_used']['value'])

    def test_legacy_product_setting_cannot_select_a_production_subgroup(self):
        client=ExampleClient()
        benchmarks(client,{**PRODUCT,'prodn_practice_desc':'SUBGROUP'},'19','015',2025)
        self.assertTrue(client.queries)
        self.assertEqual({query['prodn_practice_desc'] for query in client.queries}, {'ALL PRODUCTION PRACTICES'})

    def test_heat_without_exceedance_is_one_na_notice(self):
        source=[{'hazard':'heat','period':day,'exposed_m2':0,'mapped_coverage_m2':100,'crop_area_m2':100} for day in ['2025-06-01','2025-06-02']]
        rows=[{'hazard':'heat','crop':'Example','exposed_acres':0,'valuation_year':2025}]*2
        report=compact_heat_report(rows,source)
        self.assertEqual(len(report),1);self.assertEqual(report[0]['result'],'N/A')
        self.assertIsNone(report[0]['exposed_acres'])
        source[0]['mapped_coverage_m2']=0
        self.assertEqual(compact_heat_report(rows,source),rows)

    def test_county_price_preferred_when_compatible(self):
        client=ExampleClient();b=benchmarks(client,PRODUCT,'19','015',2025)
        self.assertEqual(b['price']['geography']['agg_level_desc'],'COUNTY')
        self.assertFalse(b['state_price_fallback'])
        self.assertFalse(any(q['agg_level_desc']=='STATE' and q['statisticcat_desc']=='PRICE RECEIVED' for q in client.queries))

    def test_county_price_missing_retains_gap_with_state_fallback(self):
        b=benchmarks(ExampleClient('COUNTY'),PRODUCT,'19','015',2025)
        self.assertIsNone(b['county_price']['value'])
        self.assertIn('withheld',b['county_price']['status'])
        self.assertEqual(b['price']['geography']['agg_level_desc'],'STATE')
        self.assertTrue(b['state_price_fallback'])

    def test_multi_county_one_state_needs_no_county_allocation(self):
        counties=gpd.GeoDataFrame({'STATEFP':['19','19'],'COUNTYFP':['001','003']},geometry=[box(0,0,10,10),box(10,0,20,10)],crs=5070)
        states,policy=valuation_geographies(counties,box(0,0,20,10))
        self.assertTrue(policy);self.assertEqual(len(states),1)
        portions,gap=split_acres({'exposed_acres':7},states,box(0,0,20,10),None)
        self.assertIsNone(gap);self.assertEqual(portions[0][1],7)
        client=ExampleClient();b=benchmarks(client,PRODUCT,'19',None,2025)
        self.assertFalse(b['state_yield_fallback'])
        self.assertTrue(all(q['agg_level_desc']=='STATE' for q in client.queries))
        self.assertEqual(b['county_yield']['status'],'not_requested_multi_county_aoi_state_policy')

    def test_multi_state_retains_state_split(self):
        counties=gpd.GeoDataFrame({'STATEFP':['19','20'],'COUNTYFP':['001','003']},geometry=[box(0,0,10,10),box(10,0,20,10)],crs=5070)
        states,policy=valuation_geographies(counties,box(0,0,20,10))
        self.assertTrue(policy);self.assertEqual(len(states),2)
        portions,gap=split_acres({'exposed_acres':7},states,box(0,0,20,10),None)
        self.assertEqual(portions,[]);self.assertIsNotNone(gap)

    def test_missing_key_reused_and_secret_never_in_error_audit(self):
        client=QuickStats(Path(__file__).parent,key='')
        query={'unit_desc':'TEST FIXTURE UNIT'}
        self.assertEqual(client.get(query)['error'],'NASS_API_KEY unavailable')
        client.get(query);self.assertEqual(len(client.audit),1)
        def fail(url,timeout):raise RuntimeError('EXAMPLE_SECRET in request URL')
        client=QuickStats(Path(__file__).parent,key='EXAMPLE_SECRET',opener=fail)
        client.get(query)
        self.assertNotIn('EXAMPLE_SECRET',json.dumps(client.audit))
        with self.assertRaises(ValueError):client.get({'key':'forbidden'})

    def test_local_api_credential_and_environment_override(self):
        with patch.dict('os.environ', {'NASS_API_KEY': ''}):
            with patch('exposed_value.KEY_FILE') as key_file:
                key_file.read_text.return_value='LOCAL_TEST_KEY\n'
                self.assertEqual(QuickStats(Path(__file__).parent).key,'LOCAL_TEST_KEY')
                with patch.dict('os.environ', {'NASS_API_KEY': 'ENV_TEST_KEY'}):
                    self.assertEqual(QuickStats(Path(__file__).parent).key,'ENV_TEST_KEY')

    def test_automatic_lookup_retains_exact_saved_benchmark(self):
        api=ExampleClient('COUNTY')
        api.public_fallback=ExampleClient()
        result=benchmarks(api,PRODUCT,'19','015',2025,price_policy='state')
        self.assertEqual(result['yield_used']['value'],50)
        self.assertEqual(result['yield_used']['geography']['agg_level_desc'],'COUNTY')
        self.assertEqual(result['yield_used']['lookup_backend'],'saved_public_usda_record')
        self.assertEqual(len(api.public_fallback.queries),1)

    def test_units_and_state_fallback_preserve_county_gap(self):
        b=benchmarks(ExampleClient('COUNTY'),PRODUCT,'19','015',2025)
        self.assertIsNone(b['county_yield']['value']);self.assertTrue(b['state_yield_fallback'])
        self.assertEqual(b['yield_used']['unit'],'BU / ACRE');self.assertEqual(b['price']['unit'],'$ / BU')
        self.assertEqual(b['yield_used']['value']*b['price']['value'],500)

    def test_price_retained_if_both_yields_missing(self):
        class NoYield(ExampleClient):
            def get(self,p):
                r=super().get(p)
                if p['statisticcat_desc']=='YIELD':r['data'][0]['Value']='(D)'
                return r
        b=benchmarks(NoYield(),PRODUCT,'19','015',2025)
        self.assertIsNone(b['yield_used']['value']);self.assertEqual(b['price']['value'],10)

    def test_partial_weighting_not_average_of_county_benchmarks(self):
        r=aggregate([{'acres':10,'value_per_acre':100},{'acres':30,'value_per_acre':200},{'acres':10,'value_per_acre':None}],50)
        self.assertEqual(r['valued_acres'],40);self.assertEqual(r['unvalued_acres'],10)
        self.assertEqual(r['exposed_crop_value_usd'],7000);self.assertEqual(r['benchmark_crop_value_per_acre'],175)
        self.assertEqual(r['valuation_status'],'partial_total')
        self.assertIsNone(aggregate([{'acres':50,'value_per_acre':None}],50)['exposed_crop_value_usd'])

    def test_multicounty_requires_geometry(self):
        counties=gpd.GeoDataFrame({'STATEFP':['01','02'],'COUNTYFP':['001','003']},geometry=[box(0,0,10,10),box(10,0,20,10)],crs=5070)
        row={'exposed_acres':100/4046.8564224}
        p,reason=split_acres(row,counties,box(0,0,20,10),None)
        self.assertEqual(p,[]);self.assertIn('no spatial',reason)
        p,reason=split_acres(row,counties,box(0,0,20,10),box(5,0,15,10))
        self.assertIsNone(reason);self.assertEqual(len(p),2)
        self.assertAlmostEqual(sum(a for _,a in p),row['exposed_acres'])

    def test_wrong_units_and_conflicting_series_rejected(self):
        class Bad(ExampleClient):
            def get(self,p):
                r=super().get(p);r['data'][0]['unit_desc']='TONS / ACRE';return r
        b=benchmarks(Bad(),PRODUCT,'19','015',2025)
        self.assertIsNone(b['price']['value']);self.assertIsNone(b['yield_used']['value'])
        class Duplicate(ExampleClient):
            def get(self,p):
                r=super().get(p)
                r['data'].append({**r['data'][0],'Value':'10.0000000000000001'})
                return r
        result=benchmarks(Duplicate(),PRODUCT,'19','015',2025)
        self.assertEqual(result['price']['status'],'ambiguous_series')
        self.assertEqual(result['yield_used']['status'],'ambiguous_series')

    def test_equal_prices_retain_metadata_and_sources(self):
        class DuplicatePrices(ExampleClient):
            def get(self,p):
                r=super().get(p)
                if p['statisticcat_desc']=='PRICE RECEIVED':
                    record=r['data'][0]
                    record.update(Value='12.90',source_table='Published table',_source_csv_files=['official.csv'])
                    r['data'].append({**record,'Value':'12.9','source_table':'Saved export',
                                      '_source_csv_files':['export.csv']})
                return r
        price=benchmarks(DuplicatePrices(),PRODUCT,'19','015',2025)['price']
        self.assertEqual(price['value'],12.9)
        self.assertIn('Metadata differs',price['benchmark_note'])
        self.assertEqual(price['differing_metadata_fields'],['source_table'])
        self.assertEqual(len(price['matching_source_records']),2)
        self.assertEqual(price['source_csv_files'],['official.csv','export.csv'])

if __name__=='__main__':unittest.main()
