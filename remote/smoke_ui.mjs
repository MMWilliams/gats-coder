// Read-only check of the live UI from a desktop browser. Never starts or approves anything.
// Run: python prints pairing_link(config) | node remote/smoke_ui.mjs <screenshot.png>
// The link arrives on stdin so the pairing secret stays off the command line and out of output.
import {createRequire} from 'node:module';
import os from 'node:os';
import path from 'node:path';

const {chromium} = createRequire(path.join(os.homedir(), '.ledger/browser-runtime/package.json'))('playwright');
let link = '';
for await (const chunk of process.stdin) link += chunk;
link = link.trim();
const secret = link.split('#pair=')[1];
if (!secret) throw new Error('Expected the pairing link on stdin.');

const browser = await chromium.launch({channel: 'chromium', headless: true});
let code = 0;
try {
  const page = await browser.newPage({viewport: {width: 1280, height: 800}});
  let commands = 0;
  await page.route('**/api/commands', route => { commands++; return route.abort(); });
  await page.goto(link);
  await page.locator('#top-status', {hasText: 'Desktop connected'}).waitFor({timeout: 30000});
  await page.locator('.task-item').first().waitFor({timeout: 30000});
  const hash = await page.evaluate(() => location.hash);
  // The UI replays history in pages, so wait for the list to stop growing.
  let tasks = 0;
  for (let stable = 0; stable < 3;) {
    await page.waitForTimeout(3000);
    const now = await page.locator('.task-item').count();
    stable = now === tasks ? stable + 1 : 0;
    tasks = now;
  }
  // The preview can hold a desktop snapshot of anything, including the pairing QR.
  await page.screenshot({path: process.argv[2], mask: [page.locator('#desktop-frame')]});
  console.log(`connected; tasks shown: ${tasks}; fragment scrubbed: ${hash === ''}; commands sent: ${commands}`);
  if (hash !== '' || commands !== 0) code = 1;
} catch (error) {
  console.error(String(error.message).replaceAll(secret, '<secret>'));
  code = 1;
} finally {
  await browser.close();
}
process.exit(code);
