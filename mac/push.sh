#!/bin/sh
# Copy Brave's History file (it is locked while Brave runs), check the copy is whole, and push it to the box that
# runs homescreen. Set HOMESCREEN_HOST to an ssh destination, e.g. user@host.
set -eu
: "${HOMESCREEN_HOST:?set HOMESCREEN_HOST, e.g. user@host}"
SRC="${HOMESCREEN_HISTORY:-$HOME/Library/Application Support/BraveSoftware/Brave-Browser/Default/History}"
TMP="$(mktemp -d)"
trap 'rm -rf "$TMP"' EXIT
for try in 1 2 3; do
  cp "$SRC" "$TMP/History"
  [ "$(sqlite3 "$TMP/History" 'pragma quick_check' 2>/dev/null)" = ok ] && break
  [ "$try" = 3 ] && { echo "History copy failed its check three times" >&2; exit 1; }
  sleep 5
done
ssh "$HOMESCREEN_HOST" 'mkdir -p ~/.local/share/homescreen/history'
scp -q "$TMP/History" "$HOMESCREEN_HOST:.local/share/homescreen/history/History.part"
ssh "$HOMESCREEN_HOST" 'mv ~/.local/share/homescreen/history/History.part ~/.local/share/homescreen/history/History'
