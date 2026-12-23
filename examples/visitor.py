"""visitor.py: does for every example what a visitor does, from the pages that build.py made (out/), not from the sources.

Headless Chrome opens each /examples/NAME/ page, opens every <details>, and selects each listing the way a person does to copy it
(Selection.toString, and innerText for a second opinion). The commands of "Make the package" are run on the build machine in an empty
folder with an empty home, the files are written from the copied text, then `cargo-rattle run` and `cargo-rattle prove` run, and their
output is compared with the output on the page (the times are not compared). Needs the box examples1-box with the compiler package."""
import functools, html, http.server, io, json, os, pathlib, re, subprocess, sys, tarfile, tempfile, threading

HERE = pathlib.Path(__file__).resolve().parent
OUT = HERE.parent / "out"
BASH = os.environ.get("BASH", "C:/Program Files/Git/bin/bash.exe")
DOCK = os.environ.get("DOCKSH", str(HERE.parent.parent / "vm" / "docker.sh"))
CHROME = os.environ.get("CHROME", r"C:\Program Files\Google\Chrome\Application\chrome.exe")
NAMES = [line.strip() for line in (HERE / "order.txt").read_text(encoding="utf-8").splitlines() if line.strip()]

COLLECT = """<!doctype html><body><iframe id=f style="width:1000px;height:900px"></iframe><pre id=o></pre><script>
const names=NAMES, all={}; let i=0;
function brief(e){ return e ? {tag:e.tagName, cls:e.className, text:e.textContent.slice(0,200), code:(e.querySelector("code")||{}).textContent} : null; }
function next(){ if(i>=names.length){ o.textContent="R"+JSON.stringify(all)+"R"; return; }
  const n=names[i++]; f.onload=()=>setTimeout(()=>{ const d=f.contentDocument, w=f.contentWindow, res=[];
    d.querySelectorAll("details").forEach(x=>x.open=true);
    for(const p of d.querySelectorAll("main pre")){ const r=d.createRange(); r.selectNodeContents(p); const s=w.getSelection(); s.removeAllRanges(); s.addRange(r);
      res.push({prev:brief(p.previousElementSibling), cls:p.className, copy:s.toString(), inner:p.innerText}); }
    all[n]=res; next(); },200);
  f.src="/examples/"+n+"/"; }
next();
</script>"""


def collect():
    page = COLLECT.replace("NAMES", json.dumps(NAMES))

    class Handler(http.server.SimpleHTTPRequestHandler):
        def log_message(self, *args): pass
        def do_GET(self):
            if self.path == "/_collect.html":
                body = page.encode()
                self.send_response(200); self.send_header("Content-Type", "text/html"); self.send_header("Content-Length", str(len(body))); self.end_headers(); self.wfile.write(body)
            else:
                super().do_GET()
    server = http.server.ThreadingHTTPServer(("127.0.0.1", 0), functools.partial(Handler, directory=str(OUT)))
    threading.Thread(target=server.serve_forever, daemon=True).start()
    with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as t:
        dom = subprocess.run([CHROME, "--headless=new", "--disable-gpu", "--no-first-run", "--no-sandbox", f"--user-data-dir={t}", "--virtual-time-budget=60000", "--dump-dom", f"http://127.0.0.1:{server.server_port}/_collect.html"], capture_output=True, text=True, encoding="utf-8", timeout=300).stdout
    server.shutdown()
    m = re.search(r"R(\{.*\})R", dom, re.S) or sys.exit("Chrome gave no result")
    return json.loads(html.unescape(m[1]))


def steps_of(name, records):
    """Turns what a visitor sees on the page into: the commands, the files and the output to compare with."""
    commands = files = prove = run = None
    files, problems = {}, []
    for i, r in enumerate(records):
        prev = r["prev"] or {}
        copy = r["copy"].rstrip("\n")
        if r["copy"].strip() != r["inner"].strip():
            problems.append(f"copy differs from innerText in the block after {prev.get('text', '')[:40]!r}")
        if prev.get("tag") == "H2" and prev["text"].startswith("Make the package"):
            commands = copy
        elif prev.get("tag") == "P" and "file" in prev.get("cls", "") and prev.get("code") and prev["text"].strip() == prev["code"].strip() and re.match(r"(src|specs|proofs)/", prev["code"]):
            files[prev["code"]] = copy + "\n"
        elif copy == "cargo-rattle prove" and i + 1 < len(records):
            prove = records[i + 1]["copy"].rstrip("\n")
        elif copy == "cargo-rattle run" and i + 1 < len(records):
            run = records[i + 1]["copy"].rstrip("\n")
    return commands, files, prove, run, problems


