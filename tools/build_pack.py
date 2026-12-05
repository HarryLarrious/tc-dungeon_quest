#!/usr/bin/env python3
"""Zip resourcepack/ into resourcepack.zip at the repo root, and point the
plot at it.

The plot sends players the zip straight from GitHub, by the commit that
holds it:
  https://raw.githubusercontent.com/HarryLarrious/tc-dungeon_quest/<commit>/resourcepack.zip
A commit URL never changes content, so neither GitHub's raw cache (which
ignores query strings, so a ?v= URL could still get the old zip for minutes)
nor DiamondFire's pack proxy (which keeps whatever it got first for a URL)
can hand players a stale pack. A client only downloads a pack again when the
URL changes, which a new commit does.

After changing the pack:
  1. python3 tools/build_pack.py      (builds the zip)
  2. commit the zip (and the pack sources)
  3. python3 tools/build_pack.py      (now writes the zip's commit into
                                       src/events/startup.tc)
  4. commit startup.tc, push, then place the plot code.
Until the zip is committed, step 1 leaves the URL alone and says so.

The zip is deterministic (sorted entries, fixed timestamps), so rebuilding an
unchanged pack gives byte-identical output and no git diff.
"""
import hashlib
import pathlib
import re
import subprocess
import zipfile

ROOT = pathlib.Path(__file__).resolve().parent.parent
SRC = ROOT / "resourcepack"
OUT = ROOT / "resourcepack.zip"
STARTUP = ROOT / "src/events/startup.tc"
URL = "https://raw.githubusercontent.com/HarryLarrious/tc-dungeon_quest/{ref}/resourcepack.zip"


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

    def git(*args):
        return subprocess.run(["git", *args], cwd=ROOT, capture_output=True, text=True).stdout.strip()

    if git("status", "--porcelain", "--", OUT.name):
        print(f"{OUT.name} has uncommitted changes: commit it, then run this again to point the plot at it")
        return
    ref = git("log", "-1", "--format=%H", "--", OUT.name)
    src = STARTUP.read_text()
    url = URL.format(ref=ref)
    new, n = re.subn(r'(global "packUrl" = )"[^"]*";', rf'\1"{url}";', src)
    if n != 1:
        raise SystemExit(f'{STARTUP.name}: expected one global "packUrl" = "..."; line, found {n}')
    if new != src:
        STARTUP.write_text(new)
        print(f"{STARTUP.relative_to(ROOT)}: packUrl -> commit {ref[:12]} (commit, push, place the plot code)")
    else:
        print(f"packUrl already points at commit {ref[:12]}")


if __name__ == "__main__":
    main()
