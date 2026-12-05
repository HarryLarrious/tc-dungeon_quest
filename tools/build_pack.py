#!/usr/bin/env python3
"""Zip resourcepack/ into resourcepack.zip at the repo root.

The plot sends players the zip straight from GitHub:
  https://raw.githubusercontent.com/HarryLarrious/tc-dungeon_quest/main/resourcepack.zip
so after changing the pack: run this, commit the zip, push. GitHub's raw
cache can serve the old zip for about 5 minutes after a push.

The zip is deterministic (sorted entries, fixed timestamps), so rebuilding an
unchanged pack gives byte-identical output and no git diff.
"""
import hashlib
import pathlib
import zipfile

ROOT = pathlib.Path(__file__).resolve().parent.parent
SRC = ROOT / "resourcepack"
OUT = ROOT / "resourcepack.zip"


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


if __name__ == "__main__":
    main()
