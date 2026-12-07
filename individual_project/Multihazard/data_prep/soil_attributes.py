"""Read only AOI soil attributes from a local gNATSGO GeoPackage."""
from pathlib import Path
import sqlite3
import pandas as pd

FIELDS=['muname','drclassdcd','drclasswettest','hydgrpdcd','aws025wta',
        'aws050wta','aws0100wta','aws0150wta','wtdepannmin']


def read_attributes(database, mukeys):
    keys=sorted({str(k) for k in mukeys if pd.notna(k)})
    if not keys:raise ValueError('No AOI map-unit keys to query')
    path=Path(database).resolve()
    # Opening mode=ro prevents modifications of the supplied 59 GB source.
    connection=sqlite3.connect(path.as_uri()+'?mode=ro',uri=True)
    try:
        connection.execute('PRAGMA query_only=ON')
        placeholders=','.join('?' for k in keys)
        properties=pd.read_sql_query('SELECT mukey,'+','.join(FIELDS)+' FROM muaggatt WHERE mukey IN ('+placeholders+')',connection,params=keys)
        properties['MUKEY']=properties.pop('mukey').astype('string')
        if properties.MUKEY.duplicated().any():raise ValueError('Duplicate MUKEY property records')
        missing=sorted(set(keys)-set(properties.MUKEY))
        definitions=pd.read_sql_query('SELECT tabphyname,colphyname,collabel,coldesc,uom,logicaldatatype,domainname FROM mdstattabcols WHERE tabphyname=? AND colphyname IN ('+','.join('?' for f in FIELDS)+')',connection,params=['muaggatt',*FIELDS])
        survey=pd.read_sql_query('SELECT DISTINCT s.areasymbol,s.areaname,s.saverest,s.saversion FROM mapunit m JOIN legend l ON m.lkey=l.lkey JOIN sacatalog s ON l.areasymbol=s.areasymbol WHERE m.mukey IN ('+placeholders+')',connection,params=keys)
        components=pd.read_sql_query('SELECT mukey,cokey,compname,comppct_r,majcompflag,drainagecl,hydgrp FROM component WHERE mukey IN ('+placeholders+')',connection,params=keys)
        return properties,definitions,components,survey,missing
    finally:
        connection.close()


def join_properties(frame,properties):
    result=frame.copy();result['MUKEY']=result.MUKEY.astype('string')
    return result.merge(properties,on='MUKEY',how='left',validate='many_to_one',indicator='attribute_join_status')


def crop_rating_coverage(crop_properties, total_crop_acres):
    acres = crop_properties['area_acres']
    matched = crop_properties['attribute_join_status'].eq('both')
    has_key = crop_properties['MUKEY'].notna()
    covered = float(acres.sum())
    fields = {}
    for field in ('drclassdcd', 'aws0100wta'):
        unrated = matched & crop_properties[field].isna()
        unrated_acres = float(acres[unrated].sum())
        fields[field] = {
            'rated_crop_acres': float(acres[matched & ~unrated].sum()),
            'matched_without_rating_mapunits': int(crop_properties.loc[unrated, 'MUKEY'].nunique()),
            'matched_without_rating_crop_acres': unrated_acres,
            'pct_of_all_crop_acres_matched_without_rating': 100 * unrated_acres / total_crop_acres if total_crop_acres else None,
        }
    return {'total_crop_acres': total_crop_acres, 'crop_acres_over_soil_map': covered,
            'crop_acres_outside_soil_map': max(0., total_crop_acres - covered),
            'crop_acres_without_mapunit_key': float(acres[~has_key].sum()),
            'crop_acres_with_unmatched_mapunit_key': float(acres[has_key & ~matched].sum()),
            'ratings': fields}
