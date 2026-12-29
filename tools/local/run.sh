#!/usr/bin/env bash
# One hourly tick of the local lane, started by launchd from the INSTALLED copy (see install.sh).
# `tick --refresh` first brings $LANE_DIR/data, the lane's private clone of main, up to date. Its
# origin is the checkout the bridge keeps current: no credentials and no network needed for that.
# Both models are hosted (OpenRouter). The Mac's own stand in when those fail, from 01:00 to 06:00 only, so they
# never slow the owner's day. status.json is what the bridge's alerts read.
# Log: ~/Library/Logs/claude-routines-lane.log, rotated at ~5 MB, one old generation kept.
set -euo pipefail
export PATH="/opt/homebrew/bin:/usr/bin:/bin"
DIR="${LANE_DIR:-/usr/local/src/claude-routines-local}"

LOG_FILE="${LANE_LOG:-$HOME/Library/Logs/claude-routines-lane.log}"
mkdir -p "$(dirname "$LOG_FILE")"
if [ -f "$LOG_FILE" ] && [ "$(/usr/bin/stat -f%z "$LOG_FILE")" -gt 5242880 ]; then
  mv -f "$LOG_FILE" "$LOG_FILE.1"
fi
exec >> "$LOG_FILE" 2>&1

# The feed list on main wins, so an edit there needs no reinstall.
FEEDS="$DIR/data/sources/feeds.yml"
[ -f "$FEEDS" ] || FEEDS="$DIR/code/sources/feeds.yml"
exec python3 "$DIR/code/tools/local/lane.py" --repo "$DIR/data" --feeds "$FEEDS" tick --refresh --desk "$DIR/desk" --status "$DIR/status.json" \
  --live "$DIR/live/news.json" --openrouter --model-hours 1-6
