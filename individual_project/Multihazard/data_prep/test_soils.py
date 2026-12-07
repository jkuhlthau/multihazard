"""Synthetic map-unit key fixtures; no soil-property values are fabricated."""
import unittest
import pandas as pd
import geopandas as gpd
import numpy as np
import rasterio
from rasterio.transform import from_origin
from shapely.geometry import box
from soils import subset_vat, mapunit_polygons
from test_data_prep import fixture_directory


class SoilTests(unittest.TestCase):
    def test_missing_lookup_is_reported(self):
        table=pd.DataFrame({'Value':[1],'MUKEY':['00001']})
        selected,missing=subset_vat(table,[1,2])
        self.assertEqual(missing,[2])
        self.assertEqual(selected.MUKEY.iloc[0],'00001')

    def test_duplicate_identifiers_are_rejected(self):
        table=pd.DataFrame({'Value':[1,1],'MUKEY':['a','b']})
        with self.assertRaisesRegex(ValueError,'Duplicate'):
            subset_vat(table,[1])

    def test_uint32_keys_and_partial_cell_areas_are_preserved(self):
        with fixture_directory() as temp:
            path=temp/'soil.tif'
            with rasterio.open(path,'w',driver='GTiff',width=2,height=1,count=1,dtype='uint32',crs=5070,nodata=0,transform=from_origin(0,30,30,30)) as ds:
                ds.write(np.array([[4000000000,12]],dtype='uint32'),1)
            lookup=pd.DataFrame({'Value':[4000000000,12],'MUKEY':['4000000000','00012']})
            aoi=gpd.GeoDataFrame(geometry=[box(15,0,60,30)],crs=5070)
            frame=mapunit_polygons(path,lookup,aoi)
            self.assertEqual(set(frame.MUKEY),{'4000000000','00012'})
            self.assertAlmostEqual(frame.area.sum(),1350)
            self.assertAlmostEqual(frame.loc[frame.raster_value.eq(4000000000)].area.sum(),450)


if __name__=='__main__':
    unittest.main()
