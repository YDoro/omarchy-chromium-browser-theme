#!/usr/bin/env python3
"""Give Chromium-based browsers the exact colors of the active Omarchy theme."""

import argparse
import fcntl
import json
import os
import re
import signal
import subprocess
import sys
import time
from dataclasses import dataclass, replace
from pathlib import Path

CONFIG_DIR = Path.home() / ".config"
THEME_DIR = CONFIG_DIR / "chromium-browser-theme"
COLORS = Path.home() / ".local/state/omarchy/current/theme/colors.toml"
RUNTIME_DIR = Path(os.environ.get("XDG_RUNTIME_DIR") or f"/run/user/{os.getuid()}")
LOCK_NAME = "chromium-browser-theme.lock"
NOTIFICATION_ID_NAME = "chromium-browser-theme.notification"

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
    # Helium reads Chromium's policy folder, so it shares Chromium's policy fix.
    "helium": Browser("/opt/helium-browser-bin/helium", "helium", "helium-browser", "helium-browser-flags.conf",
                      "/etc/chromium/policies", r"helium(-.*)?"),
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


def browser_pid(browser: Browser) -> int | None:
    """The main process of the user's default profile, if running."""
    done = subprocess.run(["ps", "-o", "pid=,args=", "-C", browser.process],
                          capture_output=True, text=True, timeout=10)
    for line in done.stdout.splitlines():
        if "--type=" not in line and "--user-data-dir" not in line:
            return int(line.split()[0])
    return None


def browser_windows(browser: Browser) -> list[dict]:
    try:
        done = subprocess.run(["hyprctl", "clients", "-j"], capture_output=True, text=True, check=True, timeout=10)
        clients = json.loads(done.stdout)
    except (OSError, subprocess.SubprocessError, ValueError):
        return []
    return [client for client in clients if re.fullmatch(browser.window_class, client["class"])]


def match_windows(before: list[dict], after: list[dict]) -> list[tuple[str, str]]:
    """Pair each reopened window with a former workspace of the same class."""
    former = list(before)
    unmatched = []
    moves = []

    def take(window, same):
        found = next((old for old in former if same(old, window)), None)
        if found:
            former.remove(found)
            moves.append((window["address"], found["workspace"]["name"]))
        return found

    for window in after:
        if not take(window, lambda old, new: (old["class"], old["title"]) == (new["class"], new["title"])):
            unmatched.append(window)
    for window in unmatched:
        take(window, lambda old, new: old["class"] == new["class"])
    return moves


def move_window(address: str, workspace: str) -> None:
    # The names go into a Lua expression; refuse anything that could end a string.
    if any(char in workspace + address for char in '"\\'):
        return
    expression = f'hl.dsp.window.move({{ workspace = "{workspace}", follow = false, window = "address:{address}" }})'
    subprocess.run(["hyprctl", "dispatch", expression], capture_output=True, timeout=10)


def launch(browser: Browser) -> None:
    subprocess.Popen(
        ["setsid", "-f", "uwsm-app", "--", browser.launcher, "--restore-last-session"],
        stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
    )


def notify(headline: str, body: str, restart_button: bool) -> None:
    id_file = RUNTIME_DIR / NOTIFICATION_ID_NAME
    command = ["omarchy-notification-send", "-p"]
    try:
        previous = id_file.read_text().strip()
    except OSError:
        previous = ""
    if previous.isdigit():
        command += ["-r", previous]
    command += [headline, body]
    if restart_button:
        command += ["--action", "Restart now", "python3", "-I", "-B", str(Path(__file__).resolve()), "restart"]
    try:
        done = subprocess.run(command, capture_output=True, text=True, check=True, timeout=10)
        id_file.write_text(done.stdout.strip())
    except (OSError, subprocess.SubprocessError) as error:
        print(f"browser_theme: could not notify: {error}", file=sys.stderr)


def wait_for(condition, seconds: float = 20) -> bool:
    for _ in range(int(seconds / 0.5)):
        if condition():
            return True
        time.sleep(0.5)
    return condition()


def restart_browser(browser: Browser) -> bool:
    pid = browser_pid(browser)
    if pid is None:
        return True
    before = browser_windows(browser)
    try:
        os.kill(pid, signal.SIGTERM)
    except ProcessLookupError:
        pass
    if not wait_for(lambda: browser_pid(browser) is None):
        return False
    launch(browser)
    wait_for(lambda: len(browser_windows(browser)) >= len(before))
    time.sleep(2)  # titles settle while tabs restore
    for address, workspace in match_windows(before, browser_windows(browser)):
        move_window(address, workspace)
    return True


def restart() -> int:
    with open(RUNTIME_DIR / LOCK_NAME, "w") as lock:
        try:
            fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except BlockingIOError:
            return 0  # a restart is already under way
        failed = []
        for name, browser in BROWSERS.items():
            try:
                restarted = restart_browser(browser)
            except (OSError, subprocess.SubprocessError) as error:
                print(f"browser_theme: restarting {name}: {error}", file=sys.stderr)
                restarted = False
            if not restarted:
                failed.append(name.title())
        # One notification: each one replaces the previous.
        if failed:
            notify(f"{', '.join(failed)} did not restart", "Close and open it again to apply the new colors.",
                   restart_button=False)
    return 1 if failed else 0


def apply(notify_user: bool = True) -> int:
    try:
        changed = write_theme(read_colors(COLORS), THEME_DIR)
    except (ValueError, OSError) as error:
        print(f"browser_theme: {error}", file=sys.stderr)
        return 1
    if not notify_user:
        return 0
    browsers = [BROWSERS[name] for name in installed()]
    if any(check_setup(read_flags(b), Path(b.policy_root) / "managed") for b in browsers):
        notify("Browser theme needs setup", "Run setup.sh again.", restart_button=False)
    elif changed and any(browser_pid(b) for b in browsers):
        notify("Browser theme updated", "Restart your browser to apply the new colors", restart_button=True)
    return 0


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest="command", required=True)
    commands.add_parser("apply").add_argument("--no-notify", action="store_true")
    commands.add_parser("installed").add_argument("--all", action="store_true")
    commands.add_parser("restart")
    flags = commands.add_parser("flags")
    flags.add_argument("action", choices=("add", "remove"))
    flags.add_argument("browser", choices=tuple(BROWSERS))
    args = parser.parse_args(argv)
    if args.command == "installed":
        for name in BROWSERS if args.all else installed():
            print(name, BROWSERS[name].policy_root)
        return 0
    if args.command == "restart":
        return restart()
    if args.command == "flags":
        return edit_flags(args.action, args.browser)
    return apply(notify_user=not args.no_notify)


if __name__ == "__main__":
    sys.exit(main())
