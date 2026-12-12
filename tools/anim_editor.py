#!/usr/bin/env python3
"""Local server for the rig animation editor (tools/anim_editor/index.html).

    python3 tools/anim_editor.py [port]      then open http://localhost:8765

It serves the editor and keeps the animations in animations/<name>.json.
Saving one also regenerates src/generated/animations.tc
(tools/gen_animations.py); "Send to plot" places the plot code with the
Terracotta client mod and switches back to play mode, so @anim <name> plays it.

It also picks the clips the game uses with each weapon (carry clips and the
swing combo), kept in animations/sets/<weapon>.json.

The skin shown on the rig is tools/anim_editor/skin.png (load one from the
editor; it isn't committed).
"""
import http.server
import json
import pathlib
import re
import subprocess
import sys
import urllib.parse

ROOT = pathlib.Path(__file__).resolve().parent.parent
WEB = ROOT / "tools/anim_editor"
ANIMS = ROOT / "animations"
SETS = ANIMS / "sets"
SKIN = WEB / "skin.png"
SCRIPTS = pathlib.Path.home() / ".claude/skills/terracotta/scripts"
NAME = re.compile(r"^[a-z0-9_]{1,32}$")


PLOT = "MEGA PLOT"        # the dungeon's plot: "Send to plot" asks before any other
# Ask the client mod which plot the player is on (it only reads).
WHICH_PLOT = """
import asyncio, importlib.util, sys
spec = importlib.util.spec_from_file_location("tc_send", sys.argv[1])
tc = importlib.util.module_from_spec(spec)
spec.loader.exec_module(tc)

async def main():
    async with tc.websockets.connect(tc.API_URL, max_size=None) as ws:
        c = tc.Client(ws)
        reader = asyncio.create_task(c.reader())
        await tc.authenticate(c)
        await asyncio.sleep(0.5)      # the state notifications arrive
        print(c.state.get("plot_name") or "")
        reader.cancel()

asyncio.run(main())
"""


def current_plot():
    """(name of the plot the player is on, None), or (None, why it can't be
    read). tc-send.py places the code on whatever plot that is."""
    try:
        r = subprocess.run([sys.executable, "-c", WHICH_PLOT, str(SCRIPTS / "tc-send.py")],
                           capture_output=True, text=True, timeout=60)
    except subprocess.TimeoutExpired:
        return None, "The Terracotta client mod didn't answer."
    if r.returncode != 0:
        return None, "Can't reach the Terracotta client mod: is Minecraft running?"
    plot = r.stdout.strip()
    return (plot, None) if plot else (None, "You are not on a plot.")


def regenerate():
    r = subprocess.run([sys.executable, str(ROOT / "tools/gen_animations.py")],
                       capture_output=True, text=True)
    return (r.stdout + r.stderr).strip(), r.returncode == 0


