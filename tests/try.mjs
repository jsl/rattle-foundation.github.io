// Tests of the check page: "Accepted" may come from one place only, the checker's own exit status 0 after a full run.
// Everything else must read "No verdict" (or "Refused" where the checker refuses), and never "Accepted".
//
//   node tests/try.mjs OUT_DIR [chromium|firefox|webkit]
//
// OUT_DIR is the built site (python build.py) with static/try/antt.wasm.gz and std.bin.gz put in out/try/.
// Needs Node 22 and Playwright (`npm i playwright`, `npx playwright install chromium firefox webkit`).
import http from "node:http";
import fs from "node:fs";
import path from "node:path";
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
const base = `http://localhost:${server.address().port}`;

const header = "from std.Nat use ℕ, zero, suc, ◌+◌\nfrom std.Path use refl, ◌≡◌\n\n";
const right = header.replace("zero, suc,", "zero,") + "add-zero : (n : ℕ) → n + zero ≡ n\nadd-zero n = refl\n";
const wrong = header + "add-one : (n : ℕ) → n + suc zero ≡ n\nadd-one n = refl\n";
const deep = (n) => header + "big : ℕ\nbig = " + "suc (".repeat(n) + "zero" + ")".repeat(n) + "\n";
const wide = (n) => header + Array.from({ length: n }, (_, i) => `d${i} : ℕ\nd${i} = suc (suc zero)\n`).join("");

const failures = [];
const ok = (cond, what) => { console.log(`${cond ? "ok  " : "FAIL"} ${what}`); if (!cond) failures.push(what); };
const browser = await playwright[which].launch();

async function open(setup) {
  const context = await browser.newContext();
  const page = await context.newPage();
  if (setup) await setup(page);
  await page.goto(`${base}/check/`);
  return page;
}
const shown = (page) => page.evaluate(() => {
  const v = document.getElementById("verdict");
  return v.hidden ? null : document.getElementById("result").textContent;
});
async function put(page, text) { await page.evaluate((t) => { document.getElementById("source").value = t; }, text); }
async function waitVerdict(page, ms = 180000) { await page.waitForFunction(() => !document.getElementById("verdict").hidden, null, { timeout: ms }); return shown(page); }

// 1. the two answers, and a right one after a wrong one
{
  const page = await open();
  await put(page, right); await page.click("#check");
  ok(await waitVerdict(page) === "Accepted.", "a right theorem is accepted");
  await put(page, wrong); await page.click("#check");
  await page.waitForFunction(() => document.getElementById("result").textContent !== "Accepted.");
  ok(await waitVerdict(page) === "Refused.", "a wrong theorem is refused");
  await put(page, right); await page.click("#check");
  await page.waitForFunction(() => document.getElementById("result").textContent === "Accepted.");
  ok(true, "a right theorem after a wrong one is accepted again");
  await page.context().close();
}

// 2. a limit: a text nested far deeper than the stack. Whatever ends it (the checker's own refusal or the browser's call stack), it is no verdict.
{
  const page = await open();
  await put(page, deep(30000)); await page.click("#check");
  const r = await waitVerdict(page);
  ok(r === "No verdict.", `a text that is too deep gives "No verdict" (got ${r})`);
  await put(page, right); await page.click("#check");
  await page.waitForFunction(() => document.getElementById("result").textContent === "Accepted.", null, { timeout: 180000 });
  ok(true, "the check after a limit is right again");
  await page.context().close();
}

// 3. the memory limit: a text that needs more than the module may hold
{
  const page = await open();
  await put(page, wide(20000)); await page.click("#check");
  const r = await waitVerdict(page);
  ok(r === "No verdict.", `a text that needs too much memory gives "No verdict" (got ${r})`);
  await put(page, wrong); await page.click("#check");
  await page.waitForFunction(() => document.getElementById("result").textContent === "Refused.", null, { timeout: 180000 });
  ok(true, "the check after the memory limit is right again");
  await page.context().close();
}

// 4. Stop in the middle of a check: nothing is shown, and a new check answers for itself
{
  const page = await open();
  await put(page, right); await page.click("#check");
  await page.waitForTimeout(40); await page.click("#stop");
  await page.waitForTimeout(1500);
  ok(await shown(page) === null, "Stop leaves no verdict, and an answer that was on its way does not appear");
  await put(page, wrong); await page.click("#check");
  ok(await waitVerdict(page) === "Refused.", "the check after Stop answers for its own text (not the stopped one)");
  await page.context().close();
}

// 5. a reload in the middle of a check
{
  const page = await open();
  await put(page, right); await page.click("#check");
  await page.waitForTimeout(60);
  await page.reload();
  await page.waitForTimeout(1500);
  ok(await shown(page) === null, "after a reload no old verdict is shown");
  await page.context().close();
}

// 6. the checker cannot be had (the file is missing, or the worker dies): no verdict, and certainly not Accepted
{
  const page = await open(async (p) => { await p.route("**/try/antt.wasm.gz*", (r) => r.abort()); });
  await put(page, right); await page.click("#check");
  const r = await waitVerdict(page, 60000);
  ok(r !== "Accepted." && r !== null, `a checker that cannot be fetched gives no "Accepted" (got ${r})`);
  await page.context().close();
}
{
  const page = await open(async (p) => { await p.route("**/try/antt.wasm.gz*", (r) => r.fulfill({ status: 200, body: Buffer.from("not a module") })); });
  await put(page, right); await page.click("#check");
  const r = await waitVerdict(page, 60000);
  ok(r !== "Accepted." && r !== null, `a checker that is not a module gives no "Accepted" (got ${r})`);
  await page.context().close();
}
{
  // the worker script itself fails to load
  const page = await open(async (p) => { await p.route("**/try/worker.js*", (r) => r.abort()); });
  await put(page, right); await page.click("#check");
  const r = await waitVerdict(page, 60000);
  ok(r !== "Accepted." && r !== null, `a worker that does not start gives no "Accepted" (got ${r})`);
  await page.context().close();
}

await browser.close();
server.close();
console.log(failures.length ? `${failures.length} FAILED` : "all passed");
process.exit(failures.length ? 1 : 0);
