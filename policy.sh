#!/usr/bin/env bash
# Usage: policy.sh {link|unlink} <browser policy root>   (needs root for /etc)
#
# Omarchy rewrites managed/color.json on every theme change, and that policy blocks
# theme extensions. It skips policy directories that are symlinks, so `link` turns
# managed/ into one. Every other policy file stays in effect. Omarchy's policy repair
# replaces the link with a fresh real folder; both actions merge the two again.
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
    if [[ -d $managed && -d $moved ]]; then
      cp -a "$managed/." "$moved/" # the fresh folder wins
      rm -rf -- "$managed"
    elif [[ -d $managed ]]; then
      mv -T "$managed" "$moved"
    elif [[ ! -d $moved ]]; then
      exit 0 # no managed policies, so nothing blocks the theme
    fi
    ln -s "$moved_name" "$managed"
  fi
  rm -f "$managed/color.json"
  ;;
unlink)
  [[ -d $moved ]] || exit 0
  if $ours; then
    rm "$managed"
  elif [[ -L $managed ]]; then
    exit 0
  fi
  if [[ -d $managed ]]; then
    cp -a --update=none "$moved/." "$managed/" # the fresh folder wins
    rm -rf -- "$moved"
  else
    mv -T "$moved" "$managed"
  fi
  ;;
*)
  fail "unknown action '$action'"
  ;;
esac
