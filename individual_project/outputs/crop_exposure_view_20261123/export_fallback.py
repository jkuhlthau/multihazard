"""Formatting-only fallback after the artifact renderer failed to finish."""
from pathlib import Path
import csv
import hashlib
import html
import json
from openpyxl import Workbook, load_workbook
from openpyxl.styles import Font, PatternFill, Alignment
from openpyxl.worksheet.table import Table, TableStyleInfo
from openpyxl.utils import get_column_letter

source=Path('individual_project/outputs/multihazard/boone_county_2025/02_exposure/20261123T034359Z_40dc03/crop_exposure.csv')
out=Path(__file__).parent
before=hashlib.sha256(source.read_bytes()).hexdigest()
with source.open(newline='',encoding='utf-8-sig') as stream:
    reader=csv.DictReader(stream)
    original=list(reader.fieldnames)
    rows=list(reader)
front=['crop_name','hazard','period','threshold','exposed_acres','pct_crop_type_exposed','pct_total_crop_area_exposed','crop_acres']
cols=front+[c for c in original if c not in front]
numeric={c for c in cols if c.endswith(('_m2','_acres','_pct')) or c.startswith('pct_') or c in ['crop_code','crop_year']}
percent={c for c in cols if c.startswith('pct_') or c=='exposed_pct'}
labels={'crop_name':'Crop','hazard':'Hazard','period':'Event / period','threshold':'Scenario / threshold',
    'exposed_acres':'Exposed crop acres','pct_crop_type_exposed':'Exposed (% of this crop)',
    'pct_total_crop_area_exposed':'Exposed (% of all crops)','crop_acres':'Total acres of this crop'}
def value(c,v):
    if v=='':return None
    return float(v) if c in numeric else v
matrix=[[value(c,r[c]) for c in cols] for r in rows]
wb=Workbook();ws=wb.active;ws.title='Crop exposure'
ws['A1']='Boone County crop exposure | 2025'
ws['A1'].font=Font(name='Arial',size=14,bold=True,color='183449')
ws['A2']='Source: '+str(source.resolve())
ws['A2'].font=Font(name='Arial',size=10,italic=True,color='526575')
ws.append([]);ws.append([labels.get(c,c) for c in cols])
for r in matrix:ws.append(r)
for cell in ws[4]:
    cell.font=Font(name='Arial',size=11,bold=True,color='FFFFFF')
    cell.fill=PatternFill('solid',fgColor='243E53')
    cell.alignment=Alignment(horizontal='center',vertical='center',wrap_text=True)
ws.row_dimensions[4].height=45
for j,c in enumerate(cols,1):
    ws.column_dimensions[get_column_letter(j)].width=100 if c=='source_reference' else 34 if c in ['period','threshold','status'] else 26 if c=='crop_name' else 23
    for column_cell in ws.iter_cols(min_col=j,max_col=j,min_row=5,max_row=ws.max_row):
        for cell in column_cell:
            cell.font=Font(name='Arial',size=11,color='243746')
            cell.alignment=Alignment(horizontal='right' if c in numeric else 'left',vertical='center')
            if c in numeric:cell.number_format='0' if c in ['crop_code','crop_year'] else '0.00"%"' if c in percent else '#,##0.00'
ws.sheet_format.defaultRowHeight=23
ws.sheet_view.showGridLines=False
ws.freeze_panes='B5'
table=Table(displayName='CropExposure',ref=f'A4:S{ws.max_row}')
table.tableStyleInfo=TableStyleInfo(name='TableStyleMedium2',showRowStripes=True)
ws.add_table(table)
target=out/'crop_exposure_aligned.xlsx';wb.save(target)
# Verify every saved data cell, including nulls, using the independent source CSV.
saved=load_workbook(target,read_only=True,data_only=False)
actual=list(saved.active.iter_rows(min_row=5,values_only=True))
assert len(actual)==len(matrix)
for expected,got in zip(matrix,actual):
    for a,b in zip(expected,got):
        if isinstance(a,float):assert abs(a-b)<=max(1e-10,abs(a)*1e-14)
        else:assert a==b
assert saved.active.max_column==len(original)
saved.close()
assert hashlib.sha256(source.read_bytes()).hexdigest()==before
# Browser view uses the same verified matrix, with sticky headings and search.
headers=''.join('<th>'+html.escape(labels.get(c,c))+'</th>' for c in cols)
body=[]
for row in matrix:
    cells=[]
    for c,v in zip(cols,row):
        text='' if v is None else f'{v:.0f}' if c in ['crop_code','crop_year'] else f'{v:,.2f}'+('%' if c in percent else '') if c in numeric else str(v)
        cells.append('<td'+(' class="num"' if c in numeric else '')+'>'+html.escape(text)+'</td>')
    body.append('<tr>'+''.join(cells)+'</tr>')
page='''<!doctype html><html><head><meta charset="utf-8"><title>Boone County crop exposure</title>
<style>body{margin:0;font:14px Arial;color:#243746;background:#f5f7fa}header{padding:20px 24px;background:white}h1{font-size:22px;margin:0 0 8px}p{margin:7px 0}input{padding:10px;width:360px;border:1px solid #b8c5ce;border-radius:4px}.view{height:calc(100vh - 175px);overflow:auto;margin:0 24px 20px;border:1px solid #c8d2da}table{border-collapse:separate;border-spacing:0;background:white}th{position:sticky;top:0;background:#243e53;color:white;padding:12px 16px;z-index:2;white-space:nowrap;text-align:center}td{padding:9px 16px;white-space:nowrap;border-bottom:1px solid #e4eaf0}td.num{text-align:right;font-variant-numeric:tabular-nums}tr:nth-child(even) td{background:#edf3f8}td:first-child{position:sticky;left:0;background:inherit;min-width:155px}tbody tr{background:white}tbody tr:nth-child(even){background:#edf3f8}th:first-child{left:0;z-index:3}</style></head><body>
<header><h1>Boone County crop exposure · 2025</h1><p>7,788 records. Scroll horizontally for every column. Blank values remain unavailable.</p><input id="q" placeholder="Filter by crop, hazard, date or threshold"><span id="count" style="margin-left:15px">7,788 rows</span></header>
<div class="view"><table><thead><tr>'''+headers+'</tr></thead><tbody>'+''.join(body)+'''</tbody></table></div>
<script>const rows=[...document.querySelectorAll('tbody tr')];document.querySelector('#q').addEventListener('input',e=>{const q=e.target.value.toLowerCase();let n=0;rows.forEach(r=>{const match=r.textContent.toLowerCase().includes(q);r.hidden=!match;if(match)n++});document.querySelector('#count').textContent=n.toLocaleString()+' rows'})</script></body></html>'''
(out/'crop_exposure_aligned.html').write_text(page,encoding='utf-8')
(out/'formatting_check.json').write_text(json.dumps({'source':str(source.resolve()),'rows':len(matrix),'columns':len(cols),'all_saved_cells_match':True,'csv_sha256':before,'original_csv_unchanged':True},indent=2))
print('Saved aligned workbook and browser table:',len(matrix),'rows;',len(cols),'columns. Every cell verified.')
print(json.dumps([{k:r[k] for k in front[:7]} for r in rows[:5]],indent=2))