def norm(text):
    keep = [l.rstrip() for l in text.split("\n") if not l.startswith(("    Checking the proof kit", "note:"))]
    return re.sub(r"\d+\.\d+s", "Ns", "\n".join(keep)).strip()


def main():
    only = sys.argv[1:] or NAMES
    found = collect()
    work = pathlib.Path(tempfile.mkdtemp(prefix="visitor-"))
    expect, verdict = {}, {}
    for name in only:
        commands, files, prove, run, problems = steps_of(name, found[name])
        verdict[name] = problems
        if not (commands and files and prove is not None):
            verdict[name].append("page has no commands, files or prove output"); continue
        expect[name] = (prove, run)
        d = work / name; d.mkdir()
        for path, text in files.items():
            (d / "files" / path).parent.mkdir(parents=True, exist_ok=True); (d / "files" / path).write_text(text, encoding="utf-8", newline="\n")
        (d / "steps.sh").write_text(
            'SRC="$(dirname "$0")/files"\n' + commands + "\n" + "".join(f'cat "$SRC/{f}" > {f}\n' for f in files) +  # like saving a file: the folder has to be there
            ''
            's=$(date +%s%N)\ncargo-rattle run > run.out 2> run.err || echo "run failed" >&2\n'
            'cargo-rattle prove > prove.out 2>&1 || echo "prove failed" >&2\ne=$(date +%s%N)\necho $(( (e - s) / 1000000 )) > ../time\n', encoding="utf-8", newline="\n")
    buf = io.BytesIO()
    with tarfile.open(fileobj=buf, mode="w") as t:
        t.add(work, "visit/" + work.name)
    env = {**os.environ, "MSYS_NO_PATHCONV": "1"}
    dock = lambda args, data=None: subprocess.run([BASH, DOCK] + args, input=data, capture_output=True, env=env)
    dock(["exec", "-i", "examples1-box", "bash", "-c", "rm -rf /tmp/visit /tmp/visit-* && cd /tmp && tar xf -"], buf.getvalue())
    dock(["exec", "-i", "examples1-box", "bash", "-c", "cat > /tmp/visit-box.sh"], (HERE / "visit-box.sh").read_bytes())
    dock(["exec", "-i", "examples1-box", "bash", "/tmp/visit-box.sh", f"/tmp/visit/{work.name}"])
    back = dock(["exec", "examples1-box", "bash", "-c", f"cd /tmp/visit/{work.name} && tar cf - ."]).stdout
    with tarfile.open(fileobj=io.BytesIO(back)) as t:
        t.extractall(work)
    bad = 0
    for name in only:
        d = work / name; v = verdict[name]
        if name in expect:
            status = (d / "status").read_text().strip() if (d / "status").exists() else "none"
            got_run = (d / "run.out").read_text(encoding="utf-8") if (d / "run.out").exists() else None
            got_prove = (d / "prove.out").read_text(encoding="utf-8") if (d / "prove.out").exists() else None
            if status != "0": v.append(f"steps exit {status}: " + ((d / "steps.out").read_text(encoding="utf-8")[-300:] if (d / "steps.out").exists() else ""))
            if got_prove is None or norm(got_prove) != norm(expect[name][0]): v.append("prove output differs from the page")
            if expect[name][1] is not None and (got_run is None or got_run.strip() != expect[name][1].strip()): v.append(f"run output differs: got {got_run!r}")
        ok = not v; bad += not ok
        ms = (d / "time").read_text().strip() if (d / "time").exists() else "?"
        print(f"{name}: {'ok' if ok else 'FAILED'}  (run and prove {ms} ms)" + ("" if ok else "\n    " + "\n    ".join(v)))
    print(f"kept in {work}")
    sys.exit(bool(bad))


if __name__ == "__main__":
    main()
