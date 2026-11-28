#!/bin/sh
# Copy Brave's History file (it is locked while Brave runs), check the copy is whole, and push it to the box that
# runs homescreen. Set HOMESCREEN_HOST to an ssh destination, e.g. user@host, and HOMESCREEN_SSH_KEY to the push's
# own key (see mac/receive.sh); without it, ssh uses your usual keys and agent.
set -eu
: "${HOMESCREEN_HOST:?set HOMESCREEN_HOST, e.g. user@host}"
SRC="${HOMESCREEN_HISTORY:-$HOME/Library/Application Support/BraveSoftware/Brave-Browser/Default/History}"
TMP="$(mktemp -d)"
trap 'rm -rf "$TMP"' EXIT
# A copy counts only if no commit landed while it was taken (size and mtime unchanged) and SQLite finds it whole;
# quick_check alone passes copies torn mid-transaction (see lib/snapshot.py).
for try in 1 2 3 4 5; do
  before="$(/usr/bin/stat -f '%z %Fm' "$SRC")"
  cp "$SRC" "$TMP/History"
  [ "$(/usr/bin/stat -f '%z %Fm' "$SRC")" = "$before" ] \
    && [ "$(sqlite3 "$TMP/History" 'pragma quick_check' 2>/dev/null)" = ok ] && break
  [ "$try" = 5 ] && { echo "no whole copy of History after five tries" >&2; exit 1; }
  sleep 3
done
SIZE="$(wc -c <"$TMP/History" | tr -d ' ')"
# One connection: the file goes over stdin and replaces History only if every byte arrived. A key restricted to
# mac/receive.sh ignores this command and does the same, reading only the byte count on its first line.
set -- ssh -o BatchMode=yes
if [ -n "${HOMESCREEN_SSH_KEY:-}" ]; then
  set -- "$@" -i "$HOMESCREEN_SSH_KEY" -o IdentitiesOnly=yes -o IdentityAgent=none
fi
"$@" "$HOMESCREEN_HOST" ": homescreen-push $SIZE;"' d="$HOME/.local/share/homescreen/history"; mkdir -p "$d" &&
  cat >"$d/History.part" && [ "$(wc -c <"$d/History.part")" -eq '"$SIZE"' ] && mv -f "$d/History.part" "$d/History"' \
  <"$TMP/History"
