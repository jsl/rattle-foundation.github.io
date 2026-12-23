#!/usr/bin/env python3
"""Checks out/ after build.py: python check.py [--links]. With --links it also opens every address outside of the site."""
import html.parser, pathlib, re, sys, urllib.request

ROOT = pathlib.Path(__file__).parent
OUT = ROOT / "out"
errors = []


class Page(html.parser.HTMLParser):
    def __init__(self):
        super().__init__()
        self.links, self.loads, self.levels, self.ids, self.meta, self.title, self.inside, self.images = [], [], [], set(), {}, "", None, []

    def handle_starttag(self, tag, attrs):
        a = dict(attrs)
        self.inside = tag
        if "id" in a:
            self.ids.add(a["id"])
        if tag == "a":
            self.links.append(a["href"])
        if tag == "script" and "src" in a:
            scripts.append(a["src"])
        if tag in ("img", "script", "source", "iframe") or tag == "link" and a.get("rel") not in ("canonical",):
            self.loads += [v for k, v in a.items() if k in ("src", "href", "srcset")]
        if tag == "img" and "alt" not in a:
            errors.append("an image without alt")
        if tag == "meta":
            self.meta[a.get("name") or a.get("property")] = a.get("content")
        if re.fullmatch(r"h[1-6]", tag):
            self.levels.append(int(tag[1]))

    def handle_data(self, data):
        if self.inside == "title":
            self.title += data

    def handle_endtag(self, tag):
        self.inside = None


def exists(address):
    path = OUT / address.split("?")[0].lstrip("/")
    return path.is_file() or (path / "index.html").is_file()


# The only script of the site is the one of the check page, which runs the proof checker in a worker of the visitor's tab.
# Its text goes nowhere: the page loads nothing from another server (checked below), and no other page has a script.
scripts = []
outside, titles = set(), {}
for file in sorted(OUT.rglob("*.html")):
    name, page = file.relative_to(OUT).as_posix(), Page()
    text = file.read_text(encoding="utf-8")
    page.feed(text)
    if "{{" in text:
        errors.append(f"{name}: a {{{{name}}}} was left in the text")
    if page.levels.count(1) != 1 or page.levels[0] != 1 or any(b > a + 1 for a, b in zip(page.levels, page.levels[1:])):
        errors.append(f"{name}: headings {page.levels}")
    if not 10 <= len(page.title.strip()) <= 70:
        errors.append(f"{name}: a title of {len(page.title.strip())} characters")
    if name != "404.html" and not 70 <= len(page.meta["description"]) <= 175:
        errors.append(f"{name}: a description of {len(page.meta['description'])} characters")
    if titles.setdefault(page.title, name) != name:
        errors.append(f"{name}: the same title as {titles[page.title]}")
    if name != "check/index.html" and scripts:
        errors.append(f"{name}: a script {scripts}")
    if name == "check/index.html" and scripts != ["/try/try.js"]:
        errors.append(f"{name}: scripts {scripts}")
    scripts.clear()
    for it in page.loads:
        if re.match(r"(https?:)?//", it) or not exists(it):
            errors.append(f"{name}: loads {it}")
    for it in page.links:
        if it.startswith("http"):
            outside.add(it)
        elif it.startswith("#"):
            if it[1:] not in page.ids:
                errors.append(f"{name}: no {it}")
        elif not exists(it.split("#")[0]):
            errors.append(f"{name}: no page {it}")
    outside.update(re.findall(r"https://[^\s<\"]+/releases/download/[^\s<\"]+", text))

for name in re.findall(r"url\(([^)]+)\)", (OUT / "style.css").read_text(encoding="utf-8")):
    if not exists(name):
        errors.append(f"style.css: no {name}")

if "--links" in sys.argv:
    for it in sorted(outside):
        try:
            request = urllib.request.Request(it, method="HEAD", headers={"User-Agent": "Mozilla/5.0 (link check)"})
            status = urllib.request.urlopen(request, timeout=30).status
        except Exception as e:
            status = getattr(e, "code", e)
        print(status, it)
        if status != 200:
            errors.append(f"{status}: {it}")

size = sum(f.stat().st_size for f in OUT.rglob("*") if f.name in ("index.html", "style.css", "logo.svg") and f.parent == OUT) + sum(f.stat().st_size for f in (OUT / "fonts").glob("*.woff2"))
print(f"{len(titles)} pages, {len(outside)} addresses outside, the first page weighs {size // 1000} kB with all fonts")
print("\n".join(errors) or "ok")
sys.exit(bool(errors))
