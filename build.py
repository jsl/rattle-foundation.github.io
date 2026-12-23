#!/usr/bin/env python3
"""Builds the site into out/: python build.py. Needs Python 3.11 and nothing else.

pages/NAME.html starts with "key: value" lines, then a blank line, then the page's own HTML.
{{key}} is replaced from site.toml, so a new release changes one file."""
import html, json, pathlib, re, shutil, tomllib

ROOT = pathlib.Path(__file__).parent
OUT = ROOT / "out"
SITE = tomllib.loads((ROOT / "site.toml").read_text(encoding="utf-8"))
URL = SITE["url"]
NAV = [("/install/", "Install"), ("/proofs/", "Proofs"), ("/rust/", "From Rust"), ("/project/", "Project")]


def fill(text):
    return re.sub(r"\{\{(\w+)\}\}", lambda m: SITE[m[1]], text)


def page(path):
    head, body = path.read_text(encoding="utf-8").split("\n\n", 1)
    meta = dict(line.split(": ", 1) for line in fill(head).splitlines())
    here = "/" if path.stem == "index" else f"/{path.stem}/"
    title, about = html.escape(meta["title"]), html.escape(meta["description"])
    links = "".join(f'<li><a href="{to}"{" aria-current=page" if to == here else ""}>{name}</a></li>' for to, name in NAV)
    links += f'<li><a href="{SITE["repo"]}">GitHub</a></li>'
    # The name that Google shows above a result is read from this (developers.google.com/search/docs/appearance/site-names).
    name = {"@context": "https://schema.org", "@type": "WebSite", "name": "Rattle", "alternateName": "Rattle programming language", "url": URL + "/"}
    extra = f'<script type="application/ld+json">{json.dumps(name)}</script>\n' if here == "/" else ""
    find = '<meta name="robots" content="noindex">' if path.stem == "404" else f'<link rel="canonical" href="{URL}{here}">'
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
<link rel="stylesheet" href="/style.css">
{extra}</head>
<body>
<a class="skip" href="#main">Skip to content</a>
<div class="page">
<header>
<a class="logo" href="/"><picture><source srcset="/logo-dark.svg" media="(prefers-color-scheme: dark)"><img src="/logo.svg" width="1228" height="330" alt="Rattle, first page"></picture></a>
<nav aria-label="Main"><ul>{links}</ul></nav>
</header>
<main id="main">
{body.strip()}
</main>
<footer>
<p>An independent project by volunteers. Anthropic created Rattle, and neither runs nor endorses this project.</p>
<p><a href="{{{{repo}}}}">Source</a> under <a href="{{{{repo}}}}/blob/main/LICENSE">Apache 2.0</a>. <a href="{{{{chat}}}}">Discord</a>. <a href="{{{{repo}}}}/security/advisories/new">Report a security hole</a>. <a href="{{{{siterepo}}}}">Correct this page</a>.</p>
</footer>
</div>
</body>
</html>
""")


def main():
    shutil.copytree(ROOT / "static", OUT, dirs_exist_ok=True)
    addresses = []
    for path in sorted((ROOT / "pages").glob("*.html")):
        here, text = page(path)
        if path.stem == "404":
            (OUT / "404.html").write_text(text, encoding="utf-8", newline="\n")
            continue
        folder = OUT / here.strip("/")
        folder.mkdir(exist_ok=True)
        (folder / "index.html").write_text(text, encoding="utf-8", newline="\n")
        addresses.append(here)
    urls = "".join(f"<url><loc>{URL}{it}</loc><lastmod>{SITE['changed']}</lastmod></url>\n" for it in addresses)
    (OUT / "sitemap.xml").write_text(f'<?xml version="1.0" encoding="UTF-8"?>\n<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">\n{urls}</urlset>\n', encoding="utf-8", newline="\n")
    (OUT / "robots.txt").write_text(f"User-agent: *\nAllow: /\n\nSitemap: {URL}/sitemap.xml\n", encoding="utf-8", newline="\n")
    print(f"{len(addresses)} pages in {OUT}")


if __name__ == "__main__":
    main()
