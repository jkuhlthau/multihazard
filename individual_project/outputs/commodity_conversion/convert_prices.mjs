import fs from 'node:fs/promises';
import path from 'node:path';
import assert from 'node:assert/strict';
import { Workbook } from '@oai/artifact-tool';

const project = path.resolve('Agentic-GeoAI/individual_project');
const inputPath = path.join(project, 'Data', 'Commodities per price.csv');
const backupPath = path.join(project, 'Data', 'Commodities per price.original.csv');
const original = await fs.readFile(inputPath, 'utf8');
const wb = await Workbook.fromCSV(original, {sheetName: 'Commodities'});
const sheet = wb.worksheets.getItemAt(0);
const rows = sheet.getUsedRange().values;
const headers = rows[0];
assert.equal(headers.length, 21, 'Unexpected source layout or already converted file.');
const idx = Object.fromEntries(headers.map((v, i) => [v, i]));
assert.equal(rows.length, 12, 'Expected 11 original price rows.');

const cropSource = 'https://www.nass.usda.gov/Publications/Todays_Reports/reports/cropan26.pdf';
const fruitSource = 'https://esmis.nal.usda.gov/sites/default/release-files/795891/ncit0526.pdf';
const vegetableSource = 'https://www.nass.usda.gov/Publications/Todays_Reports/reports/vegean26.pdf';
function yieldFor(row) {
  const commodity = row[idx.Commodity];
  const item = row[idx['Data Item']];
  if (commodity === 'APPLES') return [37400, 'LB', fruitSource, 'Noncitrus Fruits and Nuts 2025 Summary, May 2026; Apple, commercial; published yield 18.70 short tons = 37,400 lb per bearing acre.', 'Bearing-acre basis. Total crop yield multiplied by received price; not adjusted for unutilized production.'];
  if (commodity === 'BEANS') return [20.12, 'CWT', cropSource, 'Crop Production 2025 Summary, January 2026, p.70; dry edible beans excluding chickpeas; 2,012 lb/harvested acre divided by 100 lb/cwt.', 'Excludes chickpeas.'];
  if (commodity === 'CORN') return [186.5, 'BU', cropSource, 'Crop Production 2025 Summary, January 2026, p.95; corn for grain; 186.5 bu/harvested acre.', 'Grain corn only; not silage.'];
  if (commodity === 'HAY' && item.includes('(EXCL ALFALFA)')) return [2.09, 'TON', cropSource, 'Crop Production 2025 Summary, January 2026, p.95; all other hay; 2.09 short tons/harvested acre.', 'Excludes alfalfa.'];
  if (commodity === 'HAY' && item.includes('HAY, ALFALFA')) return [3.42, 'TON', cropSource, 'Crop Production 2025 Summary, January 2026, p.95; alfalfa and alfalfa mixtures for hay; 3.42 short tons/harvested acre.', 'Alfalfa hay and mixtures.'];
  if (commodity === 'RYE') return [36.5, 'BU', cropSource, 'Crop Production 2025 Summary, January 2026, p.95; rye; 36.5 bu/harvested acre.', 'Grain basis.'];
  if (commodity === 'SOYBEANS') return [53, 'BU', cropSource, 'Crop Production 2025 Summary, January 2026, p.95; soybeans for beans; 53.0 bu/harvested acre.', 'Soybeans for beans.'];
  if (commodity === 'SWEET CORN') return [158.1, 'CWT', vegetableSource, 'Vegetables 2025 Summary, February 2026, p.31; fresh market and processing combined; 158.1 cwt/harvested acre.', 'Combined fresh-market and processing crop. Total yield times price; not adjusted for harvested-but-unsold production.'];
  throw new Error(`No matching yield for ${item}`);
}
const added = ['Original Data Item', 'Original Price', 'Original Price Unit', 'Yield per Acre', 'Yield Unit', 'Yield Year', 'Yield Geography', 'Yield Source', 'Yield Source Detail', 'Conversion Notes'];
sheet.getRange('V1:AE1').values = [added];
const expected = [];
for (let i = 1; i < rows.length; i++) {
  const row = rows[i];
  assert.equal(String(row[idx.Year]), '2025');
  assert.equal(row[idx.State], 'US TOTAL');
  const [yieldValue, unit, url, detail, note] = yieldFor(row);
  assert.ok(row[idx['Data Item']].endsWith(`$ / ${unit}`), 'Price and yield units must match.');
  const price = Number(row[idx.Value]);
  assert.ok(Number.isFinite(price) && price > 0);
  const r = i + 1;
  const notes = `${note} Estimated gross revenue before costs, not net profit or land value. Original price period retained; rows with different periods are alternatives and must not be added. Published annual yield snapshot, not a live series.`;
  sheet.getRange(`V${r}:AE${r}`).values = [[row[idx['Data Item']], price, `$ / ${unit}`, yieldValue, `${unit} / ACRE`, 2025, 'US TOTAL', url, detail, notes]];
  sheet.getRange(`Q${r}`).values = [[row[idx['Data Item']].replace('PRICE RECEIVED, MEASURED IN $ / ' + unit, 'ESTIMATED GROSS REVENUE, MEASURED IN $ / ACRE')]];
  sheet.getRange(`T${r}`).formulas = [[`=ROUND(W${r}*Y${r},2)`]];
  expected.push(Math.round((price * yieldValue + Number.EPSILON) * 100) / 100);
}
await wb.recalculate();
const output = sheet.getRange('A1:AE12').values;
for (let i = 1; i < output.length; i++) {
  assert.ok(Math.abs(Number(output[i][idx.Value]) - expected[i - 1]) < 0.00001);
  assert.ok(output[i][idx['Data Item']].endsWith('$ / ACRE'));
  for (const j of [0,1,2,4,5,15,17,18]) assert.equal(String(output[i][j]), String(rows[i][j]), 'Unrelated source data changed.');
}
const esc = v => '"' + String(v ?? '').replaceAll('"', '""') + '"';
const csv = output.map(row => row.map(esc).join(',')).join('\r\n') + '\r\n';
// Preserve the original export before replacing the requested file.
await fs.writeFile(backupPath, original, {flag: 'wx'});
await fs.writeFile(inputPath, csv);
console.log(JSON.stringify(output.slice(1).map(r => ({commodity:r[idx.Commodity], period:r[idx.Period], dollarsPerAcre:r[idx.Value]})), null, 2));
console.log('Converted and validated all 11 rows. Original source prices and units preserved.');
