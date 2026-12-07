"""Small geospatial fixtures exercise mask preservation and CRS refusal."""
from contextlib import contextmanager
import unittest
import json
from uuid import uuid4
from pathlib import Path
from prepare import raster, vector, write_json, load_aoi, apply_depth_unit_metadata, netcdf
import pandas as pd
import xarray as xr
import geopandas as gpd
import numpy as np
import rasterio
from rasterio.transform import from_origin
from shapely.geometry import box


@contextmanager
def fixture_directory():
    # tempfile's restrictive Windows ACL can block GDAL even in the workspace.
    root = Path(__file__).resolve().parent
    temp = root / ("fixture_" + uuid4().hex)
    temp.mkdir()
    try:
        yield temp
    finally:
        assert temp.resolve().parent == root
        for file in temp.iterdir():
            file.unlink()
        temp.rmdir()


class RasterPreparationTests(unittest.TestCase):
    def test_extra_temperature_months_are_preserved(self):
        with fixture_directory() as temp:
            dates=pd.date_range('2025-05-01','2025-09-30')
            values=np.full((len(dates),3,3),30,dtype='float32')
            ds=xr.Dataset({name:(('time','lat','lon'),values) for name in ['tmax','tmin','tavg','prcp']},
                coords={'time':dates,'lat':[39.98,40,40.02],'lon':[-100.02,-100,-99.98]})
            ds.lat.attrs['units']='degrees_north';ds.lon.attrs['units']='degrees_east'
            for name in ds.data_vars:ds[name].attrs['units']='millimeter' if name=='prcp' else 'degree_Celsius'
            ds.to_netcdf(temp/'source.nc')
            record={'crop_year':2025,'analysis_months':[6,7,8],'issues':[]}
            netcdf(temp/'source.nc',temp/'prepared.nc',gpd.GeoDataFrame(geometry=[box(-100.01,39.99,-99.99,40.01)],crs=4326),record)
            with xr.open_dataset(temp/'prepared.nc') as prepared:
                self.assertEqual(prepared.sizes['time'],len(dates))
                self.assertEqual(str(prepared.time.values[0])[:10],'2025-05-01')
                self.assertEqual(str(prepared.time.values[-1])[:10],'2025-09-30')
            self.assertEqual(record['issues'],[])

    def test_cited_unit_annotation_preserves_values_and_scaling(self):
        with fixture_directory() as temp:
            path=temp/'prepared.tif'
            values=np.array([[1.,-9999.]],dtype='float32')
            with rasterio.open(path,'w',driver='GTiff',width=2,height=1,count=1,dtype='float32',crs=5070,nodata=-9999,transform=from_origin(0,10,10,10)) as ds:
                ds.write(values,1)
            r={'scales':[1.],'offsets':[0.],'issues':[]}
            apply_depth_unit_metadata(path,r,{'units':'ft','source_url':'https://example.org/test-only','basis':'synthetic fixture','encoding_status':'unresolved'})
            with rasterio.open(path) as ds:
                self.assertEqual(ds.units,('ft',))
                np.testing.assert_array_equal(ds.read(1),values)
                self.assertEqual(ds.read(1,masked=True).count(),1)
                self.assertEqual(ds.scales,(1.,))

    def test_raster_outside_aoi_does_not_produce_clip_or_zero_exposure(self):
        with fixture_directory() as temp:
            source,target=temp/'source.tif',temp/'clip.tif'
            with rasterio.open(source,'w',driver='GTiff',width=2,height=2,count=1,dtype='uint8',crs=5070,transform=from_origin(0,20,10,10)) as ds:
                ds.write(np.ones((2,2),dtype='uint8'),1)
            aoi=gpd.GeoDataFrame(geometry=[box(100,100,120,120)],crs=5070)
            record={'dataset':'test','issues':[]}
            raster(source,target,aoi,record)
            self.assertEqual(record['preparation_result'],'no_aoi_overlap')
            self.assertIsNone(record['depth_exposure_m2'])
            self.assertFalse(target.exists())

    def test_select_different_aoi_and_reject_unknown_identifier(self):
        with fixture_directory() as temp:
            source = temp/"boundaries.gpkg"
            gpd.GeoDataFrame({"GEOID": ["00001", "00002"]}, geometry=[box(-100,40,-99,41),box(-95,35,-94,36)], crs=4326).to_file(source, driver="GPKG")
            first = load_aoi(source, field="GEOID", value="00001")
            second = load_aoi(source, field="GEOID", value="00002")
            self.assertFalse(first.geometry.iloc[0].equals(second.geometry.iloc[0]))
            with self.assertRaisesRegex(ValueError, "AOI selection"):
                load_aoi(source, field="GEOID", value="missing")
            with self.assertRaisesRegex(ValueError, "both"):
                load_aoi(source, field="GEOID")

    def test_vector_clip_matches_analysis_aoi_after_projection(self):
        with fixture_directory() as temp:
            source, target = temp/"source.gpkg", temp/"clip.gpkg"
            aoi = gpd.GeoDataFrame(geometry=[box(-93.785, 41.976, -93.704, 42.057)], crs=4326)
            gpd.GeoDataFrame({"id": [1]}, geometry=[box(-94, 41, -93, 43)], crs=4326).to_file(source, driver="GPKG")
            record = {"dataset": "test", "issues": []}
            vector(source, target, aoi, record)
            clipped = gpd.read_file(target)
            self.assertEqual(clipped.crs.to_epsg(), 5070)
            self.assertLess(clipped.geometry.difference(aoi.to_crs(5070).geometry.union_all()).area.sum(), .01)

    def test_nonfinite_metadata_is_strict_json_null(self):
        with fixture_directory() as temp:
            target = temp / "metadata.json"
            write_json(target, {"fill": np.float64(np.nan), "count": np.int64(3)})
            self.assertEqual(json.loads(target.read_text()), {"fill": None, "count": 3})

    def test_zero_is_retained_and_source_missing_stays_masked(self):
        with fixture_directory() as temp:
            assert Path(temp).resolve().parent == Path(__file__).resolve().parent
            source, target = Path(temp)/"source.tif", Path(temp)/"clip.tif"
            with rasterio.open(source, "w", driver="GTiff", width=2, height=2,
                               count=1, dtype="float32", crs=5070, nodata=-9999,
                               transform=from_origin(0, 20, 10, 10)) as ds:
                ds.write(np.array([[0, -1], [5, -9999]], dtype="float32"), 1)
            aoi = gpd.GeoDataFrame(geometry=[box(0, 0, 20, 20)], crs=5070)
            r = {"dataset": "test", "issues": []}
            raster(source, target, aoi, r)
            self.assertEqual(r["bands"][0]["source_missing_or_nonfinite_inside_aoi"], 1)
            with rasterio.open(target) as ds:
                self.assertEqual(ds.read(1, masked=True).count(), 3)
                self.assertEqual(ds.read(1)[0, 0], 0)
                self.assertEqual(ds.read(1)[0, 1], -1)

    def test_missing_crs_is_not_guessed(self):
        with fixture_directory() as temp:
            assert Path(temp).resolve().parent == Path(__file__).resolve().parent
            source = Path(temp)/"source.tif"
            with rasterio.open(source, "w", driver="GTiff", width=2, height=2,
                               count=1, dtype="uint8", transform=from_origin(0, 20, 10, 10)) as ds:
                ds.write(np.ones((2, 2), dtype="uint8"), 1)
            aoi = gpd.GeoDataFrame(geometry=[box(0, 0, 20, 20)], crs=5070)
            with self.assertRaisesRegex(ValueError, "CRS missing"):
                raster(source, Path(temp)/"clip.tif", aoi, {"dataset": "test", "issues": []})


if __name__ == "__main__":
    unittest.main()
