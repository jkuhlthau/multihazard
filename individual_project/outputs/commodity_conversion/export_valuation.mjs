import fs from 'node:fs/promises';
import path from 'node:path';
import assert from 'node:assert/strict';
import { Workbook } from '@oai/artifact-tool';

const dir = path.resolve('Agentic-GeoAI/individual_project/outputs/valuation');
const result = JSON.parse(await fs.readFile(path.join(dir, 'crop_flood_value.json'), 'utf8'));
const detailColumns = ['crop_name', 'revenue_per_acre_usd', 'sfha_acres', 'sfha_revenue_exposed_usd',
  'sfha_or_02pct_acres', 'sfha_or_02pct_revenue_exposed_usd', 'price_status', 'crop_code', 'price_year', 'price_period'];
const totalsColumns = Object.keys(result.totals[0]);
const wb = Workbook.create();
const esc = value => '"' + String(value ?? '').replaceAll('"', '""') + '"';
for (const [name, records, columns, filename] of [
  ['Crop detail', result.detail, detailColumns, 'crop_flood_value_detail.csv'],
  ['Hazard totals', result.totals, totalsColumns, 'crop_flood_value_totals.csv'],
]) {
  const sheet = wb.worksheets.add(name);
  const matrix = [columns, ...records.map(r => columns.map(c => r[c] ?? null))];
  sheet.getRangeByIndexes(0, 0, matrix.length, columns.length).values = matrix;
  await wb.recalculate();
  const exported = sheet.getRangeByIndexes(0, 0, matrix.length, columns.length).values;
  assert.deepEqual(exported, matrix);
  const csv = exported.map(row => row.map(esc).join(',')).join('\r\n') + '\r\n';
  await fs.writeFile(path.join(dir, filename), '\ufeff' + csv, 'utf8');
  console.log(`${filename}: ${records.length} data rows`);
}
for (const scenario of ['sfha', 'sfha_or_02pct']) {
  const sum = result.detail.reduce((n,r) => n + (r[scenario + '_revenue_exposed_usd'] ?? 0), 0);
  const total = result.totals.find(r => r.scenario === scenario).gross_revenue_exposed_subtotal_usd;
  assert.ok(Math.abs(sum - total) < 1e-6);
}
console.log('CSV detail and totals reconcile; missing prices exported as blanks.');
