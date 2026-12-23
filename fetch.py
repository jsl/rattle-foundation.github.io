#!/usr/bin/env python3
"""Fetches the files of the /try/ page into static/try/: python fetch.py. Standard library only.

try-files.txt says what each file is (size, SHA-256, address). A file that is there and right is left alone;
otherwise it is downloaded. A file of another size or sum is never kept: the script stops with a message."""
import hashlib, pathlib, sys, urllib.request

ROOT = pathlib.Path(__file__).parent
FOLDER = ROOT / "static" / "try"


def listed():
    rows = []
    for number, line in enumerate((ROOT / "try-files.txt").read_text(encoding="utf-8").splitlines(), 1):
        if not line.strip() or line.startswith("#"):
            continue
        parts = line.split()
        if len(parts) != 4 or not parts[1].isdigit() or len(parts[2]) != 64:
            sys.exit(f"try-files.txt, line {number}: expected name, size, SHA-256 and address")
        rows.append((parts[0], int(parts[1]), parts[2], parts[3]))
    return rows


def fits(path, size, sha):
    if not path.is_file() or path.stat().st_size != size:
        return False
    return hashlib.sha256(path.read_bytes()).hexdigest() == sha


def main():
    FOLDER.mkdir(parents=True, exist_ok=True)
    for name, size, sha, address in listed():
        path = FOLDER / name
        if fits(path, size, sha):
            print(f"{name}: there, and right")
            continue
        if not address.startswith("https://"):
            sys.exit(f"{name}: the address is not https: {address}")
        print(f"{name}: downloading {size} bytes from {address}")
        part = path.with_name(name + ".part")
        try:
            request = urllib.request.Request(address, headers={"User-Agent": "site-fetch"})
            with urllib.request.urlopen(request, timeout=120) as reply, part.open("wb") as out:
                while chunk := reply.read(1 << 20):
                    out.write(chunk)
        except Exception as e:
            part.unlink(missing_ok=True)
            sys.exit(f"{name}: the download failed ({e}). The /try/ page cannot be built without it.")
        if not fits(part, size, sha):
            got = hashlib.sha256(part.read_bytes()).hexdigest()
            had = part.stat().st_size
            part.unlink()
            sys.exit(f"{name}: the download is not the file that try-files.txt names (size {had}, SHA-256 {got}; expected {size}, {sha}). Nothing was kept.")
        part.replace(path)
        print(f"{name}: ok")


if __name__ == "__main__":
    main()
