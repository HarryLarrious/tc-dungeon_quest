#!/usr/bin/env python3
"""Zip resourcepack/ into resourcepack.zip at the repo root.

The plot sends players the zip straight from GitHub:
  https://raw.githubusercontent.com/HarryLarrious/tc-dungeon_quest/main/resourcepack.zip
so after changing the pack: run this, place the plot code, commit, push.

The URL ends in ?v=<zip sha1>, which this script writes into
src/events/startup.tc. A client that already has the pack loaded only
downloads it again when the URL changes, so each new build gets a new URL
(GitHub ignores the query). The query does NOT skip GitHub's raw cache: after
a push, wait until the URL serves the new sha1 (about 5 minutes) before
anyone rejoins, or DiamondFire's pack proxy caches the old zip under the
new URL.

The zip is deterministic (sorted entries, fixed timestamps), so rebuilding an
unchanged pack gives byte-identical output and no git diff.
"""
import hashlib
import pathlib
import re
import zipfile

ROOT = pathlib.Path(__file__).resolve().parent.parent
SRC = ROOT / "resourcepack"
OUT = ROOT / "resourcepack.zip"
STARTUP = ROOT / "src/events/startup.tc"
URL = "https://raw.githubusercontent.com/HarryLarrious/tc-dungeon_quest/main/resourcepack.zip"


def main():
    files = sorted(p for p in SRC.rglob("*") if p.is_file())
    with zipfile.ZipFile(OUT, "w", zipfile.ZIP_DEFLATED, compresslevel=9) as z:
        for p in files:
            info = zipfile.ZipInfo(p.relative_to(SRC).as_posix(), date_time=(2026, 1, 1, 0, 0, 0))
            info.compress_type = zipfile.ZIP_DEFLATED
            info.external_attr = 0o644 << 16
            z.writestr(info, p.read_bytes())
    sha1 = hashlib.sha1(OUT.read_bytes()).hexdigest()
    print(f"{OUT.name}: {len(files)} files, {OUT.stat().st_size} bytes, sha1 {sha1}")
    src = STARTUP.read_text()
    new, n = re.subn(r'(global "packUrl" = )"[^"]*";', rf'\1"{URL}?v={sha1[:12]}";', src)
    if n != 1:
        raise SystemExit(f'{STARTUP.name}: expected one global "packUrl" = "..."; line, found {n}')
    if new != src:
        STARTUP.write_text(new)
        print(f"{STARTUP.relative_to(ROOT)}: packUrl -> ?v={sha1[:12]} (place the plot code)")


if __name__ == "__main__":
    main()
