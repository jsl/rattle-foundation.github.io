#!/usr/bin/env python3
"""Measures every page of out/ in Chrome, from the smallest phone to a wide screen: python layout.py. Needs Chrome.

It fails if a page scrolls sideways, if something sticks out of the column, if a button on a phone doesn't reach
from edge to edge, if the menu breaks into two lines, or if something to tap or to read is too small."""
import functools, http.server, json, pathlib, re, shutil, subprocess, sys, tempfile, threading

ROOT = pathlib.Path(__file__).parent
WIDTHS = [320, 344, 360, 375, 390, 412, 430, 480, 544, 600, 768, 820, 912, 1024, 1280, 1920]
PLACES = ["google-chrome", "chromium", "chrome", r"C:\Program Files\Google\Chrome\Application\chrome.exe", "/Applications/Google Chrome.app/Contents/MacOS/Google Chrome"]
MEASURE = """<!doctype html><meta charset="utf-8"><body><script>
const pages = PAGES, widths = WIDTHS, found = [];
function look(frame, page, width) {
  const d = frame.contentDocument, view = frame.contentWindow, say = text => found.push(`${page} at ${width}: ${text}`);
  if (d.documentElement.scrollWidth > d.documentElement.clientWidth) say(`scrolls sideways, ${d.documentElement.scrollWidth} wide`);
  for (const box of d.querySelectorAll('.page')) {
  const style = view.getComputedStyle(box), edge = box.getBoundingClientRect();
  const left = edge.left + parseFloat(style.paddingLeft), right = edge.right - parseFloat(style.paddingRight);
  const name = it => `<${it.tagName.toLowerCase()} class="${it.getAttribute('class') || ''}"> ${it.textContent.trim().slice(0, 30)}`;
  for (const it of box.querySelectorAll('*')) {
    if (it.closest('svg, pre, .scroll') && !it.matches('pre, .scroll')) continue;
    const r = it.getBoundingClientRect();
    const bleeds = it.matches('pre, .editor') && width <= 544, l = bleeds ? 0 : left, q = bleeds ? width : right;
    if (r.width && (r.right > q + 1 || r.left < l - 1)) say(`sticks out: ${name(it)}`);
    if (it.childNodes.length && [...it.childNodes].some(n => n.nodeType == 3 && n.data.trim()) && parseFloat(view.getComputedStyle(it).fontSize) < 12) say(`small text: ${name(it)}`);
  }
  for (const it of box.querySelectorAll('.button, .second')) {
    const r = it.getBoundingClientRect();
    if (width <= 544 && (Math.abs(r.left - left) > 1 || Math.abs(r.right - right) > 1)) say(`not from edge to edge: ${name(it)}, ${Math.round(r.left)} to ${Math.round(r.right)} of ${Math.round(left)} to ${Math.round(right)}`);
  }
  const group = [...box.querySelectorAll('.get > a')].map(it => it.getBoundingClientRect());
  if (group.length && new Set(group.map(r => Math.round(r.width))).size > 1) say('buttons of unequal width');
  if (group.length && width > 544 && width <= 832 && (new Set(group.map(r => Math.round(r.top))).size > 1 || Math.abs(group.at(-1).right - right) > 1)) say('the buttons don\\'t fill their row');
  for (const it of box.querySelectorAll('.button, .second, nav a, summary, .steps a')) if (it.offsetParent && it.getBoundingClientRect().height < 43.5) say(`${it.getBoundingClientRect().height} high to tap: ${name(it)}`);
  for (const it of box.querySelectorAll('footer li a')) if (it.getBoundingClientRect().height < 36) say(`${it.getBoundingClientRect().height} high to tap: ${name(it)}`);
  if (new Set([...box.querySelectorAll('nav a')].filter(it => it.offsetParent).map(it => Math.round(it.getBoundingClientRect().top))).size > 1) say('the menu has two lines');
  for (const it of box.querySelectorAll('.pair pre:first-of-type')) if (width >= 360 && it.scrollWidth > it.clientWidth + 1) say(`the example is cut off by ${it.scrollWidth - it.clientWidth}`);
  }
}
(async () => {
  for (const page of pages) for (const width of widths) {
    const frame = document.createElement('iframe');
    frame.style = `width:${width}px;height:900px;border:0`;
    frame.src = page;
    document.body.append(frame);
    await new Promise(done => frame.onload = done);
    await frame.contentDocument.fonts.ready;
    look(frame, page, width);
    frame.remove();
  }
  document.body.textContent = 'RESULT' + JSON.stringify(found) + 'END';
})();
</script>"""


def main():
    chrome = next((it for it in PLACES if shutil.which(it)), None) or sys.exit("no Chrome found")
    with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as t:
        site = pathlib.Path(t) / "site"
        shutil.copytree(ROOT / "out", site)
        pages = ["/" + it.parent.relative_to(site).as_posix().strip(".") + ("/" if it.parent != site else "") for it in sorted(site.rglob("index.html"))]
        (site / "measure.html").write_text(MEASURE.replace("PAGES", json.dumps(pages)).replace("WIDTHS", json.dumps(WIDTHS)), encoding="utf-8")
        handler = functools.partial(type("Quiet", (http.server.SimpleHTTPRequestHandler,), {"log_message": lambda *a: None}), directory=str(site))
        server = http.server.ThreadingHTTPServer(("127.0.0.1", 0), handler)
        threading.Thread(target=server.serve_forever, daemon=True).start()
        command = [chrome, "--headless=new", "--disable-gpu", "--no-first-run", "--no-sandbox", "--hide-scrollbars", f"--user-data-dir={t}/profile", "--window-size=2000,1000", "--virtual-time-budget=120000", "--dump-dom", f"http://127.0.0.1:{server.server_port}/measure.html"]
        out = subprocess.run(command, capture_output=True, text=True, encoding="utf-8", timeout=240).stdout
        server.shutdown()
    result = re.search(r"RESULT(.*)END", out, re.S) or sys.exit("Chrome gave no result")
    found = json.loads(result[1].replace("&lt;", "<").replace("&gt;", ">").replace("&amp;", "&"))
    print("\n".join(found) or f"ok: {len(pages)} pages at {len(WIDTHS)} widths")
    sys.exit(bool(found))


if __name__ == "__main__":
    main()
