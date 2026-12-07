import fs from 'node:fs/promises';
import {Workbook, SpreadsheetFile} from '@oai/artifact-tool';
const source = 'individual_project/outputs/multihazard/boone_county_2025/02_exposure/20261123T034359Z_40dc03/crop_exposure.csv';
const out = 'individual_project/outputs/crop_exposure_view_20261123';
const wb = await Workbook.fromCSV(await fs.readFile(source,'utf8'), {sheetName:'Crop exposure'});
const sheet = wb.worksheets.getItemAt(0);
const original = sheet.getUsedRange().values;
const originalHeaders = original[0];
const front = ['crop_name','hazard','period','threshold','exposed_acres','pct_crop_type_exposed','pct_total_crop_area_exposed','crop_acres'];
const columns = [...front,...originalHeaders.filter(h=>!front.includes(h))];
const indices = columns.map(h=>originalHeaders.indexOf(h));
const numeric = new Set(originalHeaders.filter(h=>/(_m2|_acres|_pct)$/.test(h)||h.startsWith('pct_')||['crop_code','crop_year'].includes(h)));
const rows = original.slice(1).map(row=>indices.map((index,j)=>{
  const value=row[index];
  if(value==='' || value===null || value===undefined) return null;
  return numeric.has(columns[j]) ? Number(value) : value;
}));
const labels = {
  crop_name:'Crop',hazard:'Hazard',period:'Event / period',threshold:'Scenario / threshold',
  exposed_acres:'Exposed crop acres',pct_crop_type_exposed:'Exposed (% of this crop)',
  pct_total_crop_area_exposed:'Exposed (% of all crops)',crop_acres:'Total acres of this crop'
};
sheet.getUsedRange().clear({applyTo:'all'});
const matrix=[columns.map(h=>labels[h]||h),...rows];
sheet.getRangeByIndexes(3,0,matrix.length,columns.length).values=matrix;
sheet.getRange('A1').values=[['Boone County crop exposure | 2025']];
sheet.getRange('A1').format.font={name:'Arial',size:14,bold:true,color:'#183449'};
sheet.getRange('A2').values=[['Source: crop_exposure.csv — run 20261123T034359Z_40dc03']];
sheet.getRange('A2').format.font={name:'Arial',size:10,italic:true,color:'#526575'};
const body=sheet.getRangeByIndexes(4,0,rows.length,columns.length);
body.format.font={name:'Arial',size:11,color:'#243746'};
body.format.rowHeight=23;
body.format.verticalAlignment='center';
body.format.horizontalAlignment='left';
const headers=sheet.getRangeByIndexes(3,0,1,columns.length);
headers.format={fill:'#243E53',font:{name:'Arial',size:11,bold:true,color:'#FFFFFF'},rowHeight:45,wrapText:true,horizontalAlignment:'center',verticalAlignment:'center'};
const table=sheet.tables.add(`A4:S${rows.length+4}`,true,'CropExposure');
table.showFilterButton=true;
for(let j=0;j<columns.length;j++){
  const h=columns[j];
  sheet.getRangeByIndexes(3,j,rows.length+1,1).format.columnWidth=h==='source_reference'?90:h==='crop_name'?26:h==='period'?34:h==='threshold'?34:h==='status'?32:23;
  if(numeric.has(h)){
    const range=sheet.getRangeByIndexes(4,j,rows.length,1);
    range.format.horizontalAlignment='right';
    range.setNumberFormat(['crop_code','crop_year'].includes(h)?'0':h.startsWith('pct_')||h==='exposed_pct'?'0.00"%"':'#,##0.00');
  }
}
sheet.showGridLines=false;
sheet.freezePanes.freezeRows(4);
sheet.freezePanes.freezeColumns(1);
wb.recalculate();
const preview=await wb.render({sheetName:'Crop exposure',range:'A1:H13',scale:1.4,format:'png'});
await fs.writeFile(`${out}/preview.png`,new Uint8Array(await preview.arrayBuffer()));
const exported=await SpreadsheetFile.exportXlsx(wb);
await exported.save(`${out}/crop_exposure_aligned.xlsx`);
await fs.writeFile(`${out}/formatting_check.json`,JSON.stringify({source,sourceRows:rows.length,columnsPreserved:columns.length,headers:columns,percentageDisplay:'Stored 0–100 values retained; literal percent sign format.',csvUnchanged:true},null,2));
console.log(JSON.stringify({rows:rows.length,columns:columns.length,output:`${out}/crop_exposure_aligned.xlsx`}));
