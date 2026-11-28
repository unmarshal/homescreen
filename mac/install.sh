#!/bin/sh
# Install a launchd job that pushes the History file every day at 06:00 (and at login).
# usage: HOMESCREEN_HOST=user@host [HOMESCREEN_SSH_KEY=~/.ssh/homescreen_push] [HOMESCREEN_HISTORY=/path/to/History]
#        ./install.sh  (Brave by default; the key and receive.sh: see mac/receive.sh)
set -eu
: "${HOMESCREEN_HOST:?set HOMESCREEN_HOST, e.g. user@host}"
DIR="$(cd "$(dirname "$0")" && pwd)"
mkdir -p "$HOME/.local/bin"
cp "$DIR/push.sh" "$HOME/.local/bin/homescreen-push"
chmod +x "$HOME/.local/bin/homescreen-push"
PLIST="$HOME/Library/LaunchAgents/local.homescreen-push.plist"
cat > "$PLIST" <<PL
<?xml version="1.0" encoding="UTF-8"?>
<!DOCTYPE plist PUBLIC "-//Apple//DTD PLIST 1.0//EN" "http://www.apple.com/DTDs/PropertyList-1.0.dtd">
<plist version="1.0"><dict>
  <key>Label</key><string>local.homescreen-push</string>
  <key>ProgramArguments</key><array><string>$HOME/.local/bin/homescreen-push</string></array>
  <key>EnvironmentVariables</key><dict><key>HOMESCREEN_HOST</key><string>$HOMESCREEN_HOST</string>${HOMESCREEN_HISTORY:+<key>HOMESCREEN_HISTORY</key><string>$HOMESCREEN_HISTORY</string>}${HOMESCREEN_SSH_KEY:+<key>HOMESCREEN_SSH_KEY</key><string>$HOMESCREEN_SSH_KEY</string>}</dict>
  <key>StartCalendarInterval</key><dict><key>Hour</key><integer>6</integer><key>Minute</key><integer>0</integer></dict>
  <key>RunAtLoad</key><true/>
  <key>StandardErrorPath</key><string>/tmp/homescreen-push.log</string>
</dict></plist>
PL
launchctl unload "$PLIST" 2>/dev/null || true
launchctl load "$PLIST"
echo "installed: $PLIST (pushes to $HOMESCREEN_HOST daily at 06:00 and now)"
