#!/usr/bin/env python3
"""Give Chromium-based browsers the exact colors of the active Omarchy theme."""

import argparse
import json
import re
import subprocess
import sys
from pathlib import Path

THEME_DIR = Path.home() / ".config/chromium-browser-theme"
COLORS = Path.home() / ".local/state/omarchy/current/theme/colors.toml"

# Omarchy color -> Chromium theme keys it paints.
COLOR_KEYS = {
    "darker_background": ("frame", "frame_inactive"),
    "background": ("toolbar", "ntp_background"),
    "foreground": ("tab_text", "bookmark_text", "toolbar_text", "toolbar_button_icon", "omnibox_text", "ntp_text"),
    "dark_foreground": ("tab_background_text",),
    "lighter_background": ("omnibox_background",),
    "accent": ("ntp_link",),
}


def read_colors(colors_file: Path) -> dict[str, str]:
    """Resolve a theme's colors, including Omarchy's derived shades."""
    if not colors_file.is_file():
        raise ValueError(f"no theme colors at {colors_file}")
    try:
        done = subprocess.run(
            ["omarchy-theme-color", "--file", str(colors_file), "--all"],
            capture_output=True, text=True, check=True, timeout=10,
        )
    except (OSError, subprocess.SubprocessError) as error:
        raise ValueError(f"could not read theme colors: {error}") from error
    return dict(line.split("\t", 1) for line in done.stdout.splitlines() if "\t" in line)


def build_theme(colors: dict[str, str], version: str) -> dict:
    painted = {}
    for name, keys in COLOR_KEYS.items():
        value = colors.get(name, "")
        if not re.fullmatch(r"#[0-9a-fA-F]{6}", value):
            raise ValueError(f"theme color '{name}' is missing or not #rrggbb: {value!r}")
        rgb = list(bytes.fromhex(value[1:]))
        painted.update({key: rgb for key in keys})
    return {"manifest_version": 3, "name": "Omarchy Theme", "version": version, "theme": {"colors": painted}}


def write_theme(colors: dict[str, str], theme_dir: Path) -> bool:
    """Write the theme extension; True only when its colors changed."""
    manifest = theme_dir / "manifest.json"
    try:
        old = json.loads(manifest.read_text())
        old_colors = old["theme"]["colors"]
        patch = int(old["version"].rsplit(".", 1)[1])
    except (OSError, ValueError, KeyError, TypeError, IndexError, AttributeError):
        old_colors, patch = None, 0
    # Chromium caps each version part at 65535.
    theme = build_theme(colors, f"1.{patch % 65535 + 1}")
    if theme["theme"]["colors"] == old_colors:
        return False
    theme_dir.mkdir(parents=True, exist_ok=True)
    staged = manifest.with_suffix(".tmp")
    staged.write_text(json.dumps(theme, indent=2) + "\n")
    staged.replace(manifest)
    return True


def apply(notify_user: bool = True) -> int:
    try:
        write_theme(read_colors(COLORS), THEME_DIR)
    except (ValueError, OSError) as error:
        print(f"browser_theme: {error}", file=sys.stderr)
        return 1
    return 0


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest="command", required=True)
    commands.add_parser("apply").add_argument("--no-notify", action="store_true")
    args = parser.parse_args(argv)
    return apply(notify_user=not args.no_notify)


if __name__ == "__main__":
    sys.exit(main())
