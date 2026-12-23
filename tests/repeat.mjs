// Twenty checks in a row, then a large text, then a small one again, on the check page: every answer, the time of each check, and the
// memory (RSS) of all processes of the browser, read with ps (Linux). Shows whether the memory of the page stays bounded.
//
//   node tests/repeat.mjs OUT_DIR [chromium|firefox|webkit]
import http from "node:http";
import fs from "node:fs";
import path from "node:path";
import { execSync } from "node:child_process";
import { createRequire } from "node:module";

const require = createRequire(process.env.PLAYWRIGHT_FROM ?? import.meta.url);
const playwright = require("playwright");
const root = path.resolve(process.argv[2]);
const which = process.argv[3] ?? "chromium";
const mime = { ".js": "text/javascript", ".html": "text/html", ".css": "text/css", ".woff2": "font/woff2", ".svg": "image/svg+xml" };
const server = http.createServer((req, res) => {
  let p = path.join(root, decodeURIComponent(new URL(req.url, "http://x").pathname));
  if (fs.existsSync(p) && fs.statSync(p).isDirectory()) p = path.join(p, "index.html");
  if (!fs.existsSync(p)) { res.writeHead(404); res.end(); return; }
  res.writeHead(200, { "Content-Type": mime[path.extname(p)] ?? "application/octet-stream" });
  fs.createReadStream(p).pipe(res);
}).listen(0);
const header = "from std.Nat use ℕ, zero, suc, ◌+◌\nfrom std.Path use refl, ◌≡◌\n\n";
const right = header.replace("zero, suc,", "zero,") + "add-zero : (n : ℕ) → n + zero ≡ n\nadd-zero n = refl\n";
const wide = (n) => header + Array.from({ length: n }, (_, i) => `d${i} : ℕ\nd${i} = suc (suc zero)\n`).join("");
const rss = () => Math.round(Number(execSync("ps -eo rss,args | grep -E 'pw/browsers|ms-playwright' | grep -v grep | awk '{s+=$1} END {print s}'").toString().trim() || 0) / 1024);

const browser = await playwright[which].launch();
const page = await (await browser.newContext()).newPage();
await page.goto(`http://localhost:${server.address().port}/check/`);
async function check(text) {
  await page.evaluate((t) => { const e = document.getElementById("source"); e.style.display = "none"; e.value = t; document.getElementById("verdict").hidden = true; document.getElementById("check").click(); }, text);
  const t0 = Date.now();
  await page.waitForFunction(() => !document.getElementById("verdict").hidden, null, { timeout: 300000 });
  return [await page.evaluate(() => document.getElementById("result").textContent), Date.now() - t0];
}
const first = await check(right);
const runs = [];
for (let i = 0; i < 20; i++) runs.push(await check(right));
const before = rss();
const big = await check(wide(20000));
const peak = rss();
const again = await check(right);
await new Promise((r) => setTimeout(r, 3000));
console.log(`${which}: first check ${first[0]} ${first[1]} ms; 20 in a row: ${[...new Set(runs.map((r) => r[0]))].join(",")}, ${Math.min(...runs.map((r) => r[1]))} to ${Math.max(...runs.map((r) => r[1]))} ms`);
console.log(`${which}: browser RSS after 20 checks ${before} MiB; after the large text (${big[0]}, ${big[1]} ms) ${peak} MiB; right again (${again[0]}) ${rss()} MiB`);
await browser.close(); server.close();
