#!/usr/bin/env python3
# Receives capture chunks POSTed by the in-game /capture command
# (see src/capture/capture.tc) and stores them under tools/captures/<token>/.
#
# URL layout:  POST http://localhost:PORT/upload/<token>/chunk
# Body:        {"i": <chunk# 1-based>, "total": <count>, "data": "<gzipped+base64 json>"}
# Response:    {"ok": true}
#
# Start via tools/run_capture.sh (also runs cloudflared and prints /seturl).

import os
import sys
import json
import hashlib
from http.server import HTTPServer, BaseHTTPRequestHandler

PORT = int(sys.argv[1]) if len(sys.argv) > 1 else 8010

# tools/captures lives at the repo root, next to tools/
REPO = os.path.dirname(os.path.dirname(os.path.realpath(__file__)))
CAPTURES = os.path.join(REPO, "tools", "captures")


class Handler(BaseHTTPRequestHandler):
    def do_POST(self):
        length = int(self.headers.get("Content-Length", 0))
        raw = self.rfile.read(length)
        parts = [p for p in self.path.split("/") if p]

        # expect .../upload/<token>/chunk
        if len(parts) >= 3 and parts[-1] == "chunk":
            token = parts[-2]
        else:
            self.send_response(404)
            self.end_headers()
            self.wfile.write(b'{"ok": false}')
            return

        # token is hashed so it can never contain path separators
        token = hashlib.sha1(token.encode()).hexdigest()[:12]
        d = os.path.join(CAPTURES, token)
        os.makedirs(d, exist_ok=True)

        try:
            payload = json.loads(raw.decode("utf-8"))
            i, total = int(payload["i"]), int(payload["total"])
            data = str(payload["data"])
        except Exception:
            self.send_response(400)
            self.end_headers()
            self.wfile.write(b'{"ok": false}')
            return

        with open(os.path.join(d, f"chunk_{i:05d}.json"), "w") as f:
            json.dump({"i": i, "total": total, "data": data}, f)
        print(f"[{token}] chunk {i}/{total} ({len(data)} bytes)", flush=True)

        self.send_response(200)
        self.end_headers()
        self.wfile.write(b'{"ok": true}')

    def do_GET(self):
        # GET /upload/<token>/status -> chunk count, for in-game sanity checks
        self.send_response(200)
        self.end_headers()
        self.wfile.write(b"ok")


if __name__ == "__main__":
    print(f"receiver listening on http://localhost:{PORT}", flush=True)
    HTTPServer(("127.0.0.1", PORT), Handler).serve_forever()
