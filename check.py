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

# The /try/ page: with the switch off, nothing of it may be left; with it on, the two files have to be the ones that try-files.txt names.
import hashlib, json, tomllib
site = tomllib.loads((ROOT / "site.toml").read_text(encoding="utf-8"))
if site.get("try", True):
    for line in (ROOT / "try-files.txt").read_text(encoding="utf-8").splitlines():
        if not line.strip() or line.startswith("#"):
            continue
        name, size, sha = line.split()[:3]
        path = OUT / "try" / name
        if not path.is_file():
            errors.append(f"try/{name}: missing (python fetch.py brings it)")
        elif path.stat().st_size != int(size) or hashlib.sha256(path.read_bytes()).hexdigest() != sha:
            errors.append(f"try/{name}: not the file that try-files.txt names")
else:
    if (OUT / "try").exists() or (OUT / "check").exists():
        errors.append("try is off, but out/ has try/ or check/")
    for file in OUT.rglob("*"):
        if file.suffix in (".html", ".xml", ".txt") and re.search(r"/check/|/try/", file.read_text(encoding="utf-8", errors="ignore")):
            errors.append(f"try is off, but {file.relative_to(OUT).as_posix()} names /check/ or /try/")

# release.json is what the installers believe: it has to fit site.toml, the pages and the scripts.
try:
    release = json.loads((OUT / "release.json").read_text(encoding="utf-8"))
except Exception as e:
    release = {}
    errors.append(f"release.json: {e}")
if release:
    if (OUT / "releases" / f"{release.get('tag')}.json").read_text(encoding="utf-8") != (OUT / "release.json").read_text(encoding="utf-8"):
        errors.append("releases/TAG.json is not release.json")
    if release.get("tag") != site["tag"] or release.get("name") != site["release"]:
        errors.append("release.json: tag or name differs from site.toml")
    if not release.get("repo", "").startswith("https://github.com/") or release.get("sums_file") != "SHA256SUMS":
        errors.append("release.json: repo or sums_file")
    for os_, ext, size in (("linux", (".tar.gz", ".tar.xz"), site["linux_size"]), ("windows", (".zip",), site["windows_size"])):
        file, sha, n, unpacked = (release.get(f"{os_}_{k}") for k in ("file", "sha256", "bytes", "unpacked_bytes"))
        if not (isinstance(file, str) and file.startswith(f"rattle-x86_64-{os_}") and file.endswith(ext)):
            errors.append(f"release.json: {os_}_file {file!r}")
        if not (isinstance(sha, str) and re.fullmatch(r"[0-9a-f]{64}", sha)):
            errors.append(f"release.json: {os_}_sha256 is not 64 lower-case hex digits")
        if not (isinstance(n, int) and isinstance(unpacked, int) and 0 < n < unpacked):
            errors.append(f"release.json: {os_}_bytes and {os_}_unpacked_bytes")
        elif f"{round(n / 1e6)} MB" != size:
            errors.append(f"release.json: {os_}_bytes is {n}, and site.toml says {size}")
    if isinstance(release.get("linux_bytes"), int) and isinstance(release.get("linux_unpacked_bytes"), int):
        need = (release["linux_bytes"] + release["linux_unpacked_bytes"]) / 1e9
        if float(site["linux_disk"].split()[0]) < need:
            errors.append(f"site.toml: linux_disk is {site['linux_disk']}, and the installer needs {need:.1f} GB")
    page = (OUT / "install" / "index.html").read_text(encoding="utf-8")
    for line in (f"curl -fsSL {site['url']}/install.sh | sh", f"irm {site['url']}/install.ps1 | iex", f"releases/download/{site['tag']}/{release.get('linux_file')}"):
        if line not in page:
            errors.append(f"install/: the page does not say {line}")
    # The scripts: plain ASCII, LF, and one call in the last line, so that a cut download runs nothing.
    for name, last in (("install.sh", 'main "$@"'), ("install.ps1", "Install-Rattle @args")):
        raw = (OUT / name).read_bytes()
        if b"\r" in raw or any(b > 127 for b in raw):
            errors.append(f"{name}: not plain ASCII with LF")
        if raw.decode("ascii", "replace").rstrip("\n").splitlines()[-1] != last:
            errors.append(f"{name}: the last line is not {last}")
        if not raw.endswith(b"\n"):
            errors.append(f"{name}: no newline at the end")

size = sum(f.stat().st_size for f in OUT.rglob("*") if f.name in ("index.html", "style.css", "logo.svg") and f.parent == OUT) + sum(f.stat().st_size for f in (OUT / "fonts").glob("*.woff2"))
print(f"{len(titles)} pages, {len(outside)} addresses outside, the first page weighs {size // 1000} kB with all fonts")
print("\n".join(errors) or "ok")
sys.exit(bool(errors))
