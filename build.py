#!/usr/bin/env python3
"""Builds the site into out/: python build.py. Needs Python 3.11 and nothing else.

pages/NAME.html starts with "key: value" lines, then a blank line, then the page's own HTML.
{{key}} is replaced from site.toml, so a new release changes one file."""
import datetime, hashlib, html, json, math, sys, pathlib, re, shutil, tomllib

import examples

ROOT = pathlib.Path(__file__).parent
OUT = ROOT / "out"
SITE = tomllib.loads((ROOT / "site.toml").read_text(encoding="utf-8"))
URL = SITE["url"]

# The files of every release come from data/releases/TAG.json (made by release_data.py from the files themselves). The numbers
# on the pages, release.json (for install.sh and install.ps1) and releases.json (for tools) are all made from it.
DATA = {p.stem: json.loads(p.read_text(encoding="utf-8")) for p in sorted((ROOT / "data" / "releases").glob("*.json"))}


def _key(rel):
    return rel["date"], [int(x) if x.isdigit() else x for x in re.split(r"[.-]", rel["version"])]


RELEASES = sorted(DATA.values(), key=_key, reverse=True)  # newest first
CURRENT = DATA[SITE["tag"]]
SITE["release"] = CURRENT["name"]
SITE["released"] = datetime.date.fromisoformat(CURRENT["date"]).strftime("%d %B %Y").lstrip("0")
SITE["sums_file"] = "SHA256SUMS"
for _os in ("linux", "windows"):
    _a = next(a for a in CURRENT["artifacts"] if a["product"] == "rattle" and a["os"] == _os)
    SITE[f"{_os}_file"], SITE[f"{_os}_bytes"], SITE[f"{_os}_sha256"], SITE[f"{_os}_unpacked_bytes"] = _a["file"], _a["bytes"], _a["sha256"], _a["unpacked_bytes"]
    SITE[f"{_os}_size"] = f"{round(_a['bytes'] / 1e6)} MB"
    if _os == "linux":  # the archive and what it unpacks to are on disk together for a moment
        SITE["linux_disk"] = f"{math.ceil((_a['bytes'] + _a['unpacked_bytes']) / 1e9)} GB"
# Browsers keep a file for ten minutes. A changed style gets a new address, so a new page never meets an old style.
STYLE = "/style.css?" + hashlib.sha256((ROOT / "static/style.css").read_bytes()).hexdigest()[:10]
NAV = [("/install/", "Install"), ("/examples/", "Examples"), ("/check/", "Try"), ("/proofs/", "Proofs"), ("/rust/", '<span class="wide">From&nbsp;</span>Rust'), ("/project/", "Project")]


# The mark of Discord is from simpleicons.org (CC0).
ICONS = {
    "star": '<svg viewBox="0 0 24 24" width="18" height="18" aria-hidden="true"><path fill="none" stroke="currentColor" stroke-width="2" stroke-linejoin="round" d="M12 2.6l2.9 5.9 6.5.95-4.7 4.6 1.1 6.45L12 17.45 6.2 20.5l1.1-6.45-4.7-4.6 6.5-.95z"/></svg>',
    "talk": '<svg viewBox="0 0 24 24" width="18" height="18" aria-hidden="true"><path fill="currentColor" d="M20.317 4.3698a19.7913 19.7913 0 00-4.8851-1.5152.0741.0741 0 00-.0785.0371c-.211.3753-.4447.8648-.6083 1.2495-1.8447-.2762-3.68-.2762-5.4868 0-.1636-.3933-.4058-.8742-.6177-1.2495a.077.077 0 00-.0785-.037 19.7363 19.7363 0 00-4.8852 1.515.0699.0699 0 00-.0321.0277C.5334 9.0458-.319 13.5799.0992 18.0578a.0824.0824 0 00.0312.0561c2.0528 1.5076 4.0413 2.4228 5.9929 3.0294a.0777.0777 0 00.0842-.0276c.4616-.6304.8731-1.2952 1.226-1.9942a.076.076 0 00-.0416-.1057c-.6528-.2476-1.2743-.5495-1.8722-.8923a.077.077 0 01-.0076-.1277c.1258-.0943.2517-.1923.3718-.2914a.0743.0743 0 01.0776-.0105c3.9278 1.7933 8.18 1.7933 12.0614 0a.0739.0739 0 01.0785.0095c.1202.099.246.1981.3728.2924a.077.077 0 01-.0066.1276 12.2986 12.2986 0 01-1.873.8914.0766.0766 0 00-.0407.1067c.3604.698.7719 1.3628 1.225 1.9932a.076.076 0 00.0842.0286c1.961-.6067 3.9495-1.5219 6.0023-3.0294a.077.077 0 00.0313-.0552c.5004-5.177-.8382-9.6739-3.5485-13.6604a.061.061 0 00-.0312-.0286zM8.02 15.3312c-1.1825 0-2.1569-1.0857-2.1569-2.419 0-1.3332.9555-2.4189 2.157-2.4189 1.2108 0 2.1757 1.0952 2.1568 2.419 0 1.3332-.9555 2.4189-2.1569 2.4189zm7.9748 0c-1.1825 0-2.1569-1.0857-2.1569-2.419 0-1.3332.9554-2.4189 2.1569-2.4189 1.2108 0 2.1757 1.0952 2.1568 2.419 0 1.3332-.946 2.4189-2.1568 2.4189Z"/></svg>',
}


