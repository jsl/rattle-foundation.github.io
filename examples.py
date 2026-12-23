"""The pages of "Rattle by example": /examples/ and /examples/NAME/.

Every program is a package of cargo-rattle in examples/NAME/ (Rattle.json, src/, specs/, proofs/). The code on a page is read
from those files, and the compiler's words from out/NAME/{proved,broken}.txt, which examples/run.sh writes. Nothing is typed twice.
examples/NAME/broken/ holds the files that differ in the deliberately wrong version. examples/NAME/page.html is the text:
"key: value" lines, a blank line, then HTML with these lines standing alone:
  {{code PATH}}  a file of the package    {{pair}}  the refused and the proved version, on the dark ground
  {{output}}     the whole output of a proved run    {{run}}  what the proved program prints."""
import difflib, html, pathlib, re

ROOT = pathlib.Path(__file__).parent
DIR = ROOT / "examples"


def names():
    return [line.strip() for line in (DIR / "order.txt").read_text(encoding="utf-8").splitlines() if line.strip() and not line.startswith("#")]


def read(name, path):
    return (DIR / name / path).read_text(encoding="utf-8")


def head_body(text):
    head, body = text.split("\n\n", 1)
    return dict(line.split(": ", 1) for line in head.splitlines()), body.strip()


def esc(text):
    return html.escape(text, quote=False)


def contract_lines(lines):
    """The indexes of the lines of a contract: from `requires` or `ensures` to the brace that closes it."""
    bold, depth = set(), 0
    for i, line in enumerate(lines):
        if not depth and line.lstrip().startswith(("requires", "ensures")):
            depth = 1
            bold.add(i)
            depth = line.count("{") - line.count("}")
        elif depth:
            bold.add(i)
            depth += line.count("{") - line.count("}")
    return bold


def code(text, changed=()):
    """A listing. The lines of a contract are bold, and the lines in `changed` have the colour of the change."""
    lines, rows = [], text.rstrip("\n").split("\n")
    bold = contract_lines(rows)
    for i, line in enumerate(rows):
        shown = esc(line)
        if i in bold:
            shown = f"<b>{shown}</b>"
        lines.append(f'<span class="changed">{shown}</span>' if i in changed else shown)
    out = "\n".join(lines)
    return re.sub(r"</span>\n", "</span>", out)  # a block already ends its line


def function(text, name, docs=False):
    """The item of `fn name`: its doc lines and attributes above, and everything to its closing brace. A method is moved to the left edge."""
    lines = text.split("\n")
    at = next(i for i, line in enumerate(lines) if re.search(rf"\bfn {name}\b", line))
    indent = re.match(r" *", lines[at])[0]
    start = at
    while start and lines[start - 1].startswith((indent + "///", indent + "#[")):
        start -= 1
    end = next(i for i in range(at, len(lines)) if lines[i] == indent + "}")
    return "\n".join(line[len(indent):] for line in lines[start : end + 1] if docs or not line.lstrip().startswith("///"))


def changed_lines(mine, other):
    a, b = mine.split("\n"), other.split("\n")
    return {i for tag, i1, i2, _, _ in difflib.SequenceMatcher(None, a, b, autojunk=False).get_opcodes() if tag != "equal" for i in range(i1, i2)}


def result(name, kind):
    path = DIR / "out" / name / f"{kind}.txt"
    text = path.read_text(encoding="utf-8")
    text = text.split("\n---status\n")[0]
    run = text.split("\n---run\n")
    text, ran = run[0], (run[1].strip() if len(run) > 1 else "")
    seconds = re.search(r"^seconds (.*)$", text, re.M)[1]
    status = int(re.search(r"^exit (\d+)$", text, re.M)[1])
    text = re.sub(r"\nexit \d+\nseconds .*", "", text).strip("\n")
    return text, ran, status, seconds


def proved_lines(text):
    """What `prove` prints when it proves, without the checks of the kit and the closing note."""
    keep = [line for line in text.split("\n") if not line.startswith(("    Checking the proof kit", "note:"))]
    return "\n".join(keep)


def refusal_lines(text):
    """The refusal, with the dump of what the checker knows left out (three dots stand for it), and the numbers in bold."""
    out, skipping, seen = [], False, False
    for line in text.split("\n"):
        if line.startswith("    Checking the proof kit") or line.startswith("     Proving"):
            continue
        if line.startswith("error: ") and "has goals" in line:
            out += [line, "…"]
        elif line.startswith("    goal "):
            out.append(line)
            skipping, seen = False, True
        elif line.startswith("      -- no longer known"):
            skipping = True
        elif line.startswith("      -- ") and not skipping and seen:
            out.append(line)
        elif line.startswith("    if a goal is false"):
            out.append("…")
        elif line.startswith("error: the theorem") or line.startswith("found "):
            out.append(line) if line.startswith("error: the theorem") else None
    joined = "\n".join(out)
    joined = re.sub(r"\n…\n…", "\n…", joined)
    return joined


def answer_html(text):
    shown = esc(text)
    return re.sub(r"(at `known.*?\n?[^\n]*`)(?=\n|$)", lambda m: f"<b>{m[1]}</b>", shown, flags=re.S) if "at `known" in shown else shown


