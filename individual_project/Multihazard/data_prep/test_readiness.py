"""Synthetic encoding evidence: reject guesses, normalize once, preserve masks."""
from contextlib import contextmanager
from pathlib import Path
import shutil
from uuid import uuid4
import unittest
import numpy as np
import rasterio
from rasterio.transform import from_origin
from readiness import depth_ready,hail_decision_request,mesh_ready,sha


@contextmanager
def folder():
    base=Path(__file__).resolve().parent;path=base/('.test_ready_'+uuid4().hex);path.mkdir()
    try:yield path
    finally:
        assert path.resolve().parent==base and path.name.startswith('.test_ready_')
        shutil.rmtree(path)


class ReadinessTests(unittest.TestCase):
    def test_hail_decision_reports_missing_dates_and_retrieval_reason(self):
        first={'event_utc_date':'2025-03-14','mesh_window_end_utc':'2025-03-15T00:00:00+00:00','expected_filename':'march15.grib2.gz'}
        second={'event_utc_date':'2025-04-23','mesh_window_end_utc':'2025-04-24T00:00:00+00:00','expected_filename':'april24.grib2.gz'}
        discovery={'status':'local_report_dates_found','events':[first,second],'issues':[],
                   'retrievals':[{'event_utc_date':'2025-04-23','reason':'Connection refused'}]}
        checks={'status':'needs_review','events':[{'event_utc_date':'2025-03-14','status':'ready'}]}
        decision=hail_decision_request(discovery,checks)
        self.assertEqual(decision['verified_event_dates'],['2025-03-14'])
        self.assertEqual(decision['unresolved_events'],[{**second,'reason':'Connection refused'}])
        self.assertIsNone(hail_decision_request(discovery,{'status':'ready'}))

    def test_mesh_date_product_units_and_missing_codes_owned_by_agent1(self):
        with folder() as root:
            path=root/'mesh.tif'
            with rasterio.open(path,'w',driver='GTiff',width=3,height=1,count=1,dtype='float32',crs=5070,
                transform=from_origin(0,1,1,1)) as ds:
                ds.write(np.array([[-1,-3,25.4]],dtype='float32'),1)
                ds.update_tags(1,GRIB_UNIT='[mm]',GRIB_ELEMENT='MESHMax1440min',GRIB_VALID_TIME='1751414400')
            event={'event_utc_date':'2025-07-01','mesh_window_end_utc':'2025-07-02T00:00:00+00:00','reports':[]}
            record={'source':str(path),'output':str(path)}
            contract=mesh_ready(record,event);self.assertEqual(contract['status'],'ready')
            with rasterio.open(record['output']) as ds:
                self.assertEqual(ds.units,('mm',));self.assertEqual(ds.read(1,masked=True).mask.tolist(),[[True,True,False]])
            with self.assertRaisesRegex(ValueError,'valid time'):
                mesh_ready({'source':str(path),'output':str(path)},{**event,'mesh_window_end_utc':'2025-07-03T00:00:00+00:00'})

    def test_units_alone_do_not_approve_encoding(self):
        self.assertEqual(depth_ready({'output':'not_read','prepared_units':['ft']},None)['status'],'needs_review')

    def test_conversion_evidence_mask_and_idempotent_resume(self):
        with folder() as root:
            path=root/'raw.tif'
            with rasterio.open(path,'w',driver='GTiff',width=3,height=1,count=1,dtype='float32',crs=5070,
                nodata=-9999,transform=from_origin(0,1,1,1)) as ds:ds.write(np.array([[0,10,-9999]],dtype='float32'),1)
            record={'source':str(path),'output':str(path),'prepared_units':['m'],'depth_unit_metadata':{'units':'m'}}
            declaration={'reviewed':True,'source_sha256':sha(path),'raw_scale':.1,'raw_offset':0,'physical_units':'m',
                'evidence':'SYNTHETIC encoding fixture','background_definition':'zero dry; -9999 missing','scenario':'SYNTHETIC scenario',
                'zero_is_valid':True,'missing_raw_values':[-9999]}
            contract=depth_ready(record,declaration);self.assertEqual(contract['status'],'ready')
            with rasterio.open(record['output']) as ds:
                self.assertEqual(ds.units,('ft',));self.assertAlmostEqual(float(ds.read(1)[0,1]),1/.3048,places=5)
                self.assertFalse(ds.read(1,masked=True).mask[0,0])
                self.assertTrue(ds.read(1,masked=True).mask[0,2])
            record['preparation_readiness']=contract;output=record['output']
            self.assertEqual(depth_ready(record,declaration),contract);self.assertEqual(output,record['output'])
            bad={**declaration,'source_sha256':'wrong'}
            self.assertEqual(depth_ready({'source':str(path),'output':str(path)},bad)['status'],'needs_review')
            raw={'source':str(path),'output':str(path)}
            feet={**declaration,'physical_units':'ft','zero_is_valid':False,'background_definition':'zero unknown'}
            converted=depth_ready(raw,feet)
            self.assertEqual(converted['canonical_units'],'ft')
            self.assertAlmostEqual(converted['raw_scale_to_feet'],.1)
            with rasterio.open(raw['output']) as ds:
                values=ds.read(1,masked=True)
                self.assertEqual(values.mask.tolist(),[[True,False,True]])
                self.assertAlmostEqual(float(values[0,1]),1,places=6)


if __name__=='__main__':unittest.main()
