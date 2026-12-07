"""Prepare gNATSGO map-unit keys and crop joins; never invent soil properties."""
import csv
import hashlib
from pathlib import Path
import geopandas as gpd
import numpy as np
import pyogrio
import rasterio
from rasterio.features import shapes
from shapely.geometry import shape


def subset_vat(table, values):
    selected=table.loc[table.Value.isin(values)].copy()
    if selected.Value.duplicated().any():
        raise ValueError('Duplicate raster Value keys in soil lookup')
    selected['MUKEY']=selected.MUKEY.astype('string')
    missing=sorted(set(int(v) for v in values)-set(int(v) for v in selected.Value))
    return selected,missing


def mapunit_polygons(path, lookup, aoi):
    with rasterio.open(path) as src:
        data=src.read(1,masked=True);valid=~np.ma.getmaskarray(data)
        codes=np.unique(data.data[valid]);labels=np.zeros(data.shape,dtype='int32')
        labels[valid]=np.searchsorted(codes,data.data[valid])+1
        records=[{'raster_value':int(codes[int(value)-1]),'geometry':shape(geom)}
                 for geom,value in shapes(labels,mask=valid,transform=src.transform)]
        if not records:raise ValueError('No valid map-unit footprints')
        frame=gpd.GeoDataFrame(records,crs=src.crs).to_crs(5070)
    frame=gpd.clip(frame,aoi.to_crs(5070),keep_geom_type=True)
    frame=frame.loc[~frame.is_empty & (frame.area>0)].dissolve(by='raster_value').reset_index()
    frame=frame.merge(lookup[['Value','MUKEY']],left_on='raster_value',right_on='Value',how='left',validate='many_to_one').drop(columns='Value')
    frame['mapunit_area_m2']=frame.area
    return frame


