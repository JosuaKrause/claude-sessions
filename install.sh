#!/usr/bin/env bash
# Links the commands and the end-of-maintenance service of this repo into place. Safe to run again. The timers are
# claude-autostart's: set up your sessions (README.md), then run `claude-autostart on`.
# A different file that is already there is kept as NAME.before-claude-sessions.
set -euo pipefail
repo=$(cd "$(dirname "$0")" && pwd -P)
link() {
  mkdir -p "$(dirname "$2")"
  if [ -e "$2" ] && [ ! -L "$2" ] && ! cmp -s "$1" "$2"; then
    mv "$2" "$2.before-claude-sessions"; echo "kept the old $2 as $2.before-claude-sessions"
  fi
  ln -sfn "$1" "$2.new" && mv -T "$2.new" "$2"  # in one step: never a moment without the command
  echo "$2 -> $1"
}
for f in "$repo"/bin/*; do link "$f" "$HOME/.local/bin/${f##*/}"; done
for f in "$repo"/systemd/*.service; do link "$f" "$HOME/.config/systemd/user/${f##*/}"; done
systemctl --user daemon-reload
echo "the automatic start stays as it is; to change it: claude-autostart on|off"
"$HOME/.local/bin/claude-autostart" status
