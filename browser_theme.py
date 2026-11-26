#!/usr/bin/env python3
"""Give Chromium-based browsers the exact colors of the active Omarchy theme."""

import argparse
import json
import re
import subprocess
import sys
from dataclasses import dataclass, replace
from pathlib import Path

CONFIG_DIR = Path.home() / ".config"
THEME_DIR = CONFIG_DIR / "chromium-browser-theme"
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

FLAG = "--load-extension="


@dataclass(frozen=True)
class Browser:
    binary: str
    process: str
    launcher: str
    flags_file: str  # in CONFIG_DIR
    policy_root: str
    window_class: str  # regex, full match


BROWSERS = {
    "brave": Browser("/opt/brave-bin/brave", "brave", "brave", "brave-flags.conf",
                     "/etc/brave/policies", r"brave(-.*)?"),
    "chromium": Browser("/usr/lib/chromium/chromium", "chromium", "chromium", "chromium-flags.conf",
                        "/etc/chromium/policies", r"chromium(-browser)?|chrome-.*"),
}


def installed() -> list[str]:
    return [name for name, browser in BROWSERS.items() if Path(browser.binary).exists()]


def _loaded(line: str) -> list[str]:
    return [entry for entry in line.strip().removeprefix(FLAG).split(",") if entry]


def _last_flag_line(lines: list[str]) -> int | None:
    # Chromium honors only the last --load-extension it is given.
    return next((i for i in reversed(range(len(lines))) if lines[i].strip().startswith(FLAG)), None)


def add_extension(flags_text: str, path: str) -> str:
    lines = flags_text.splitlines()
    index = _last_flag_line(lines)
    if index is None:
        lines.append(FLAG + path)
    elif path in _loaded(lines[index]):
        return flags_text
    else:
        lines[index] = FLAG + ",".join([*_loaded(lines[index]), path])
    return "\n".join(lines) + "\n"


def remove_extension(flags_text: str, path: str) -> str:
    lines = flags_text.splitlines()
    index = _last_flag_line(lines)
    if index is None or path not in _loaded(lines[index]):
        return flags_text
    kept = [entry for entry in _loaded(lines[index]) if entry != path]
    lines[index:index + 1] = [FLAG + ",".join(kept)] if kept else []
    return "".join(line + "\n" for line in lines)


def check_setup(flags_text: str, policy_dir: Path) -> list[str]:
    """What would stop the theme from loading: "flag" and/or "policy"."""
    lines = flags_text.splitlines()
    index = _last_flag_line(lines)
    problems = []
    if index is None or str(THEME_DIR) not in _loaded(lines[index]):
        problems.append("flag")
    if (policy_dir / "color.json").exists():
        problems.append("policy")
    return problems


def read_flags(browser: Browser) -> str:
    try:
        return (CONFIG_DIR / browser.flags_file).read_text()
    except FileNotFoundError:
        return ""


def edit_flags(action: str, name: str) -> int:
    browser = BROWSERS[name]
    edit = add_extension if action == "add" else remove_extension
    old = read_flags(browser)
    new = edit(old, str(THEME_DIR))
    if new != old:
        # Write through a symlinked (dotfiles) config instead of replacing the link.
        target = (CONFIG_DIR / browser.flags_file).resolve()
        target.parent.mkdir(parents=True, exist_ok=True)
        staged = target.with_name(target.name + ".tmp")
        staged.write_text(new)
        staged.replace(target)
    return 0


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
    commands.add_parser("installed").add_argument("--all", action="store_true")
    flags = commands.add_parser("flags")
    flags.add_argument("action", choices=("add", "remove"))
    flags.add_argument("browser", choices=tuple(BROWSERS))
    args = parser.parse_args(argv)
    if args.command == "installed":
        for name in BROWSERS if args.all else installed():
            print(name, BROWSERS[name].policy_root)
        return 0
    if args.command == "flags":
        return edit_flags(args.action, args.browser)
    return apply(notify_user=not args.no_notify)


if __name__ == "__main__":
    sys.exit(main())
