"""Synthetic crop-area fixture; not project evidence."""
import csv
import unittest
import geopandas as gpd
import numpy as np
import rasterio
from rasterio.transform import from_origin
from shapely.geometry import box
from crops import summarize
from test_data_prep import fixture_directory


class CropInventoryTests(unittest.TestCase):
    def test_partial_pixel_area_and_pasture_exclusion(self):
        with fixture_directory() as folder:
            source, metadata = folder/'crop.tif', folder/'metadata.xml'
            metadata.write_text('<root>Entity and Attribute Detail Citation: "1" Corn &gt; "176" Grassland/Pasture &gt;</root>')
            with rasterio.open(source,'w',driver='GTiff',height=1,width=2,count=1,dtype='uint8',crs=5070,transform=from_origin(0,10,10,10)) as ds:
                ds.write(np.array([[1,176]],dtype='uint8'),1)
            aoi = gpd.GeoDataFrame(geometry=[box(5,0,20,10)],crs=5070)
            result = summarize(source,metadata,aoi,folder,2025)
            self.assertEqual(result['crop_type_count'],1)
            self.assertAlmostEqual(result['total_crop_area_m2'],50)
            self.assertAlmostEqual(result['valid_raster_footprint_m2'],150)
            self.assertAlmostEqual(result['crop_types'][0]['pct_aoi'],100/3)
            self.assertEqual(result['crop_types'][0]['crop_name'],'Corn')
            with (folder/'crop_summary.csv').open(newline='', encoding='utf-8') as stream:
                row = next(csv.DictReader(stream))
            self.assertFalse({'raster_source', 'classification_source', 'source'} & row.keys())
            self.assertEqual(list(row), ['crop_code','crop_name','crop_year','area_acres','pct_of_crops'])
            self.assertAlmostEqual(float(row['pct_of_crops']), 100)
            self.assertEqual(result['sources']['prepared_raster'], str(source))
            summarize(source, metadata, aoi, folder, 2025, source_citation={'provider': 'Explicit source'})
            with (folder/'crop_summary.csv').open(newline='', encoding='utf-8') as stream:
                row = next(csv.DictReader(stream))
            self.assertEqual(row['source'], 'Explicit source')


if __name__ == '__main__':
    unittest.main()
