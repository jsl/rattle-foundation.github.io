#!/usr/bin/env python3
"""Reads the files of a release and writes data/releases/TAG.json: python release_data.py TAG "Preview 2" 2026-12-23 FOLDER

FOLDER holds the archives (four, and AnTT for the Mac if it is part of the release) and the release's SHA256SUMS. Nothing is typed: sizes, both sums, the folder at the top,
the programs and whether the package can prove come from the archives themselves, and the sums are compared with SHA256SUMS.
build.py makes releases.json, release.json and the numbers on the pages from these files."""
import hashlib, json, pathlib, re, sys, tarfile, zipfile

ROOT = pathlib.Path(__file__).parent
PROGRAMS = ["rattle", "cargo-rattle", "antt", "antt-core"]


def digests(path):
    a, b = hashlib.sha256(), hashlib.sha512()
    with open(path, "rb") as f:
        while chunk := f.read(1 << 20):
            a.update(chunk), b.update(chunk)
    return a.hexdigest(), b.hexdigest()


def members(path):
    """(name, size, executable) of every file in an archive, read as a stream, nothing unpacked."""
    if path.suffix == ".zip":
        with zipfile.ZipFile(path) as z:
            for i in z.infolist():
                if not i.is_dir():
                    yield i.filename, i.file_size, bool(i.external_attr >> 16 & 0o111)
    else:
        with tarfile.open(path, "r|*") as t:
            for m in t:
                if m.isfile():
                    yield m.name, m.size, bool(m.mode & 0o111)


def artifact(path):
    m = re.fullmatch(r"(rattle|antt)-(x86_64|aarch64)-(linux|windows|macos)\.(tar\.xz|tar\.gz|zip)", path.name)
    product, arch, os_, archive = m.groups()
    sha256, sha512 = digests(path)
    files = list(members(path))
    tops = {n.split("/")[0] for n, _, _ in files}
    assert len(tops) == 1, f"{path.name}: {tops}"
    folder = tops.pop()
    assert folder == f"{product}-{arch}-{os_}", folder
    rel = {n[len(folder) + 1:]: (s, x) for n, s, x in files}
    bin_ = {}
    for p in PROGRAMS:
        for name in (p, p + ".exe"):
            if name in rel and (os_ == "windows" or rel[name][1]):
                bin_[p] = name  # the program, by the name without .exe, and its path below the folder
    if product == "antt":
        bin_ = {k: v for k, v in bin_.items() if k.startswith("antt")}
    needs = []
    if product == "rattle" and "cargo-rattle" in bin_:
        needs.append("python>=3.11")
    if product == "rattle" and os_ == "linux":
        needs.insert(0, "avx2")
    if os_ == "macos":
        needs.insert(0, "macos>=11")
    return {
        "product": product, "os": os_, "arch": arch, "file": path.name, "archive": archive,
        "bytes": path.stat().st_size, "unpacked_bytes": sum(s for _, s, _ in files),
        "sha256": sha256, "sha512": sha512, "folder": folder, "bin": bin_,
        "can_prove": "prove/KIT.json" in rel, "needs": needs,
    }, rel


def main(tag, name, date, folder):
    folder = pathlib.Path(folder)
    sums = {}
    for line in (folder / "SHA256SUMS").read_text(encoding="utf-8").splitlines():
        h, n = line.split(None, 1)
        sums[n.strip().lstrip("*")] = h
    version = tag.removeprefix("v")
    out = []
    names = ["rattle-x86_64-linux", "rattle-x86_64-windows", "antt-x86_64-linux", "antt-x86_64-windows"]
    names += [f for f in ["antt-aarch64-macos"] if f"{f}.tar.gz" in sums]
    assert len(sums) == len(names), f"SHA256SUMS lists {sorted(sums)}"
    for f in names:
        path = next(p for p in folder.iterdir() if p.name.startswith(f + "."))
        a, rel = artifact(path)
        assert a["sha256"] == sums[path.name], f"{path.name}: SHA256SUMS says {sums[path.name]}"
        out.append(a)
        print(f"{path.name}: {a['bytes']} bytes, {a['unpacked_bytes']} unpacked, bin {a['bin']}, prove {a['can_prove']}, needs {a['needs']}", file=sys.stderr)
    target = ROOT / "data" / "releases"
    target.mkdir(parents=True, exist_ok=True)
    data = {"version": version, "tag": tag, "name": name, "date": date, "artifacts": out}
    (target / f"{tag}.json").write_text(json.dumps(data, indent=2) + "\n", encoding="utf-8", newline="\n")


if __name__ == "__main__":
    main(*sys.argv[1:])
