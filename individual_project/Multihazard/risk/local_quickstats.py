"""Offline Quick Stats CSV provider. Never reads credentials or performs HTTP."""
import csv
from datetime import datetime,timezone
import hashlib
import json
from pathlib import Path
import re
from urllib.parse import urlsplit

ALIASES={'program':'source_desc','year':'year','period':'reference_period_desc','geo_level':'agg_level_desc',
 'state':'state_name','state_ansi':'state_ansi','county':'county_name','county_ansi':'county_ansi',
 'commodity':'commodity_desc','data_item':'short_desc','domain':'domain_desc','domain_category':'domaincat_desc',
 'week_ending':'week_ending','value':'Value','class':'class_desc'}


def header(value):return re.sub(r'[^a-z0-9]+','_',value.strip().lower()).strip('_')


def expected_series(p):
    prefix=p['commodity_desc']
    for key,all_value in [('class_desc','ALL CLASSES'),('util_practice_desc','ALL UTILIZATION PRACTICES')]:
        if p[key]!=all_value:prefix+=', '+p[key]
    return prefix+' - '+p['statisticcat_desc']+', MEASURED IN '+p['unit_desc']


class LocalQuickStats:
    def __init__(self,folder,require_public_source=False):
        self.folder=Path(folder).resolve();self.key=None;self.audit={};self.memory={};self.records=[];self.inventory=[]
        self.source_type = 'public_usda_quickstats' if require_public_source else 'local_official_quickstats_csv'
        self.loaded=datetime.now(timezone.utc).isoformat()
        files=sorted(p for p in self.folder.rglob('*.csv') if p.is_file()) if self.folder.exists() else []
        for path in files:
            entry={'source_csv':str(path),'sha256':hashlib.sha256(path.read_bytes()).hexdigest(),'loaded_at_utc':self.loaded,'retrieved_at_utc':None}
            try:
                with path.open(encoding='utf-8-sig',newline='') as stream:
                    reader=csv.DictReader(stream)
                    columns={c:ALIASES.get(header(c),header(c)) for c in reader.fieldnames or []}
                    if not {'year','agg_level_desc','commodity_desc','short_desc','Value'}.issubset(columns.values()):
                        raise ValueError('Required Quick Stats export columns absent')
                    count=0;file_rows=[]
                    for i,raw in enumerate(reader,start=2):
                        row={columns[k]:(v or '').strip() for k,v in raw.items() if k in columns}
                        if require_public_source:
                            source = urlsplit(row.get('source_url', ''))
                            host = source.hostname or ''
                            if (source.scheme != 'https' or not (host in ('nass.usda.gov', 'esmis.nal.usda.gov') or host.endswith('.nass.usda.gov'))
                                    or not row.get('source_table')):
                                continue
                        for k in ['state_ansi','county_ansi']:
                            if row.get(k):row[k]=row[k].zfill(2 if k=='state_ansi' else 3)
                        row['_ui_export']='Data Item' in columns or 'data_item' in [header(c) for c in columns]
                        row['_source_csv_files']=[str(path)];row['_source_csv_rows']=[i];row['_source_sha256']=[entry['sha256']]
                        file_rows.append(row);count+=1
                self.records.extend(file_rows)
                entry.update(status='loaded',rows=count)
            except (OSError,ValueError,UnicodeError,csv.Error) as exc:entry.update(status='invalid_export',reason=type(exc).__name__+': '+str(exc))
            self.inventory.append(entry)

    def get(self,params):
        if 'key' in params:raise ValueError('Offline queries must not contain credentials')
        if params.get('prodn_practice_desc')!='ALL PRODUCTION PRACTICES':
            raise ValueError('Quick Stats valuation requires aggregate production benchmarks')
        digest=hashlib.sha256(json.dumps(params,sort_keys=True).encode()).hexdigest()
        if digest in self.memory:return self.memory[digest]
        matches=[]
        for original in self.records:
            row={k:(v.copy() if isinstance(v,list) else v) for k,v in original.items()}
            if row.get('short_desc')!=expected_series(params):continue
            # The UI export packs class/practice/statistic/units into Data Item.
            # Require its EXACT expected USDA series string, not substring matching.
            for k in ['class_desc','util_practice_desc','prodn_practice_desc','statisticcat_desc','unit_desc']:
                row.setdefault(k,params[k])
            if row.get('_ui_export'):
                row.setdefault('sector_desc','CROPS') # Matched configured crop + exact crop series.
                if row.get('reference_period_desc') in ['YEAR','MARKETING YEAR'] and not row.get('week_ending'):
                    row.setdefault('freq_desc','ANNUAL')
            if all(str(row.get(k,'')).strip()==str(v) for k,v in params.items()):matches.append(row)
        unique={}
        for row in matches:
            key=json.dumps({k:v for k,v in row.items() if not k.startswith('_')},sort_keys=True)
            if key not in unique:unique[key]=row
            else:
                for field in ['_source_csv_files','_source_csv_rows','_source_sha256']:unique[key][field]+=row[field]
        error=None
        if not self.inventory:error='No local Quick Stats CSV exports in configured folder'
        elif not any(f['status']=='loaded' for f in self.inventory):error='No readable official-format Quick Stats exports'
        elif not unique:error='No compatible local CSV series for requested geography/year/product/practice/statistic/period/units; no national or other-year substitution'
        result={'data':list(unique.values()),'error':error,'retrieved_at_utc':None,'loaded_at_utc':self.loaded}
        self.memory[digest]=result
        self.audit[digest]={'source_type':self.source_type,'query':params,**result}
        return result
