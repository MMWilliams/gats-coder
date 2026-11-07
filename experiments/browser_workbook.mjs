// Format only the spreadsheet rows that Ledger entered through the browser.
// Run a copy in the artifact output directory with the cached artifact runtime.
import fs from 'node:fs/promises';
import path from 'node:path';
import { Workbook, SpreadsheetFile } from '@oai/artifact-tool';

const output = process.argv[2];
const saved = JSON.parse(await fs.readFile(path.join(output, 'saved-sheet.json'), 'utf8'));
const verification = JSON.parse(await fs.readFile(path.join(output, 'verification.json'), 'utf8'));
if (!verification.verified || saved.rows.length !== verification.rows) throw Error('Browser entry has not passed verification');
const rows = saved.rows.map(row => [row[0], Number(row[1]), row[2]]);
if (rows.some(row => !Number.isFinite(row[1]))) throw Error('Invalid numeric price');

const workbook = Workbook.create();
const sheet = workbook.worksheets.add('Books');
const last = rows.length + 6;
sheet.showGridLines = false;
sheet.tabColor = '#244E78';
sheet.getRange(`A1:C${last}`).format.font = {name:'Arial', size:11, color:'#1E293B'};
sheet.getRange(`A1:A${last}`).format.columnWidth = 95;
sheet.getRange(`B1:B${last}`).format.columnWidth = 17;
sheet.getRange(`C1:C${last}`).format.columnWidth = 20;
sheet.getRange('A2').values = [['Book inventory']];
sheet.getRange('A2').format.font = {name:'Arial', size:16, bold:true, color:'#1E293B'};
sheet.getRange('A2:C2').format.rowHeight = 29;
sheet.getRange('A3').values = [[`Source: Books to Scrape — ${verification.source}`]];
sheet.getRange('A4').values = [[`${rows.length} books from the first catalog page. Demo prices in GBP. Captured ${verification.utc.slice(0,10)}.`]];
sheet.getRange('A3:C4').format.font = {name:'Arial',size:10,italic:true,color:'#475569'};
sheet.getRange('A6:C6').values = [['Title','Price (GBP)','Availability']];
sheet.getRange('A6:C6').format = {fill:'#244E78',font:{name:'Arial',size:11,bold:true,color:'#FFFFFF'},rowHeight:28,horizontalAlignment:'center',verticalAlignment:'center'};
sheet.getRange(`A7:C${last}`).values = rows;
sheet.getRange(`A7:C${last}`).format.verticalAlignment = 'center';
sheet.getRange(`A7:A${last}`).format.wrapText = true;
sheet.getRange(`B7:B${last}`).setNumberFormat('"£"#,##0.00');
sheet.getRange(`B7:B${last}`).format.horizontalAlignment = 'right';
sheet.getRange(`C7:C${last}`).format.horizontalAlignment = 'left';
for (let i=0;i<rows.length;i++) {
  const range = sheet.getRange(`A${i+7}:C${i+7}`);
  range.format.rowHeight = rows[i][0].length > 95 ? 38 : 25;
  if(i%2===1)range.format.fill='#F1F5F9';
}
sheet.freezePanes.freezeRows(6);
workbook.recalculate();
const inspection = await workbook.inspect({kind:'table',range:`Books!A6:C${last}`,include:'values,formulas',tableMaxRows:4,tableMaxCols:3,maxChars:1800});
console.log(inspection.ndjson);
const errors = await workbook.inspect({kind:'match',searchTerm:'#REF!|#DIV/0!|#VALUE!|#NAME\\?|#N/A|#NUM!|#NULL!',options:{useRegex:true,maxResults:20},summary:'formula error scan'});
console.log(errors.ndjson);
const preview = await workbook.render({sheetName:'Books',range:`A1:C${last}`,scale:1.5,format:'png'});
await fs.writeFile(path.join(output,'workbook-preview.png'),new Uint8Array(await preview.arrayBuffer()));
const xlsx = await SpreadsheetFile.exportXlsx(workbook);
await xlsx.save(path.join(output,'books.xlsx'));
console.log(`Exported ${rows.length} browser-entered rows to books.xlsx`);
