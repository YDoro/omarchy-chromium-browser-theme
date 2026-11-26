#!/usr/bin/env bash
# Usage: policy.sh {link|unlink} <browser policy root>   (needs root for /etc)
#
# Omarchy rewrites managed/color.json on every theme change, and that policy blocks
# theme extensions. It skips policy directories that are symlinks, so `link` turns
# managed/ into one. Every other policy file stays in effect.
set -euo pipefail

moved_name=managed-chromium-browser-theme

fail() {
  echo "policy.sh: $*" >&2
  exit 1
}

(($# == 2)) || fail "usage: policy.sh {link|unlink} <policy root>"
action=$1
managed=$2/managed
moved=$2/$moved_name
ours=false
[[ -L $managed && $(readlink "$managed") == "$moved_name" ]] && ours=true

case $action in
link)
  if ! $ours; then
    [[ ! -L $managed ]] || fail "$managed is a link this script did not create"
    if [[ -d $managed ]]; then
      [[ ! -e $moved ]] || fail "both $managed and $moved exist; resolve by hand"
      mv -T "$managed" "$moved"
    elif [[ ! -d $moved ]]; then
      exit 0 # no managed policies, so nothing blocks the theme
    fi
    ln -s "$moved_name" "$managed"
  fi
  rm -f "$managed/color.json"
  ;;
unlink)
  $ours || exit 0
  rm "$managed"
  mv -T "$moved" "$managed"
  ;;
*)
  fail "unknown action '$action'"
  ;;
esac
