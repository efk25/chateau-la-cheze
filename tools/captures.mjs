// Captures d'écran automatiques de la visite (Chromium headless).
// Usage : npm run build && node tools/captures.mjs <prefixe> [lieux…]
//   lieux : index de lieu (0,1,…), caméra libre "x,y,z,yaw,pitch", vue "logis:hall" ou intérieur "logis,x,z,yaw"
import { spawn, execSync } from 'node:child_process';
import { createRequire } from 'node:module';
const require = createRequire(import.meta.url);
let pw;
try { pw = require('playwright'); } catch { pw = require(execSync('npm root -g').toString().trim() + '/playwright'); }
const { chromium } = pw;

const [prefix = 'docs/captures/etape', ...shots] = process.argv.slice(2);
const list = shots.length ? shots : ['0', '1', '2', '3', '4', '5'];
const server = spawn('node_modules/.bin/vite', ['preview', '--port', '4173', '--strictPort'], { stdio: 'ignore' });
await new Promise((r) => setTimeout(r, 2500));
const browser = await chromium.launch({ args: ['--use-angle=swiftshader', '--enable-unsafe-swiftshader', '--ignore-gpu-blocklist'] });
const page = await browser.newPage({ viewport: { width: 1600, height: 900 }, deviceScaleFactor: 1 });
page.on('console', (m) => m.type() === 'error' && console.log('console:', m.text()));
page.on('pageerror', (e) => console.log('pageerror:', e.message));
for (const s of list) {
  const q = s.includes(':') ? `vue=${s}` : /^[a-z]/i.test(s) ? `dedans=${s}` : s.includes(',') ? `cam=${s}` : `place=${s}`;
  await page.goto(`http://localhost:4173/?auto&${q}${process.env.EXTRA ?? ""}`);
  await page.waitForFunction(() => window.__visite, null, { timeout: 120000 });
  await page.waitForTimeout(1500);
  const name = `${prefix}_${s.replace(/[^0-9a-z-]+/gi, '_')}.jpg`;
  await page.screenshot({ path: name, type: "jpeg", quality: 85, timeout: 240000 });
  console.log(name);
}
await browser.close();
server.kill();
