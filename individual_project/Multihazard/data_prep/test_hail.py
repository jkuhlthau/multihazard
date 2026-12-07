"""Synthetic fixtures only; these tests do not provide project event evidence."""
import io
import unittest
from unittest.mock import Mock
import geopandas as gpd
from shapely.geometry import box
from hail import discover, retrieve
from test_data_prep import fixture_directory


class HailTests(unittest.TestCase):
    def test_stormevents_fixed_offset_crosses_utc_midnight(self):
        with fixture_directory() as temp:
            path=temp/'StormEvents_details_example.csv'
            path.write_text('EVENT_ID,EVENT_TYPE,BEGIN_LAT,BEGIN_LON,BEGIN_DATE_TIME,END_DATE_TIME,CZ_TIMEZONE\n'
                '42,Hail,40,-100,7/1/2025 17:55,7/1/2025 18:05,CST-6\n'
                '43,Hail,10,-100,7/3/2025 12:00,7/3/2025 12:10,CST-6\n')
            report=discover([path],gpd.GeoDataFrame(geometry=[box(-101,39,-99,41)],crs=4326),2025)
            self.assertEqual(report['status'],'local_report_dates_found')
            self.assertEqual([e['event_utc_date'] for e in report['events']],['2025-07-01','2025-07-02'])
            self.assertEqual(report['events'][0]['reports'][0]['report_time_utc'],'2025-07-01T23:55:00+00:00')
            self.assertEqual(report['events'][0]['reports'][0]['event_id'],'42')
            self.assertEqual(report['events'][1]['expected_filename'],'MRMS_MESH_Max_1440min_00.50_20250703-000000.grib2.gz')

    def test_unknown_stormevents_timezone_is_not_assumed_utc(self):
        with fixture_directory() as temp:
            path=temp/'StormEvents_details_example.csv'
            path.write_text('EVENT_TYPE,BEGIN_LAT,BEGIN_LON,BEGIN_DATE_TIME,CZ_TIMEZONE\nHail,40,-100,7/1/2025 12:00,UNKNOWN\n')
            report=discover([path],gpd.GeoDataFrame(geometry=[box(-101,39,-99,41)],crs=4326),2025)
            self.assertEqual(report['events'],[])
            self.assertEqual(report['status'],'report_inspection_incomplete')

    def test_dates_come_from_local_hail_inside_aoi_only(self):
        with fixture_directory() as temp:
            file = temp/"reports.csv"
            file.write_text("VALID,LAT,LON,TYPETEXT\n202507012355,40,-100,HAIL\n202507020100,10,-100,HAIL\n202507030100,40,-100,SNOW\n")
            aoi = gpd.GeoDataFrame(geometry=[box(-101,39,-99,41)], crs=4326)
            report = discover([file], aoi, 2025)
            self.assertEqual(len(report['events']), 1)
            self.assertEqual(report['events'][0]['event_utc_date'], '2025-07-01')
            self.assertEqual(report['events'][0]['expected_filename'], 'MRMS_MESH_Max_1440min_00.50_20250702-000000.grib2.gz')
            self.assertEqual(report['events'][0]['reports'][0]['csv_row'], 2)

    def test_no_local_reports_does_not_invent_dates(self):
        aoi = gpd.GeoDataFrame(geometry=[box(-101,39,-99,41)], crs=4326)
        report = discover([], aoi, 2025)
        self.assertEqual(report['status'], 'no_local_report_files')
        self.assertEqual(report['events'], [])

    def test_empty_s3_listing_is_unavailable_not_a_substitute(self):
        with fixture_directory() as temp:
            event = {'event_utc_date':'2025-07-01','expected_filename':'example.grib2.gz',
                     's3_key':'CONUS/MESH_Max_1440min_00.50/20250702/example.grib2.gz'}
            opener = Mock(return_value=io.BytesIO(b'<ListBucketResult xmlns="http://s3.amazonaws.com/doc/2006-03-01/"></ListBucketResult>'))
            result = retrieve(event, temp, opener=opener)
            self.assertEqual(result['status'], 'mesh_not_available')
            self.assertEqual(opener.call_count, 1)
            opener = Mock(side_effect=TimeoutError('offline'))
            self.assertEqual(retrieve(event, temp, opener=opener)['status'], 'retrieval_failed')


if __name__ == '__main__':
    unittest.main()
