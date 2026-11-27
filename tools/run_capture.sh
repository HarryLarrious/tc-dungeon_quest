#!/usr/bin/env bash
# Starts the local receiver + a cloudflared tunnel and prints the /seturl
# line to type in-game. Pair with src/capture/capture.tc in-game commands:
#   /capturemin  /capturemax  /seturl <url from below>  /capture n1 n2 n3
# After capturing, run tools/gen_spawnbuilds.py [--send] to write the build
# strings into src/generated/spawnBuilds.tc.

set -uo pipefail

PORT="${1:-8010}"
OUT=/tmp/opencode/capture-tunnel.log

command -v cloudflared >/dev/null || { echo "install cloudflared"; exit 2; }

python3 tools/receiver.py "$PORT" &
RECEIVER=$!
sleep 1

cloudflared tunnel --url "http://localhost:$PORT" > "$OUT" 2>&1 &
TUNNEL=$!
trap 'kill $RECEIVER $TUNNEL 2>/dev/null' EXIT

# wait for the trycloudflare URL
url=""
for _ in $(seq 1 30); do
    url=$(grep -oE 'https://[a-z0-9-]+\.trycloudflare\.com' "$OUT" | head -1)
    [ -n "$url" ] && break
    sleep 1
done
[ -z "$url" ] && { echo "tunnel URL did not appear; tail $OUT"; exit 2; }

# capture session token = date+time; receiver hashes it
token="cap$(date +%Y%m%d-%H%M%S)"

echo "Tunnel up. Type these in chat, one at a time:"
echo
echo "  /seturl $url/upload/$token"
echo
echo "then mark corners and capture, e.g.:"
echo "  /capturemin   /capturemax   /capture 16 16 32"
echo
echo "When it says 'sent N of N chunks', run:  tools/gen_spawnbuilds.py --send"
echo "Receiver + tunnel stay up until you stop this script (Ctrl+C exits cleanly)."
wait
