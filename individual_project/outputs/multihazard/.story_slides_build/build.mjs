import fs from 'node:fs/promises';
import path from 'node:path';
import {fileURLToPath} from 'node:url';
import {Presentation, PresentationFile} from '@oai/artifact-tool';
const dir=path.dirname(fileURLToPath(import.meta.url)), base=path.dirname(dir);
const pres=Presentation.create({slideSize:{width:1280,height:720}});
const cream='#FAF8F1', forest='#203D32', ink='#26362F', soft='#52645A', gold='#E9BA60';
const font='Times New Roman';
function txt(s,text,x,y,w,h,size,{color=ink,bold=false}={}){
 const box=s.shapes.add({geometry:'textbox',position:{left:x,top:y,width:w,height:h},fill:'none',line:{fill:'none',width:0}});
 box.text=text;
 box.text.style={typeface:font,fontSize:size,bold,color,verticalAlignment:'middle',insets:{left:0,right:0,top:0,bottom:0}};
}
function slide(title,notes){const s=pres.slides.add();s.background.fill=cream;if(title)txt(s,title,66,39,1150,66,48,{color:forest,bold:true});s.speakerNotes.text=notes;return s;}
async function map(s,name,alt,x,y,w,h){
 s.images.add({blob:new Uint8Array(await fs.readFile(path.join(base,name))),contentType:'image/png',alt,fit:'contain',position:{left:x,top:y,width:w,height:h}});
}
function table(s,values,widths,y,rowHeight=54){
 const t=s.tables.add({rows:values.length,columns:widths.length,left:67,top:y,width:widths.reduce((a,b)=>a+b),height:rowHeight*values.length,columnWidths:widths,values});
 t.borders.assign({style:'solid',fill:'#D8DED3',width:1});
 for(let i=0;i<values.length;i++){
  t.rows[i].height=rowHeight;
  for(let j=0;j<widths.length;j++){
   const c=t.getCell(i,j);
   c.fill=i===0?forest:i%2?'#F7F5EC':'#E9EEE5';
   c.text.style={typeface:font,fontSize:24,color:i===0?'#FFFFFF':ink,bold:i===0,verticalAlignment:'middle'};
  }
 }
}
const cover=slide(null,'0:30. Introduce the question: where do mapped hazards overlap 2025 cropland, and what is the benchmark value of the exposed crop? The comparison uses hazard-specific dates and scenarios. Explain that the project combines crop mapping, spatial overlays and agricultural statistics.');
cover.background.fill=forest;
txt(cover,'STORY COUNTY, IOWA',72,113,1136,38,26,{color:gold,bold:true});
txt(cover,'Mapping and Valuing Crop Exposure\nto Multiple Hazards',68,187,1150,230,70,{color:cream,bold:true});
txt(cover,'Remote sensing and USDA yield and price data',73,467,1100,58,32,{color:cream});
txt(cover,'2025 crop year',73,559,1100,40,25,{color:gold});
let s=slide('Study area and crop composition','0:45. Locate Story County on the Iowa inset. The USDA Cropland Data Layer, or CDL, classifies crops at 10 m. The county inventory contains about 272,987 mapped crop acres. Corn and soybeans account for about 97.8% of those acres. Percentages in the map use mapped crop acres as the denominator. Source: 2025 USDA CDL and the project crop inventory.');
await map(s,'story_county_study_area_2025.png','Story County crop map with Iowa inset and crop legend',145,111,990,557);
s=slide('Datasets and their roles','1:00. Contrast the satellite-derived crop classification with the radar-derived hail size estimates. The other layers represent different kinds of evidence: modeled flood depths, mapped flood zones, spatial drought classifications, and a gridded daily temperature product. Close by naming the agricultural survey data used in valuation. See the final slide for dataset names.');
table(s,[['Dataset','Use in this project','Year or scenario'],
 ['USDA Cropland Data Layer','Crop type and location','2025 · 10 m'],
 ['NOAA MRMS MESH','Radar-estimated hail size','Five 2025 event dates'],
 ['FEMA NFHL and draft BLE','Flood zones and modeled depth','2026 map · 1% flood scenario'],
 ['U.S. Drought Monitor','Weekly drought categories','2025'],
 ['Daily Tmax grid','Heat exposure above 95 °F','2025 dates analyzed'],
 ['USDA NASS benchmarks','Crop yield and price received','2025 crop benchmarks']], [394,402,350],136,64);
