"""Synthetic geometry fixtures, not project evidence."""
import unittest
import geopandas as gpd
from shapely.geometry import box
from run import overlap, threshold_union, heat_masks, exposure_metrics, summarize_exposure
import numpy as np


class ExposureTests(unittest.TestCase):
    def test_total_crop_denominator_differs_from_crop_type(self):
        metrics = exposure_metrics(50,100,400)
        self.assertEqual(metrics['pct_crop_type_exposed'],50)
        self.assertEqual(metrics['pct_total_crop_area_exposed'],12.5)
        rows = [{'hazard':'test','period':'event','threshold':'any','exposed_m2':area,
                 'mapped_coverage_m2':None,'source_reference':'["fixture"]'} for area in [50,150]]
        summary = summarize_exposure(rows,400)[0]
        self.assertEqual(summary['pct_total_crop_area_exposed'],50)

    def test_heat_excludes_equality_and_missing_values(self):
        valid, hot = heat_masks(np.array([[35.,35.1,np.nan]]),35.)
        self.assertEqual(hot.tolist(),[[False,True,False]])
        self.assertEqual(valid.tolist(),[[True,True,False]])

    def setUp(self):
        self.crops = gpd.GeoDataFrame({'crop_code':[1], 'crop_area_m2':[100.]}, geometry=[box(0,0,10,10)], crs=5070)

    def test_fractional_overlap_does_not_count_whole_crop(self):
        result = overlap(self.crops, box(5,0,15,10))
        self.assertAlmostEqual(result.exposed_m2.sum(),50)

    def test_duplicate_and_cumulative_polygons_are_not_added(self):
        result = threshold_union({0:box(0,0,10,10),1:box(0,0,10,10)},0)
        self.assertAlmostEqual(overlap(self.crops,result).exposed_m2.sum(),100)
        high = threshold_union({0:box(0,0,10,10),1:box(5,0,10,10)},1)
        self.assertAlmostEqual(overlap(self.crops,high).exposed_m2.sum(),50)

    def test_absent_severity_geometry_is_empty_not_full_coverage(self):
        self.assertTrue(threshold_union({0:box(0,0,10,10)},1).is_empty)


if __name__ == '__main__':
    unittest.main()
