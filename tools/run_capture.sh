#!/usr/bin/env bash
# Starts the local capture receiver and makes sure the named cloudflared
# tunnel (~/.cloudflared/config.yml) is up, so
#   https://capture.harrylarrious.com  ->  http://localhost:8010
# The plot has that URL hardcoded (gameevent startup sets global "captureUrl",
# DF blocks URLs typed in chat). In-game, with the capture wand (@wand):
#   left-click corner 1, right-click corner 2, then  @send <region_name>
# After capturing, run tools/gen_spawnbuilds.py --send tools/captures/<region_name>
# to write the build strings into src/generated/spawnBuilds.tc.

set -uo pipefail

PORT=8010   # must match the capture.harrylarrious.com ingress rule
URL=https://capture.harrylarrious.com
TUNNEL_LOG="$HOME/.cloudflared/tunnel-user.log"

command -v cloudflared >/dev/null || { echo "install cloudflared"; exit 2; }

python3 tools/receiver.py "$PORT" &
RECEIVER=$!
TUNNEL=""

# the named tunnel also serves other *.harrylarrious.com hosts: start it only
# if it is not already running, and leave a pre-existing one alone on exit
if ! pgrep -f "cloudflared.* tunnel .*run" >/dev/null; then
    cloudflared tunnel --logfile "$TUNNEL_LOG" run >/dev/null 2>&1 &
    TUNNEL=$!
fi
trap 'kill $RECEIVER $TUNNEL 2>/dev/null' EXIT

# wait until a request goes all the way through the tunnel to the receiver
ok=""
for _ in $(seq 1 30); do
    if [ "$(curl -s -o /dev/null -w '%{http_code}' "$URL/upload/ping/status")" = 200 ]; then
        ok=1; break
    fi
    sleep 1
done
[ -z "$ok" ] && { echo "$URL is not reaching the receiver; tail $TUNNEL_LOG"; exit 2; }

echo "Receiver up at $URL (port $PORT)."
echo "In-game: @wand, left-click corner 1, right-click corner 2, then"
echo "  @send <region_name>      (letters, digits, - and _ only)"
echo
echo "Chunks land in tools/captures/<region_name>/. When it says 'sent N of N chunks', run:"
echo "  tools/gen_spawnbuilds.py --send tools/captures/<region_name>"
echo "Stop this script (Ctrl+C) to stop the receiver."
wait $RECEIVER
