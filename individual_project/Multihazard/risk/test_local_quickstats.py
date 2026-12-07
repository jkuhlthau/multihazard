"""Synthetic official-layout CSV fixtures; no network calls or USDA observations."""
from contextlib import contextmanager
from pathlib import Path
import csv
import shutil
import unittest
from unittest.mock import patch
from uuid import uuid4
from local_quickstats import LocalQuickStats
from exposed_value import benchmarks

PRODUCT={'commodity_desc':'SOYBEANS','class_desc':'ALL CLASSES','util_practice_desc':'ALL UTILIZATION PRACTICES','production_unit':'BU'}

@contextmanager
def files(rows):
    path=Path(__file__).resolve().parent/('.test_local_'+uuid4().hex);path.mkdir()
    try:
        with (path/'synthetic_official_layout.csv').open('w',newline='') as stream:
            w=csv.DictWriter(stream,fieldnames=list(rows[0]));w.writeheader();w.writerows(rows)
        yield path
    finally:
        assert path.resolve().parent==Path(__file__).resolve().parent and path.name.startswith('.test_local_')
        shutil.rmtree(path)

def row(stat,geo,value,period=None,unit=None):
    return {'Program':'SURVEY','Year':'2025','Period':period or ('YEAR' if stat=='YIELD' else 'MARKETING YEAR'),
        'Week Ending':'','Geo Level':geo,'State':'IOWA','State ANSI':'19','County':'BOONE' if geo=='COUNTY' else '',
        'County ANSI':'015' if geo=='COUNTY' else '','Commodity':'SOYBEANS',
        'Data Item':f'SOYBEANS - {stat}, MEASURED IN '+(unit or ('BU / ACRE' if stat=='YIELD' else '$ / BU')),
        'Domain':'TOTAL','Domain Category':'NOT SPECIFIED','Value':value}

class LocalCSVTests(unittest.TestCase):
    def test_offline_units_sources_reuse(self):
        with files([row('YIELD','COUNTY','60'),row('PRICE RECEIVED','STATE','10')]) as folder:
            with patch('urllib.request.urlopen',side_effect=AssertionError('Network forbidden')):
                client=LocalQuickStats(folder)
                b=benchmarks(client,PRODUCT,'19','015',2025,price_policy='state')
                self.assertEqual(b['yield_used']['value']*b['price']['value'],600)
                self.assertEqual(b['price']['source_csv_files'],[str(folder/'synthetic_official_layout.csv')])
                count=len(client.audit);benchmarks(client,PRODUCT,'19','015',2025,price_policy='state');self.assertEqual(len(client.audit),count)
                self.assertIsNone(client.key)

    def test_wrong_period_units_and_national_prices_not_substituted(self):
        with files([row('YIELD','COUNTY','60'),row('PRICE RECEIVED','STATE','10',period='YEAR'),row('PRICE RECEIVED','NATIONAL','12'),row('PRICE RECEIVED','STATE','8',unit='$ / TON')]) as folder:
            b=benchmarks(LocalQuickStats(folder),PRODUCT,'19','015',2025,price_policy='state')
            self.assertEqual(b['yield_used']['value'],60);self.assertIsNone(b['price']['value'])

    def test_suppressed_yield_retains_price(self):
        with files([row('YIELD','COUNTY','(D)'),row('PRICE RECEIVED','STATE','10')]) as folder:
            b=benchmarks(LocalQuickStats(folder),PRODUCT,'19','015',2025,price_policy='state')
            self.assertIsNone(b['yield_used']['value']);self.assertEqual(b['price']['value'],10)

    def test_conflicting_observations_are_ambiguous(self):
        with files([row('YIELD','COUNTY','60'),row('YIELD','COUNTY','65'),row('PRICE RECEIVED','STATE','10')]) as folder:
            b=benchmarks(LocalQuickStats(folder),PRODUCT,'19','015',2025,price_policy='state')
            self.assertEqual(b['county_yield']['status'],'ambiguous_series')


if __name__=='__main__':unittest.main()