# One switch in site.toml: try = false leaves out the page /check/, its menu entry and the files of /try/.
TRY = SITE.get("try", True)
if not TRY:
    NAV = [it for it in NAV if it[0] != "/check/"]


def fill(text):
    return re.sub(r"\{\{(\w+)\}\}", lambda m: (SITE | ICONS)[m[1]], text)


def page(path):
    head, body = path.read_text(encoding="utf-8").split("\n\n", 1)
    meta = dict(line.split(": ", 1) for line in fill(head).splitlines())
    here = "/" if path.stem == "index" else f"/{path.stem}/"
    return render(meta, body, here, path.stem == "404")


def render(meta, body, here, is404=False):
    if "class=\"page" not in body:
        body = f'<div class="page">\n{body.strip()}\n</div>'
    title, about = html.escape(meta["title"]), html.escape(meta["description"])
    links = "".join(f'<li><a href="{to}"{" aria-current=page" if to == here else ""}>{name}</a></li>' for to, name in NAV)
    links += f'<li><a href="{SITE["repo"]}">GitHub</a></li>'
    # The name that Google shows above a result is read from this (developers.google.com/search/docs/appearance/site-names).
    name = {"@context": "https://schema.org", "@type": "WebSite", "name": "Rattle", "alternateName": "Rattle programming language", "url": URL + "/"}
    extra = f'<script type="application/ld+json">{json.dumps(name)}</script>\n' if here == "/" else ""
    # The one page with a script of its own: the check page, which runs the proof checker in a worker.
    if "script" in meta:
        extra += f'<script src="{meta["script"]}" defer></script>\n'
    find = '<meta name="robots" content="noindex">' if is404 else f'<link rel="canonical" href="{URL}{here}">'
    return here, fill(f"""<!doctype html>
<html lang="en">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>{title}</title>
<meta name="description" content="{about}">
{find}
<meta property="og:type" content="website">
<meta property="og:site_name" content="Rattle">
<meta property="og:title" content="{title}">
<meta property="og:description" content="{about}">
<meta property="og:url" content="{URL}{here}">
<meta property="og:image" content="{URL}/social.png">
<meta property="og:image:width" content="1200">
<meta property="og:image:height" content="630">
<meta property="og:image:alt" content="Rattle. Write it like Rust. Prove that it works.">
<meta name="twitter:card" content="summary_large_image">
<link rel="icon" href="/favicon.ico" sizes="32x32">
<link rel="icon" href="/favicon.svg" type="image/svg+xml">
<link rel="icon" href="/icon-192.png" sizes="192x192" type="image/png">
<link rel="apple-touch-icon" href="/apple-touch-icon.png">
<link rel="manifest" href="/site.webmanifest">
<meta name="theme-color" content="#d87758">
<link rel="preload" href="/fonts/title.woff2" as="font" type="font/woff2" crossorigin>
<link rel="preload" href="/fonts/text.woff2" as="font" type="font/woff2" crossorigin>
<link rel="stylesheet" href="{STYLE}">
{extra}</head>
<body>
<a class="skip" href="#main">Skip to content</a>
<header class="page">
<a class="logo" href="/"><picture><source srcset="/logo-dark.svg" media="(prefers-color-scheme: dark)"><img src="/logo.svg" width="1228" height="330" alt="Rattle, first page"></picture></a>
<nav aria-label="Main"><ul>{links}</ul></nav>
</header>
<main id="main">
{body.strip()}
</main>
<footer class="page">
<p>An independent project by volunteers. Anthropic created Rattle, and neither runs nor endorses this project.</p>
<ul>
<li><a href="{{{{repo}}}}">Star on GitHub</a></li>
<li><a href="{{{{chat}}}}">Join the Discord</a></li>
<li><a href="{{{{repo}}}}/blob/main/LICENSE">Apache 2.0</a></li>
<li><a href="{{{{repo}}}}/security/advisories/new">Report a security hole</a></li>
<li><a href="{{{{siterepo}}}}">Correct this page</a></li>
</ul>
</footer>
</body>
</html>
""")


