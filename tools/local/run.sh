#!/usr/bin/env bash
# One hourly tick of the local lane, started by launchd from the INSTALLED copy (see install.sh).
# Refreshes the lane's own clone of the published stories, then runs `lane.py tick`.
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

# This clone is the lane's alone, so a hard reset loses nothing. Its origin is the checkout the
# bridge keeps current: no credentials and no network needed here.
if git -C "$DIR/data" fetch -q origin main; then
  git -C "$DIR/data" reset -q --hard FETCH_HEAD
else
  echo "WARN: published stories not refreshed, using the last copy"
fi
# The feed list on main wins, so an edit there needs no reinstall.
FEEDS="$DIR/data/sources/feeds.yml"
[ -f "$FEEDS" ] || FEEDS="$DIR/code/sources/feeds.yml"
exec python3 "$DIR/code/tools/local/lane.py" --repo "$DIR/data" --feeds "$FEEDS" tick
