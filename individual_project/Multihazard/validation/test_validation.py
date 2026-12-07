"""Synthetic known truth; deliberately corrupt cases must fail validation."""
import json
from pathlib import Path
from uuid import uuid4
import shutil
import unittest
import geopandas as gpd
from shapely.geometry import box
from run import coverage,check_parts,ACRE,geometry


class ValidationTests(unittest.TestCase):
    def test_aoi_geometry_and_county_selection_need_no_code_changes(self):
        base=Path(__file__).resolve().parent;folder=base/('.test_aoi_'+uuid4().hex);folder.mkdir()
        try:
            path=folder/'boundaries.gpkg'
            gpd.GeoDataFrame({'ID':['farm','county']},geometry=[box(0,0,1,1),box(10,0,20,10)],crs=5070).to_file(path,driver='GPKG')
            self.assertAlmostEqual(geometry(path,field='ID',value='farm').area,1)
            self.assertAlmostEqual(geometry(path,field='ID',value='county').area,100)
            self.assertAlmostEqual(geometry(path).area,101)
            with self.assertRaises(ValueError):geometry(path,field='ID',value='absent')
        finally:
            assert folder.resolve().parent==base and folder.name.startswith('.test_aoi_')
            shutil.rmtree(folder)

    def test_partial_dollars_and_wrong_state_are_detected(self):
        counties=gpd.GeoDataFrame({'STATEFP':['19','20'],'COUNTYFP':['001','003']},geometry=[box(0,0,10,10),box(10,0,20,10)],crs=5070)
        def benchmark(stat,geo,unit,value):
            query={'year':'2025','statisticcat_desc':stat,'reference_period_desc':'YEAR' if stat=='YIELD' else 'MARKETING YEAR',
                   'prodn_practice_desc':'ALL PRODUCTION PRACTICES'}
            return {'value':value,'unit':unit,'query':query,'geography':geo,'source_record':{**query,'Value':str(value)}}
        y=benchmark('YIELD',{'agg_level_desc':'COUNTY','state_ansi':'19','county_ansi':'001'},'BU / ACRE',50)
        p=benchmark('PRICE RECEIVED',{'agg_level_desc':'STATE','state_ansi':'19'},'$ / BU',10)
        parts=[{'state_fips':'19','county_fips':'001','acres':100/ACRE,'value_per_acre':500,'yield_used':y,'price':p},
               {'state_fips':'20','county_fips':'003','acres':100/ACRE,'value_per_acre':None}]
        row={'crop_code':'5','exposed_acres':200/ACRE,'valued_acres':100/ACRE,'unvalued_acres':100/ACRE,
            'valuation_status':'valued','exposed_crop_value_usd':50000/ACRE,'benchmark_crop_value_per_acre':500,'geographic_benchmarks_json':json.dumps(parts)}
        self.assertIn('partial dollar total not labeled',check_parts(row,counties,box(0,0,20,10),2025,{}))
        row['valuation_status']='partial_total';self.assertEqual(check_parts(row,counties,box(0,0,20,10),2025,{}),[])
        parts[0]['price']['geography']['state_ansi']='20';row['geographic_benchmarks_json']=json.dumps(parts)
        self.assertIn('benchmark state mismatch',check_parts(row,counties,box(0,0,20,10),2025,{}))

    def test_unknown_and_verified_zero_are_different(self):
        base={'crop_area_m2':100,'exposed_m2':0,'mapped_coverage_m2':None}
        unknown=coverage(base);self.assertEqual(unknown['unassessed_crop_acres'],100/ACRE)
        self.assertEqual(unknown['zero_exposure_status'],'unknown_outside_assessed_area')
        self.assertEqual(coverage({**base,'mapped_coverage_m2':100})['zero_exposure_status'],'verified_zero_within_assessed_area')

    def test_partial_coverage_denominators(self):
        result=coverage({'crop_area_m2':100,'exposed_m2':20,'mapped_coverage_m2':40})
        self.assertEqual(result['pct_of_all_crop_type'],20)
        self.assertEqual(result['pct_of_assessed_crop'],50)
        self.assertAlmostEqual(result['assessed_crop_acres']+result['unassessed_crop_acres'],100/ACRE)

    def test_cross_state_partitions_and_bad_partial_label(self):
        counties=gpd.GeoDataFrame({'STATEFP':['19','20'],'COUNTYFP':['001','003']},geometry=[box(0,0,10,10),box(10,0,20,10)],crs=5070)
        row={'crop_code':'5','exposed_acres':200/ACRE,'valued_acres':0,'unvalued_acres':200/ACRE,'valuation_status':'unavailable',
            'exposed_crop_value_usd':'','geographic_benchmarks_json':json.dumps([{'state_fips':'19','county_fips':'001','acres':100/ACRE,'value_per_acre':None},
                {'state_fips':'20','county_fips':'003','acres':100/ACRE,'value_per_acre':None}])}
        self.assertEqual(check_parts(row,counties,box(0,0,20,10),2025,{}),[])
        parts=json.loads(row['geographic_benchmarks_json']);parts[0]['county_fips']='999';row['geographic_benchmarks_json']=json.dumps(parts)
        self.assertIn('valuation geography is absent from AOI counties',check_parts(row,counties,box(0,0,20,10),2025,{}))


if __name__=='__main__':unittest.main()
