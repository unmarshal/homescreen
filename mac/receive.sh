#!/bin/sh
# The receiving end of mac/push.sh, as the forced command of the push's own ssh key, so a key that runs unattended
# (no passphrase, no security-key touch) can only replace the History file. On the box that runs homescreen:
#
#   install -m 755 mac/receive.sh ~/.local/bin/homescreen-receive
#   # then one line in ~/.ssh/authorized_keys (the from= range is your LAN):
#   restrict,from="192.168.0.0/16",command="$HOME/.local/bin/homescreen-receive" ssh-ed25519 AAAA... homescreen-push
#
# authorized_keys does not expand $HOME: write the absolute path. The command push.sh sends is never run; only the
# byte count on its first line (": homescreen-push SIZE;") is read. The file arrives on stdin and replaces History
# only if exactly that many bytes arrived.
set -eu
size="$(printf '%s\n' "${SSH_ORIGINAL_COMMAND:-}" | sed -n '1s/^: homescreen-push \([0-9][0-9]*\);.*/\1/p')"
[ -n "$size" ] || { echo "homescreen-receive: expected a push from mac/push.sh" >&2; exit 2; }
d="${HOMESCREEN_DATA:-$HOME/.local/share/homescreen}/history"
mkdir -p "$d"
cat >"$d/History.part"
got="$(wc -c <"$d/History.part" | tr -d ' ')"
if [ "$got" -ne "$size" ]; then
  rm -f "$d/History.part"
  echo "homescreen-receive: got $got of $size bytes" >&2
  exit 1
fi
mv -f "$d/History.part" "$d/History"
