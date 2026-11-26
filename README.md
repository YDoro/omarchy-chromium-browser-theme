# Chromium Browser Theme for Omarchy

Brave and Chromium in the **exact colors** of your active Omarchy theme.

Omarchy colors these browsers through the `BrowserThemeColor` policy, which takes a single
seed color and lets Chromium derive the rest. This plugin generates a theme extension with
the literal colors instead.

The trade-off: colors apply **when the browser restarts**. After a theme switch you get a
notification with a **Restart now** button. Ignore it and the new colors load the next time
the browser opens.

## Supported browsers

| Browser | Status |
|---|---|
| Brave (`brave-bin`) | supported |
| Chromium | supported |
| Google Chrome | not supported (recent releases drop `--load-extension`) |
| Edge, Vivaldi and others | untested, not configured |

Requires Omarchy with the shell plugin system, Hyprland, `uwsm`, and Python 3.

## Install

```bash
omarchy plugin add https://github.com/ydoro/chromium-browser-theme --enable
~/.config/omarchy/plugins/io.github.ydoro.chromium-browser-theme/setup.sh
```

Then run the restart command `setup.sh` prints. `brave://restart` and `chrome://restart` are not
enough the first time: they reuse the old command line and never read the new flag.

## What `setup.sh` changes

For each supported browser that is installed, after asking:

1. Adds `~/.config/chromium-browser-theme` to `--load-extension` in `~/.config/brave-flags.conf`
   or `~/.config/chromium-flags.conf`, keeping the entries already there.
2. **With `sudo`**, runs `policy.sh`: moves `/etc/brave/policies/managed` (or the Chromium one) to
   `managed-chromium-browser-theme`, leaves a `managed` link pointing to it, and deletes
   `color.json`. Omarchy skips policy folders that are links, so it stops writing the color policy
   that would block the theme. Your other policies stay in effect.

An Omarchy update may undo either change, or you may install another browser later. The plugin
then notifies you to run `setup.sh` again.

## Restarting

**Restart now** closes every running Brave and Chromium, reopens them with
`--restore-last-session`, and moves windows back to their workspaces. As with any restart, you
lose private windows, unsubmitted forms, calls, screen shares and running downloads. Window
placement is matched by title, so windows can swap places when titles change.

If a browser does not close within 20 seconds, it is left alone and you are told.

## Uninstall

Run this **before** removing the plugin:

```bash
~/.config/omarchy/plugins/io.github.ydoro.chromium-browser-theme/uninstall.sh
omarchy plugin remove io.github.ydoro.chromium-browser-theme
```

It reverts the flags and policy folders and restores Omarchy's color policy.

## Development

```bash
python3 -B -m unittest discover -s tests
omarchy plugin validate .
/usr/lib/qt6/bin/qmllint -I /usr/share/omarchy/shell Service.qml
```

## License

MIT
