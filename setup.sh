#!/usr/bin/env bash
# One-time setup: load the generated theme in each installed browser and move
# Omarchy's color policy out of its way.
set -euo pipefail

dir=$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)
theme() { python3 -I -B "$dir/browser_theme.py" "$@"; }

mapfile -t browsers < <(theme installed)
((${#browsers[@]})) || {
  echo "No supported browser found (Brave or Chromium)." >&2
  exit 1
}

echo "This sets up the theme for:"
for entry in "${browsers[@]}"; do
  read -r name root <<<"$entry"
  echo "  $name"
  echo "    - adds the theme folder to --load-extension in your $name flags file"
  echo "    - with sudo: turns $root/managed into a link and deletes its color.json,"
  echo "      so Omarchy no longer writes its color policy there"
done
read -rp "Continue? [y/N] " answer || answer=
[[ $answer == [yY] ]] || {
  echo "Aborted. Nothing changed."
  exit 1
}

theme apply --no-notify
for entry in "${browsers[@]}"; do
  read -r name root <<<"$entry"
  sudo "$dir/policy.sh" link "$root"
  theme flags add "$name"
done

echo "Done. To load the theme, restart the running browsers with this command"
echo "(brave://restart and chrome://restart keep the old flags, so they are not enough):"
echo "  python3 -I -B '$dir/browser_theme.py' restart"