s=slide('How exposure was measured','1:00. Describe the five agent roles and their saved handoffs. The crop map provides locations. Each hazard contributes its own threshold or interval. Spatial intersection gives crop acres by hazard, event and intensity. Agent 4 attaches yield and price benchmarks. Validation checks units, compatible intervals, coverage and mapped acreage. Example: a corn area in the modeled 1–2 ft band is divided by the county’s total mapped corn acreage for its exposure percentage.');
const steps=[['1. Data preparation','Clip the crop and hazard layers to Story County.'],['2. Exposure','Intersect each mapped hazard with the crop layer.'],['3. Intensity bands','Measure exposure by crop, band, and date or scenario.'],['4. Valuation','Apply matched USDA yield and price benchmarks.'],['5. Validation','Check band totals, units, and unknown coverage.']];
for(const [i,[label,body]] of steps.entries()){
 txt(s,label,73,139+i*96,375,59,31,{color:forest,bold:true});
 txt(s,body,450,139+i*96,756,59,28);
}
s=slide('Where hazards overlapped crops','1:15. Full color on a hazard panel represents mapped crop overlap. Compare the mapped flood corridors with the broader selected drought footprint. The drought panel represents the week with the largest mapped D1+ crop acreage. The heat and hail panels show any mapped event in the run. Those event footprints are useful spatial summaries. Acreage records from different dates can count the same location, so sums across events do not represent unique crop acres.');
await map(s,'story_county_crop_hazard_exposure_2025.png','Six-panel Story County crop and hazard exposure map',55,113,830,553);
txt(s,'Flood exposure follows narrow corridors.',912,167,307,92,30,{color:forest,bold:true});
txt(s,'Drought covers a broader area in the selected D1+ week.',912,295,307,123,29);
txt(s,'The heat and hail panels combine mapped events.',912,454,307,112,27);
s=slide('Valuing corn exposure by flood depth','1:35. Focus on one hazard scenario so the depth bands are mutually exclusive. The corn benchmark combines a Story County yield of 204 bushels per acre with Iowa’s price of $4.10 per bushel, for $836.40 per acre. The 1–2 ft band contains about 2,768 acres and $2.32 million of exposed crop value. This values production associated with those acres. Estimating simulated damage would require a separately specified damage fraction. Data: exposed_crop_value_by_intensity.csv. Yield: https://www.extension.iastate.edu/agdm/crops/pdf/a1-12.pdf . Price: https://www.nass.usda.gov/Quick_Stats/Ag_Overview/stateOverview.php?state=IOWA .');
txt(s,'Exposed acres × yield per acre × price per unit = exposed crop value',68,119,1145,62,33,{color:forest,bold:true});
table(s,[['Modeled depth','Exposed corn acres','Exposed crop value'],
 ['Above 0–1 ft','284','$0.24M'],
 ['Above 1–2 ft','2,768','$2.32M'],
 ['Above 2–3 ft','1,991','$1.67M'],
 ['Above 3–6 ft','2,142','$1.79M'],
 ['Above 6 ft','88','$0.07M']], [341,383,422],204,57);
txt(s,'Corn benchmark   204 bu/acre (Story County) × $4.10/bu (Iowa) = $836.40/acre',71,584,1148,57,25);
s=slide('Findings and limitations','0:55. The intensity bands add detail to a single flooded-acre total. The model and source coverage limit interpretation. Explain that the 441 and 709 counts refer to crop–hazard–date/scenario–band records. Missing yield or price leaves the dollar cell blank. Mapped acreage in partly covered areas is a known mapped amount. Hail estimates are radar proxies. If asked about simulated loss, distinguish it from exposure value and explain that synthetic damage fractions were for workflow testing.');
const findings=[
 ['The 1–2 ft band had the most mapped corn exposure.','It accounted for about 2,768 corn acres in the modeled flood scenario.'],
 ['441 of 709 intensity records had a dollar estimate.','Where yield or price was unavailable, the output retained exposed acres.'],
 ['Coverage varies by hazard and date.','The same acres can appear on multiple days. Exposure value measures the crop value associated with mapped acreage.']
];
for(const [i,[lead,body]] of findings.entries()){
 txt(s,lead,71,139+i*165,1130,54,35,{color:forest,bold:true});
 txt(s,body,71,193+i*165,1090,68,28);
}
s=slide('Sources and project outputs','Backup slide. Primary project records: Agent 2 Story County exposure handoff 20261128T040219Z_6d35aa and Agent 4 intensity export in 20261128T173209Z_5b1164, with its validation JSON. USDA Iowa overview: https://www.nass.usda.gov/Quick_Stats/Ag_Overview/stateOverview.php?state=IOWA . Story County yield: https://www.extension.iastate.edu/agdm/crops/pdf/a1-12.pdf . USDA vegetable summary: https://esmis.nal.usda.gov/sites/default/release-files/795772/vegean26.pdf .');
const sourceRows=[
 ['Crop and county mapping','USDA NASS 2025 Cropland Data Layer (CropScape), U.S. Census Bureau county boundaries'],
 ['Hazard inputs','FEMA National Flood Hazard Layer, draft Base Level Engineering flood depth, U.S. Drought Monitor, daily Tmax grid, NOAA MRMS MESH'],
 ['Soil context','USDA NRCS gNATSGO for descriptive vulnerability indicators'],
 ['Valuation','USDA NASS Quick Stats and published benchmarks for yield and price'],
 ['Project evidence','Story County crop and exposure maps, exposed_crop_value_by_intensity.csv, intensity validation report']
];
for(const [i,[label,body]] of sourceRows.entries()){
 txt(s,label,72,140+i*96,300,63,27,{color:forest,bold:true});
 txt(s,body,374,140+i*96,827,67,24);
}
const draft=path.join(dir,'draft.pptx');
await (await PresentationFile.exportPptx(pres)).save(draft);
for(const [i,s] of pres.slides.items.entries()){
 const blob=await pres.export({slide:s,format:'png',scale:.7});
 await fs.writeFile(path.join(dir,`slide-${i+1}.png`),new Uint8Array(await blob.arrayBuffer()));
}