def pair(name, meta):
    fn = meta["function"]
    good, bad = function(read(name, "src/main.rt"), fn), function(read(name, "broken/src/main.rt"), fn)
    bad_out, _, _, _ = result(name, "broken")
    good_out, _, _, seconds = result(name, "proved")
    steps = re.search(r"Proved `[^`]+` \((\d+) steps, ([\d.]+)s\)", good_out)
    refused_answer = answer_html(refusal_lines(bad_out))
    return f"""<div class="pair">
<div class="refused">
<h3>Refused</h3>
<pre tabindex="0"><code>{code(bad, changed_lines(bad, good))}</code></pre>
<p class="result">{meta["refused"]}</p>
<p>{meta["refused_text"]}</p>
<details>
<summary>What it prints</summary>
<pre class="answer"><code>{refused_answer}</code></pre>
<p class="source">From <code>cargo-rattle prove</code> in {{{{release}}}}. Three dots stand for lines left out.</p>
</details>
</div>
<div class="proved">
<h3>Proved</h3>
<pre tabindex="0"><code>{code(good, changed_lines(good, bad))}</code></pre>
<p class="result">{meta["proved"]}</p>
<p>{meta["proved_text"]} The proof took {steps[2]} seconds.</p>
<details>
<summary>What it prints</summary>
<pre class="answer"><code>{esc(proved_lines(good_out)).replace("Proved", "<b>Proved", 1).replace(chr(10) + "        Made", "</b>" + chr(10) + "        Made", 1)}</code></pre>
<p class="source">From <code>cargo-rattle prove</code> in {{{{release}}}}, without the note at its end.</p>
</details>
</div>
</div>"""


def program(name, meta):
    """The functions that the page is about, with the contract in bold, and the whole file behind a button."""
    text = read(name, "src/main.rt")
    ghosts = [line for line in text.split("\n") if line.startswith("ghost")]
    if meta.get("show") == "*":
        shown = text[: text.index("#[unconfined]")].rstrip()
        ghosts = []
    else:
        shown = "\n\n".join(function(text, fn.strip(), True) for fn in meta.get("show", meta["function"]).split(","))
    if ghosts:
        shown = "\n".join(ghosts) + "\n\n" + shown
    whole = f'\n<details>\n<summary>The whole file, with <code>main</code></summary>\n<pre tabindex="0"><code>{code(text)}</code></pre>\n</details>'
    return f'<p class="file"><code>src/main.rt</code></p>\n<pre tabindex="0"><code>{code(shown)}</code></pre>' + whole


def listing(name, path):
    return f'<p class="file"><code>{path}</code></p>\n<pre tabindex="0"><code>{code(read(name, path))}</code></pre>'


def build_body(name, meta, body, position, all_names):
    out = []
    parts = re.split(r"^\{\{(pair|output|run|program|code [^}]+)\}\}$", body, flags=re.M)
    after_pair = False
    page = []

    def flush():
        if page:
            out.append('<div class="page">\n' + "\n".join(page).strip() + "\n</div>")
            page.clear()

    page.append(f'<p class="crumb"><a href="/examples/">Rattle by example</a>, {position} of {len(all_names)}</p>')
    page.append(f"<h1>{meta['title']}</h1>")
    for i, part in enumerate(parts):
        if i % 2 == 0:
            page.append(part.strip())
            continue
        if part == "pair":
            flush()
            out.append(f'<div class="stage">\n<div class="page">\n<h2>{meta["pair_title"]}</h2>\n<p class="lede">{meta["pair_lede"]}</p>\n{pair(name, meta)}\n</div>\n</div>')
        elif part == "program":
            page.append(program(name, meta))
        elif part == "output":
            text, _, _, _ = result(name, "proved")
            page.append(f'<pre class="plain" tabindex="0"><code>{esc(proved_lines(text))}</code></pre>')
        elif part == "run":
            page.append(f'<pre class="plain" tabindex="0"><code>{esc(result(name, "proved")[1])}</code></pre>')
        else:
            page.append(listing(name, part.split(" ", 1)[1]))
    flush()
    before, after = (all_names[position - 2] if position > 1 else None), (all_names[position] if position < len(all_names) else None)
    links = ""
    for other, label in ((before, "Before"), (after, "Next")):
        if other:
            h, _ = head_body(read(other, "page.html"))
            links += f'<li><a href="/examples/{other}/"><span>{label}</span>{h["short"]}</a></li>'
        else:
            links += "<li></li>"
    out.append(f'<div class="page">\n<div class="steps"><ul>{links}</ul></div>\n</div>')
    return "\n".join(out)


def pages():
    """Yields (address, meta, body) for the overview and each example."""
    ns = names()
    items = []
    for i, name in enumerate(ns, 1):
        meta, body = head_body(read(name, "page.html"))
        _, _, _, _ = result(name, "proved")
        items.append((f"/examples/{name}/", {"title": meta["pagetitle"], "description": meta["description"]}, build_body(name, meta, body, i, ns)))
        meta["name"] = name
        ns_meta = meta
        items[-1] = items[-1] + (ns_meta,)
    rows = ""
    for name in ns:
        meta, _ = head_body(read(name, "page.html"))
        rows += f'<li><h2><a href="/examples/{name}/">{meta["short"]}</a></h2><p>{meta["one"]}</p></li>\n'
    over = f"""<div class="page">
<div class="opening">
<h1>Rattle by example</h1>
<p class="lede">Twelve small programs, each proved correct by the Rattle compiler for every input, from a function that can’t overflow to an optimizer that can’t change what an expression means. Each page answers one question that people ask about proving code, and shows what the compiler says when the code is wrong.</p>
<p class="by">Every program is a package that you can copy. With the <a href="/install/">download</a> alone, <code>cargo-rattle prove</code> checks it, and the proof times on these pages are from that command. A proof says that the code keeps its contract. Each page names what the contract leaves out. Every <code>main</code> that prints is marked <code>#[unconfined]</code>, which means that no contract speaks for it.</p>
</div>
<ol class="tour">
{rows}</ol>
</div>"""
    items.insert(0, ("/examples/", {"title": "Rattle by example: twelve programs with a proof", "description": "Twelve small Rust-like programs that the Rattle compiler proves correct for every input, from overflow and bounds to binary search, sorting and a parser."}, over))
    return [it[:3] for it in items]