def release_json(rel):
    """What install.sh and install.ps1 read. One "key": value per line, so that a shell can read it with sed."""
    f = {os_: next(a for a in rel["artifacts"] if a["product"] == "rattle" and a["os"] == os_) for os_ in ("linux", "windows")}
    data = {"schema": 1, "tag": rel["tag"], "name": rel["name"], "released": datetime.date.fromisoformat(rel["date"]).strftime("%d %B %Y").lstrip("0"),
            "repo": SITE["repo"], "sums_file": "SHA256SUMS"}
    for os_, a in f.items():
        data |= {f"{os_}_file": a["file"], f"{os_}_bytes": a["bytes"], f"{os_}_sha256": a["sha256"], f"{os_}_unpacked_bytes": a["unpacked_bytes"]}
    return "{\n" + ",\n".join(f"  {json.dumps(k)}: {json.dumps(v)}" for k, v in data.items()) + "\n}\n"


def releases_json():
    """What tools read instead of GitHub's API: every release, newest first, with the facts about each file. Fields are only ever added."""
    out = []
    for rel in RELEASES:
        base = f"{SITE['repo']}/releases/download/{rel['tag']}"
        arts = [{"product": a["product"], "os": a["os"], "arch": a["arch"], "url": f"{base}/{a['file']}", "file": a["file"], "archive": a["archive"],
                 "bytes": a["bytes"], "unpacked_bytes": a["unpacked_bytes"], "sha256": a["sha256"], "sha512": a["sha512"], "folder": a["folder"],
                 "bin": a["bin"], "can_prove": a["can_prove"], "needs": a["needs"]} for a in rel["artifacts"]]
        out.append({"version": rel["version"], "tag": rel["tag"], "date": rel["date"], "preview": "preview" in rel["version"],
                    "page": f"{SITE['repo']}/releases/tag/{rel['tag']}", "artifacts": arts})
    return json.dumps({"schema": 1, "releases": out}, indent=2) + "\n"


def main():
    shutil.copytree(ROOT / "static", OUT, dirs_exist_ok=True, ignore=None if TRY else shutil.ignore_patterns("try"))
    (OUT / "releases").mkdir(exist_ok=True)
    (OUT / "release.json").write_text(release_json(CURRENT), encoding="utf-8", newline="\n")
    for rel in RELEASES:
        (OUT / "releases" / f"{rel['tag']}.json").write_text(release_json(rel), encoding="utf-8", newline="\n")
    (OUT / "releases.json").write_text(releases_json(), encoding="utf-8", newline="\n")
    addresses = []
    for path in sorted((ROOT / "pages").glob("*.html")):
        if path.stem == "check" and not TRY:
            continue
        here, text = page(path)
        if path.stem == "404":
            (OUT / "404.html").write_text(text, encoding="utf-8", newline="\n")
            continue
        folder = OUT / here.strip("/")
        folder.mkdir(exist_ok=True)
        (folder / "index.html").write_text(text, encoding="utf-8", newline="\n")
        addresses.append(here)
    for here, meta, body in examples.pages():
        folder = OUT / here.strip("/")
        folder.mkdir(parents=True, exist_ok=True)
        (folder / "index.html").write_text(render(meta, body, here)[1], encoding="utf-8", newline="\n")
        addresses.append(here)
    urls = "".join(f"<url><loc>{URL}{it}</loc><lastmod>{SITE['changed']}</lastmod></url>\n" for it in addresses)
    (OUT / "sitemap.xml").write_text(f'<?xml version="1.0" encoding="UTF-8"?>\n<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">\n{urls}</urlset>\n', encoding="utf-8", newline="\n")
    (OUT / "robots.txt").write_text(f"User-agent: *\nAllow: /\n\nSitemap: {URL}/sitemap.xml\n", encoding="utf-8", newline="\n")
    print(f"{len(addresses)} pages in {OUT}")


if __name__ == "__main__":
    main()
