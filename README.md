# Chromium Browser Theme for Omarchy

Brave, Chromium and Helium in the **exact colors** of your active Omarchy theme.

## Why this exists

I know Omarchy already ships something similar. It passes **a single color** to the browser through
the `BrowserThemeColor` policy, and the browser builds the whole theme from it: Chromium (and Brave)
derives a Material You palette from that seed. The result often looks different from the rest of
your system, because the browser picks its own shades instead of using the ones from your Omarchy
theme.

This plugin generates a browser theme with the **literal colors** of your Omarchy theme instead, so
the browser matches the rest of the desktop.

The trade-off: colors apply **when the browser restarts**. After a theme switch you get a
notification with a **Restart now** button. Ignore it and the new colors load the next time
the browser opens.

## How it looks

After you switch the Omarchy theme, a notification offers to restart the browser. Until you do,
the browser keeps the previous colors.

![Chromium still showing the previous theme, with the "Browser theme updated" notification and its "Restart now" button](screenshots/restart-notification.png)

Click **Restart now**. The browser reopens with your tabs, and the tab strip, toolbar, address bar
and new tab page use the exact colors of the new theme.

![Chromium after the restart, with the colors of the new Omarchy theme](screenshots/after-restart.png)

If a browser does not close within 20 seconds (for example, it is waiting on a download or a
dialog), it is left running and you are told. Close it and open it again to get the new colors.

![Notification: "Chromium did not restart. Close and open it again to apply the new colors."](screenshots/restart-failed.png)

Screenshots were taken on a fresh Omarchy install in [tryomarchy](https://tryomarchy.dev/).

## Supported browsers

| Browser                       | Status                                                  |
| ----------------------------- | ------------------------------------------------------- |
| Brave (`brave-bin`)           | supported                                               |
| Chromium                      | supported                                               |
| Helium (`helium-browser-bin`) | supported                                               |
| Google Chrome                 | not supported (recent releases drop `--load-extension`) |
| Edge, Vivaldi and others      | untested, not configured                                |

Requires Omarchy with the shell plugin system, Hyprland, `uwsm`, and Python 3.

## Install

```bash
omarchy plugin add https://github.com/ydoro/omarchy-chromium-browser-theme --enable
~/.config/omarchy/plugins/io.github.ydoro.chromium-browser-theme/setup.sh
```

`setup.sh` shows what it will change and asks before doing it. Until it runs, the browser keeps the
colors Omarchy derives from its single seed color:

![Terminal after "omarchy plugin add", with setup.sh asking "Continue? [y/N]", next to Chromium in its default Omarchy colors](screenshots/add-plugin.png)

Once it finishes, the generated theme is loaded and the browser shows the theme colors. `setup.sh`
ends by printing the restart command to run:

![Terminal after setup.sh finished, next to Chromium with the dark theme applied and its "Installed theme" bar](screenshots/plugin-configured.png)

Then run the restart command `setup.sh` prints. `brave://restart` and `chrome://restart` are not
enough the first time: they reuse the old command line and never read the new flag.

## What `setup.sh` changes

For each supported browser that is installed, after asking:

1. Adds `~/.config/chromium-browser-theme` to `--load-extension` in `~/.config/brave-flags.conf`
   or `~/.config/chromium-flags.conf` (Helium: `~/.config/helium-browser-flags.conf`), keeping the
   entries already there.
2. **With `sudo`**, runs `policy.sh`: moves `/etc/brave/policies/managed` (or the Chromium one) to
   `managed-chromium-browser-theme`, leaves a `managed` link pointing to it, and deletes
   `color.json`. Omarchy skips policy folders that are links, so it stops writing the color policy
   that would block the theme. Your other policies stay in effect. Helium reads Chromium's policy
   folder (`/etc/chromium/policies`), so with both installed it's done once.

An Omarchy update may undo either change, or you may install another browser later. The plugin
then notifies you to run `setup.sh` again.

## Restarting

**Restart now** closes every running Brave, Chromium and Helium, reopens them with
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
