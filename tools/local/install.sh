#!/usr/bin/env bash
# Install the local lane as an hourly launchd job on this Mac.
#
#   tools/local/install.sh               copy the code, clone the stories, self-test, start the job
#   tools/local/install.sh --check       exit 0 when the installed copy matches this tree
#   tools/local/install.sh --uninstall   stop and remove the job; code, data and state stay
#
# The job runs an installed copy of COMMITTED code, never a checkout someone is editing:
#   $LANE_DIR/code   tools/ and sources/ as of HEAD of this tree
#   $LANE_DIR/data   a clone of main for index/stories, refreshed by every tick
# LANE_DIR defaults to /usr/local/src/claude-routines-local. The state file is
# ~/Library/Application Support/claude-routines/lane.db. A tick missed in sleep runs at wake.
set -euo pipefail

TREE="$(cd "$(dirname "${BASH_SOURCE[0]}")/../.." && pwd)"
DIR="${LANE_DIR:-/usr/local/src/claude-routines-local}"
LABEL="ch.khalic.routines.lane"
PLIST="$HOME/Library/LaunchAgents/$LABEL.plist"
DOMAIN="gui/$(id -u)"
unset CURL_CA_BUNDLE SSL_CERT_FILE REQUESTS_CA_BUNDLE   # the interactive shell's bundle breaks HTTPS

LANE_FILES="tools/local tools/dedup tools/feeds.py tools/sources tools/health/schedule.py sources/feeds.yml"
version() { git -C "$TREE" log -1 --format=%H -- $LANE_FILES; }

case "${1:-}" in
  --check)
    [ "$(cat "$DIR/code/VERSION" 2>/dev/null)" = "$(version)" ] || { echo "installed code is not $(version)"; exit 1; }
    launchctl print "$DOMAIN/$LABEL" >/dev/null 2>&1 || { echo "$LABEL is not loaded"; exit 1; }
    echo "installed and loaded, code $(version)"; exit 0 ;;
  --uninstall)
    launchctl bootout "$DOMAIN/$LABEL" 2>/dev/null || true
    rm -f "$PLIST"
    echo "$LABEL removed; $DIR and the state file are kept"; exit 0 ;;
  "") ;;
  *) echo "usage: install.sh [--check|--uninstall]" >&2; exit 2 ;;
esac

export PATH="/opt/homebrew/bin:/usr/bin:/bin"           # what the job itself will have
for tool in uv git curl python3; do command -v "$tool" >/dev/null || { echo "missing: $tool" >&2; exit 1; }; done
python3 -c 'import math; math.sumprod' 2>/dev/null || { echo "python3 on $PATH is older than 3.12" >&2; exit 1; }
if [ -n "$(git -C "$TREE" status --porcelain -- $LANE_FILES)" ]; then
  echo "commit the lane's files first: the job runs committed code" >&2; exit 1
fi

mkdir -p "$DIR"
rm -rf "$DIR/code.new"
mkdir "$DIR/code.new"
git -C "$TREE" archive HEAD tools sources | tar -x -C "$DIR/code.new"
version > "$DIR/code.new/VERSION"
uv run --quiet --locked --script "$DIR/code.new/tools/local/embed.py" --selftest

# Stop the job before its code moves: a tick that lost embed.py would call every open item new.
launchctl bootout "$DOMAIN/$LABEL" 2>/dev/null || true
for _ in $(seq 30); do launchctl print "$DOMAIN/$LABEL" >/dev/null 2>&1 || break; sleep 1; done
rm -rf "$DIR/code"
mv "$DIR/code.new" "$DIR/code"

if [ ! -d "$DIR/data/.git" ]; then
  # The main checkout, also when this script runs from a worktree of it.
  git clone -q --single-branch --branch main "$(dirname "$(git -C "$TREE" rev-parse --path-format=absolute --git-common-dir)")" "$DIR/data"
fi
git -C "$DIR/data" config --local lane.private true     # `tick --refresh` hard-resets only a clone marked so

mkdir -p "$(dirname "$PLIST")"
cat > "$PLIST" <<XML
<?xml version="1.0" encoding="UTF-8"?>
<!DOCTYPE plist PUBLIC "-//Apple//DTD PLIST 1.0//EN" "http://www.apple.com/DTDs/PropertyList-1.0.dtd">
<plist version="1.0">
<dict>
  <key>Label</key><string>$LABEL</string>
  <key>ProgramArguments</key>
  <array><string>/bin/bash</string><string>$DIR/code/tools/local/run.sh</string></array>
  <key>EnvironmentVariables</key><dict><key>LANE_DIR</key><string>$DIR</string></dict>
  <key>StartCalendarInterval</key><dict><key>Minute</key><integer>17</integer></dict>
  <key>ProcessType</key><string>Background</string>
</dict>
</plist>
XML
plutil -lint -s "$PLIST"
loaded=""
for _ in 1 2 3 4 5; do launchctl bootstrap "$DOMAIN" "$PLIST" && { loaded=1; break; }; sleep 2; done
[ -n "$loaded" ] || { echo "the code is in place but launchd did not load $PLIST" >&2; exit 1; }
echo "installed: $LABEL, minute 17 of every hour, code $(version)"
echo "log: ~/Library/Logs/claude-routines-lane.log"
