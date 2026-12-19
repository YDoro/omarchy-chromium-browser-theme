#!/usr/bin/env bash
# Undo setup.sh. Run it before `omarchy plugin remove`.
set -euo pipefail

dir=$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)
theme() { python3 -I -B "$dir/browser_theme.py" "$@"; }

echo "This removes the theme from your browser flags, restores Omarchy's color policy"
echo "(with sudo) and deletes the generated theme folder."
read -rp "Continue? [y/N] " answer || answer=
[[ $answer == [yY] ]] || {
  echo "Aborted. Nothing changed."
  exit 1
}

# Every supported browser, including ones uninstalled since setup.
mapfile -t browsers < <(theme installed --all)
declare -A unlinked=() # Helium shares Chromium's policy folder
for entry in "${browsers[@]}"; do
  read -r name root <<<"$entry"
  theme flags remove "$name"
  [[ -z ${unlinked[$root]:-} ]] || continue
  unlinked[$root]=1
  if [[ -L $root/managed || -d $root/managed-chromium-browser-theme ]]; then
    sudo "$dir/policy.sh" unlink "$root"
  fi
done

rm -rf -- "$HOME/.config/chromium-browser-theme"
omarchy-theme-set-browser
echo "Done. Quit your browser completely and open it again to drop the theme"
echo "(brave://restart and chrome://restart keep the old flags)."