class Handler(http.server.SimpleHTTPRequestHandler):
    def __init__(self, *a, **kw):
        super().__init__(*a, directory=str(WEB), **kw)

    def log_message(self, fmt, *args):
        pass

    def end_headers(self):
        self.send_header("Cache-Control", "no-store")
        super().end_headers()

    def reply(self, code, obj):
        body = json.dumps(obj).encode()
        self.send_response(code)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def query_name(self):
        q = urllib.parse.parse_qs(urllib.parse.urlparse(self.path).query)
        name = (q.get("name") or [""])[0]
        return name if NAME.match(name) else None

    def query_set(self):
        """File of the weapon's clip set in the query, or None."""
        q = urllib.parse.parse_qs(urllib.parse.urlparse(self.path).query)
        name = (q.get("weapon") or [""])[0]
        f = SETS / f"{name}.json"
        return f if NAME.match(name) and f.exists() else None

    def body(self):
        return self.rfile.read(int(self.headers.get("Content-Length", 0)))

    def do_GET(self):
        path = urllib.parse.urlparse(self.path).path
        if path == "/api/anims":
            return self.reply(200, sorted(p.stem for p in ANIMS.glob("*.json")))
        if path == "/api/anim":
            name = self.query_name()
            f = ANIMS / f"{name}.json"
            if not name or not f.exists():
                return self.reply(404, {"error": "no such animation"})
            return self.reply(200, json.loads(f.read_text()))
        if path == "/api/set":
            f = self.query_set()
            return self.reply(200, json.loads(f.read_text())) if f else self.reply(404, {"error": "no such weapon"})
        return super().do_GET()

    def do_POST(self):
        path = urllib.parse.urlparse(self.path).path
        if path == "/api/anim":
            try:
                anim = json.loads(self.body())
            except ValueError:
                return self.reply(400, {"error": "bad json"})
            name = anim.get("name", "")
            if not NAME.match(name):
                return self.reply(400, {"error": "name: 1-32 of a-z 0-9 _"})
            ANIMS.mkdir(exist_ok=True)
            (ANIMS / f"{name}.json").write_text(json.dumps(anim, indent=1) + "\n")
            out, ok = regenerate()
            return self.reply(200 if ok else 500, {"ok": ok, "log": out})
        if path == "/api/set":
            f = self.query_set()
            if not f:
                return self.reply(404, {"error": "no such weapon"})
            try:
                data = json.loads(self.body())
                new = {s: str(data.get(s) or "") for s in ("idle", "walk", "run")}
                new["combo"] = [str(n) for n in data.get("combo") or []]
            except (ValueError, AttributeError, TypeError):
                return self.reply(400, {"error": "bad json"})
            for n in [new["idle"], new["walk"], new["run"], *new["combo"]]:
                if n and not (NAME.match(n) and (ANIMS / f"{n}.json").exists()):
                    return self.reply(400, {"error": f"no animation {n}"})
            old = json.loads(f.read_text())
            f.write_text(json.dumps({**old, **new}, indent=1) + "\n")
            out, ok = regenerate()
            return self.reply(200 if ok else 500, {"ok": ok, "log": out})
        if path == "/api/skin":
            data = self.body()
            if not data.startswith(b"\x89PNG"):
                return self.reply(400, {"error": "not a png"})
            SKIN.write_bytes(data)
            return self.reply(200, {"ok": True})
        if path == "/api/send":
            plot, problem = current_plot()
            if problem:
                return self.reply(502, {"ok": False, "log": problem})
            query = urllib.parse.parse_qs(urllib.parse.urlparse(self.path).query)
            if not plot.endswith(PLOT) and query.get("plot") != [plot]:
                return self.reply(409, {"ok": False, "plot": plot, "expected": PLOT,
                                        "log": f"You are on {plot}, not on {PLOT}."})
            log = []
            for cmd in ([sys.executable, str(SCRIPTS / "tc-send.py"), str(ROOT)],
                        [sys.executable, str(SCRIPTS / "tc-mode.py"), "play"]):
                r = subprocess.run(cmd, capture_output=True, text=True, cwd=SCRIPTS)
                log.append((r.stdout + r.stderr).strip())
                if r.returncode != 0:
                    return self.reply(500, {"ok": False, "log": "\n".join(log)})
            return self.reply(200, {"ok": True, "log": "\n".join(log)})
        self.reply(404, {"error": "not found"})

    def do_DELETE(self):
        if urllib.parse.urlparse(self.path).path == "/api/anim":
            name = self.query_name()
            f = ANIMS / f"{name}.json"
            if name and f.exists():
                f.unlink()
                out, ok = regenerate()
                return self.reply(200, {"ok": ok, "log": out})
        self.reply(404, {"error": "no such animation"})


def main():
    port = int(sys.argv[1]) if len(sys.argv) > 1 else 8765
    srv = http.server.ThreadingHTTPServer(("127.0.0.1", port), Handler)
    print(f"animation editor: http://localhost:{port}", flush=True)
    srv.serve_forever()


if __name__ == "__main__":
    main()