def prepare_soils(source,target,aoi,record,raster_tool,write_json,crop_layer=None,attribute_database=None):
    record['value_semantics']='categorical_identifier'
    record['value_units']='Soil map-unit identifier; not a physical soil property or vulnerability score'
    raster_tool(source,target,aoi,record)
    if not record.get('output'):return
    folder=target.parent;package=source.parent
    vat=Path(str(source)+'.vat.dbf')
    with rasterio.open(target) as src:
        data=src.read(1,masked=True);codes=[int(v) for v in np.unique(data.compressed())]
    table=pyogrio.read_dataframe(vat,columns=['Value','MUKEY'])
    subset,missing=subset_vat(table,codes)
    lookup_path=folder/'mapunit_lookup.csv';subset.to_csv(lookup_path,index=False)
    units=mapunit_polygons(target,subset,aoi)
    polygons=folder/'soil_mapunits.gpkg';units.to_file(polygons,layer='soil_mapunits',driver='GPKG')
    units.assign(mapunit_area_acres=units.mapunit_area_m2/4046.8564224).drop(
        columns=['geometry','mapunit_area_m2']).to_csv(folder/'mapunit_area.csv',index=False)
    summary={'status':'mapunit_geometry_prepared_properties_unavailable','mapunit_count':len(units),
        'missing_lookup_values':missing,'mapunit_lookup':str(lookup_path),'mapunit_polygons':str(polygons),
        'mapunit_area_m2':float(units.area.sum()),'aoi_area_m2':float(aoi.to_crs(5070).area.sum()),
        'source_release_label':package.name,'release_date_statement':(package/'_ReadMe.txt').read_text().splitlines()[0],
        'crop_year':record['crop_year'],'temporal_status':'Soil-data release differs from crop year; historical applicability requires review',
        'soil_property_status':'No accompanying soil-property GeoPackage/database found in downloaded raster package',
        'required_for_vulnerability':['Matching-release gNATSGO attribute database keyed by MUKEY',
            'Documented drainage and hydrologic attributes, with component aggregation method',
            'Available water storage/capacity with specified depth interval and units',
            'Hydraulic conductivity and soil texture with depth interval and units, if required by chosen model',
            'A sourced model describing how soil covariates affect crop response; no arbitrary scores'],
        'citations':{'raster':str(source),'raster_attribute_table':str(vat),'readme':str(package/'_ReadMe.txt'),
            'readme_sha256':hashlib.sha256((package/'_ReadMe.txt').read_bytes()).hexdigest(),
            'documentation_url':'https://www.nrcs.usda.gov/resources/data-and-reports/gridded-national-soil-survey-geographic-database-gnatsgo',
            'retrieval_note':'Local supplied files reused; original download URL/time not supplied. Documentation URL is not a claimed data download.'},
        'limitations':['Map units can contain multiple soil components; a raster key is not a field measurement.',
            'Native 30 m soil information is not downscaled to the 10 m CDL grid.']}
    if missing:record['issues'].append(f'{len(missing)} raster codes lack a MUKEY lookup')
    # Survey/source raster is context, not a soil property.
    survey=package/'SARASTER_30m_CONUS_2027.tif'
    if survey.exists():
        sr={'dataset':'gnatsgo_survey','issues':[],'value_semantics':'categorical_identifier'}
        survey_target=folder/'survey_area_ids.tif';raster_tool(survey,survey_target,aoi,sr)
        if sr.get('output'):
            with rasterio.open(survey_target) as src: survey_codes=np.unique(src.read(1,masked=True).compressed())
            survey_table=pyogrio.read_dataframe(str(survey)+'.vat.dbf')
            subset_survey=survey_table.loc[survey_table.Value.isin(survey_codes)]
            subset_survey.to_csv(folder/'survey_area_lookup.csv',index=False)
            summary['survey_source_context']=subset_survey.to_dict('records')
            summary['survey_raster_metadata']=sr
    if crop_layer:
        crops=gpd.read_file(crop_layer).to_crs(5070)
        overlay=gpd.overlay(crops[['crop_code','crop_name','geometry']],units[['raster_value','MUKEY','geometry']],how='intersection',keep_geom_type=True)
        overlay['area_m2']=overlay.area;overlay['area_acres']=overlay.area_m2/4046.8564224
        overlay.to_file(folder/'crop_soil_overlap.gpkg',layer='crop_soil_mapunits',driver='GPKG')
        grouped=overlay.drop(columns='geometry').groupby(['crop_code','crop_name','raster_value','MUKEY'],dropna=False)[['area_m2','area_acres']].sum().reset_index()
        grouped.drop(columns='area_m2').to_csv(folder/'crop_soil_area.csv',index=False)
        total=float(crops.area.sum());covered=float(overlay.area.sum())
        if covered>total+.01:raise ValueError('Crop-soil overlap exceeds crop area')
        summary['crop_coverage']={'crop_area_m2':total,'soil_overlap_m2':covered,'outside_soil_footprints_m2':max(0,total-covered),
            'missing_mukey_overlap_m2':float(overlay.loc[overlay.MUKEY.isna()].area.sum())}
        summary['crop_reference']={'crop_layer':str(crop_layer)}
    if attribute_database:
        if __package__:
            from .soil_attributes import crop_rating_coverage, read_attributes,join_properties,FIELDS
        else:
            from soil_attributes import crop_rating_coverage, read_attributes,join_properties,FIELDS
        properties,definitions,components,survey,missing_properties=read_attributes(attribute_database,subset.MUKEY)
        properties.to_csv(folder/'soil_properties.csv',index=False)
        components.to_csv(folder/'soil_components.csv',index=False)
        survey.to_csv(folder/'database_survey_dates.csv',index=False)
        write_json(folder/'soil_attribute_definitions.json',definitions.to_dict('records'))
        joined=join_properties(units,properties)
        joined['attribute_join_status']=joined.attribute_join_status.astype(str)
        joined.to_file(folder/'soil_properties.gpkg',layer='soil_properties',driver='GPKG')
        if (folder/'crop_soil_overlap.gpkg').exists():
            crop_units=gpd.read_file(folder/'crop_soil_overlap.gpkg')
            crop_properties=join_properties(crop_units,properties)
            crop_properties['attribute_join_status']=crop_properties.attribute_join_status.astype(str)
            summary['crop_rating_coverage']=crop_rating_coverage(
                crop_properties, summary['crop_coverage']['crop_area_m2'] / 4046.8564224)
            crop_properties.to_file(folder/'crop_soil_properties.gpkg',layer='crop_soil_properties',driver='GPKG')
            crop_properties.drop(columns=['geometry','area_m2']).to_csv(folder/'crop_soil_properties.csv',index=False)
            drainage=crop_properties.assign(drainage_class=crop_properties.drclassdcd.fillna('Unknown / not rated'))
            grouped=drainage.groupby(['crop_code','crop_name','drainage_class'],dropna=False)[['area_m2','area_acres']].sum().reset_index()
            totals=drainage.groupby('crop_code').area_m2.sum()
            grouped['pct_crop_soil_covered_area']=grouped.apply(lambda row:100*row.area_m2/totals.loc[row.crop_code],axis=1)
            grouped.drop(columns='area_m2').to_csv(folder/'crop_drainage_summary.csv',index=False)
            summary['handoff_artifacts'] = {
                name: str(folder/name) for name in (
                    'crop_soil_properties.csv', 'crop_drainage_summary.csv', 'crop_soil_properties.gpkg'
                )
            }
        summary['status']='soil_covariates_prepared_vulnerability_model_still_required'
        summary['soil_property_status']='AOI subset joined from local muaggatt; source aggregation retained'
        summary['required_for_vulnerability']=['Assess temporal applicability of 2026 soil snapshot to 2025 crops',
            'Select a sourced crop-response model before converting soil covariates to damage adjustments']
        summary['property_join']={'database':str(attribute_database),'database_bytes':Path(attribute_database).stat().st_size,
            'match_status':'unmatched_mapunit_keys' if missing_properties else 'all_mapunit_keys_matched',
            'expected_mapunit_keys':len(properties)+len(missing_properties),
            'table':'muaggatt','join_key':'MUKEY','matched_mapunits':len(properties),'missing_mapunits':missing_properties,
            'field_missing_counts':{f:int(properties[f].isna().sum()) for f in FIELDS},
            'field_missing_counts_scope':'Blank values in matched source records only; unmatched keys are listed separately.',
            'survey_dates':survey.to_dict('records'),
            'aggregation':'Use the supplied muaggatt dominant-condition, wettest and weighted-average values; no custom component weighting.',
            'categorical_warning':'Drainage/hydrologic classes are not numeric damage scores. Dual hydrologic groups retained literally.',
            'water_storage_units':'See exact muaggatt field definitions: centimetres of water over the stated soil depth interval.',
            'component_table':'soil_components.csv preserves component percentages and drainage/hydrologic classes for auditing mixtures.'}
        summary['citations']['soil_database']=str(attribute_database)
        summary['citations']['attribute_fields']='muaggatt; definitions from mdstattabcols; survey dates from sacatalog joined through mapunit/legend'
        if missing_properties:record['issues'].append('Some AOI MUKEYs have no matching muaggatt database record')
    write_json(folder/'soil_readiness.json',summary)
    record['soil_readiness']=summary
    record['issues'].append('Soil covariates require temporal applicability review and a sourced vulnerability model.' if attribute_database else 'Soil property tables unavailable; MUKEY identifiers are not vulnerability factors. Later release than crop year requires documented temporal applicability.')
