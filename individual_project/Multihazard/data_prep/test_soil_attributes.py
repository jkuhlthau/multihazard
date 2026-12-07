"""Attribute join fixtures; no synthetic data are written into project outputs."""
import unittest
import pandas as pd
from soil_attributes import crop_rating_coverage, join_properties


class SoilAttributeTests(unittest.TestCase):
    def test_crop_rating_coverage_distinguishes_blank_ratings_from_missing_keys(self):
        spatial=pd.DataFrame({'MUKEY':['1','2',None,'3'],'area_acres':[2.,3.,4.,1.]})
        properties=pd.DataFrame({'MUKEY':['1','3'],'drclassdcd':[None,'Well drained'],'aws0100wta':[None,0.]})
        coverage=crop_rating_coverage(join_properties(spatial,properties),12.)
        self.assertEqual(coverage['crop_acres_outside_soil_map'],2.)
        self.assertEqual(coverage['crop_acres_without_mapunit_key'],4.)
        self.assertEqual(coverage['crop_acres_with_unmatched_mapunit_key'],3.)
        self.assertEqual(coverage['ratings']['drclassdcd']['matched_without_rating_crop_acres'],2.)
        self.assertEqual(coverage['ratings']['aws0100wta']['rated_crop_acres'],1.)

    def test_missing_rating_and_unmatched_key_are_preserved(self):
        spatial=pd.DataFrame({'MUKEY':['1','2']})
        properties=pd.DataFrame({'MUKEY':['1'],'drclassdcd':[None],'wtdepannmin':[0]})
        joined=join_properties(spatial,properties)
        self.assertEqual(len(joined),2)
        self.assertTrue(joined.drclassdcd.isna().all())
        self.assertEqual(joined.loc[0,'wtdepannmin'],0)
        self.assertTrue(pd.isna(joined.loc[1,'wtdepannmin']))
        self.assertEqual(str(joined.loc[1,'attribute_join_status']),'left_only')

    def test_duplicate_property_key_cannot_multiply_area(self):
        with self.assertRaises(pd.errors.MergeError):
            join_properties(pd.DataFrame({'MUKEY':['1']}),pd.DataFrame({'MUKEY':['1','1']}))


if __name__=='__main__':
    unittest.main()
