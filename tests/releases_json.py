#!/usr/bin/env python3
"""A tool that knows only releases.json: python test-releases-json.py RELEASES_JSON [--mirror BASE TAG...] [--keep DIR]

Reads the listing (an address or a file), and for every file of every release: downloads it from "url", checks "bytes", "sha256" and
"sha512", reads every member of the archive (and unpacks the small ones to disk), checks "unpacked_bytes", finds "folder" and every
path of "bin" as a file below it, and for the programs of a Linux package that they are marked executable.
--mirror BASE TAG...: for these tags the part of the url up to the tag's folder is replaced by BASE (a local server), so that a
release can be tested before it is public. Nothing else of the site's files is used: no SHA256SUMS, no release.json."""
import hashlib, json, os, pathlib, re, shutil, sys, tarfile, tempfile, urllib.request, zipfile


def fetch(url, dest):
    a, b, n = hashlib.sha256(), hashlib.sha512(), 0
    with urllib.request.urlopen(url) as r, open(dest, "wb") as f:
        while chunk := r.read(1 << 20):
            a.update(chunk), b.update(chunk), f.write(chunk)
            n += len(chunk)
    return n, a.hexdigest(), b.hexdigest()


def walk(path, archive):
    """(name, size, mode) of every file; each member is read to its end, so a damaged archive fails here."""
    if archive == "zip":
        with zipfile.ZipFile(path) as z:
            for i in z.infolist():
                if i.is_dir():
                    continue
                n = 0
                with z.open(i) as f:
                    while chunk := f.read(1 << 20):
                        n += len(chunk)
                assert n == i.file_size, i.filename
                yield i.filename, n, (i.external_attr >> 16) & 0o777
    else:
        with tarfile.open(path, "r|xz" if archive == "tar.xz" else "r|gz") as t:
            for m in t:
                if not m.isfile():
                    continue
                n, f = 0, t.extractfile(m)
                while chunk := f.read(1 << 20):
                    n += len(chunk)
                assert n == m.size, m.name
                yield m.name, n, m.mode


def main():
    args = sys.argv[1:]
    src, mirror, tags, keep = args.pop(0), None, set(), None
    while args:
        a = args.pop(0)
        if a == "--mirror":
            mirror = args.pop(0).rstrip("/")
            while args and not args[0].startswith("--"):
                tags.add(args.pop(0))
        elif a == "--keep":
            keep = pathlib.Path(args.pop(0))
    text = urllib.request.urlopen(src).read().decode() if "://" in src else pathlib.Path(src).read_text(encoding="utf-8")
    listing = json.loads(text)
    assert listing["schema"] == 1
    work = pathlib.Path(tempfile.mkdtemp(prefix="rj-"))
    bad = good = 0
    for rel in listing["releases"]:
        for art in rel["artifacts"]:
            who = f"{rel['tag']} {art['file']}"
            try:
                url = art["url"]
                if rel["tag"] in tags:
                    url = f"{mirror}/{rel['tag']}/{art['file']}"
                dest = work / art["file"]
                n, s256, s512 = fetch(url, dest)
                assert n == art["bytes"], f"size {n}, listing says {art['bytes']}"
                assert s256 == art["sha256"], f"sha256 {s256}"
                assert s512 == art["sha512"], f"sha512 {s512}"
                files = {}
                for name, size, mode in walk(dest, art["archive"]):
                    files[name] = (size, mode)
                tops = {x.split("/")[0] for x in files}
                assert tops == {art["folder"]}, f"top folders {tops}"
                total = sum(v[0] for v in files.values())
                assert total == art["unpacked_bytes"], f"unpacked {total}, listing says {art['unpacked_bytes']}"
                for prog, path in art["bin"].items():
                    key = f"{art['folder']}/{path}"
                    assert key in files, f"bin {prog}: {key} is not in the archive"
                    if art["os"] == "linux":
                        assert files[key][1] & 0o111, f"bin {prog}: {key} is not executable"
                assert bool(art["bin"]) and art["can_prove"] == any(x.startswith(f"{art['folder']}/prove/") for x in files), "can_prove"
                if art["unpacked_bytes"] < 200_000_000:  # unpack the small ones for real, with the library of the language
                    out = work / ("x-" + art["file"])
                    out.mkdir()
                    if art["archive"] == "zip":
                        zipfile.ZipFile(dest).extractall(out)
                    else:
                        tarfile.open(dest).extractall(out, filter="data")
                    for path in art["bin"].values():
                        assert (out / art["folder"] / path).is_file(), f"unpacked: {path}"
                    shutil.rmtree(out)
                print(f"ok    {who}: {n} bytes, both sums, {len(files)} files, {total} unpacked, bin {sorted(art['bin'])}")
                good += 1
            except Exception as e:
                print(f"FAIL  {who}: {e}")
                bad += 1
            finally:
                if keep is None and (work / art["file"]).exists():
                    (work / art["file"]).unlink()
    shutil.rmtree(work, ignore_errors=True)
    print(f"{good} files ok, {bad} failed")
    sys.exit(1 if bad else 0)


main()
