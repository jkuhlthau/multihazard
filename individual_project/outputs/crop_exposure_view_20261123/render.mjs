import {chromium} from 'playwright';
import {pathToFileURL} from 'node:url';
import path from 'node:path';
const browser=await chromium.launch({headless:true,channel:'msedge'});
const page=await browser.newPage({viewport:{width:1600,height:800},deviceScaleFactor:1});
await page.goto(pathToFileURL(path.resolve('individual_project/outputs/crop_exposure_view_20261123/crop_exposure_aligned.html')).href);
await page.screenshot({path:'individual_project/outputs/crop_exposure_view_20261123/preview.png'});
console.log(await page.locator('tbody tr').count());
await browser.close();
