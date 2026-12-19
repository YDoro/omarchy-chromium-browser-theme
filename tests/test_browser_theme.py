import fcntl
import io
import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
import browser_theme as bt  # noqa: E402

COLORS = {
    "darker_background": "#050810",
    "background": "#0A0F1F",
    "foreground": "#FFFFFF",
    "dark_foreground": "#bfbfbf",
    "lighter_background": "#232735",
    "accent": "#679760",
}


class TmpCase(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.tmp = Path(tmp.name)


class ThemeTest(TmpCase):
    def setUp(self):
        super().setUp()
        self.theme = self.tmp / "theme"
        self.manifest = self.theme / "manifest.json"

    def version(self):
        return json.loads(self.manifest.read_text())["version"]

    def test_mapping(self):
        theme = bt.build_theme(COLORS, "1.1")
        self.assertEqual(theme["manifest_version"], 3)
        self.assertEqual(theme["theme"]["colors"]["frame"], [5, 8, 16])
        self.assertEqual(theme["theme"]["colors"]["toolbar"], [10, 15, 31])
        self.assertEqual(theme["theme"]["colors"]["omnibox_background"], [35, 39, 53])
        self.assertEqual(theme["theme"]["colors"]["ntp_link"], [103, 151, 96])

    def test_missing_color_keeps_previous(self):
        bt.write_theme(COLORS, self.theme)
        before = self.manifest.read_bytes()
        incomplete = {k: v for k, v in COLORS.items() if k != "accent"}
        with self.assertRaises(ValueError):
            bt.write_theme(incomplete, self.theme)
        self.assertEqual(self.manifest.read_bytes(), before)

    def test_invalid_color(self):
        with self.assertRaises(ValueError):
            bt.build_theme({**COLORS, "accent": "red"}, "1.1")

    def test_unchanged(self):
        self.assertTrue(bt.write_theme(COLORS, self.theme))
        self.assertFalse(bt.write_theme(COLORS, self.theme))
        self.assertEqual(self.version(), "1.1")

    def test_version_bumps_and_wraps(self):
        bt.write_theme(COLORS, self.theme)
        bt.write_theme({**COLORS, "accent": "#000001"}, self.theme)
        self.assertEqual(self.version(), "1.2")
        self.manifest.write_text(self.manifest.read_text().replace('"1.2"', '"1.65535"'))
        bt.write_theme(COLORS, self.theme)
        self.assertEqual(self.version(), "1.1")

    def test_corrupt_manifest(self):
        self.theme.mkdir()
        self.manifest.write_text("{not json")
        self.assertTrue(bt.write_theme(COLORS, self.theme))
        self.assertEqual(self.version(), "1.1")

    def test_read_colors_parses_resolver_output(self):
        output = "accent\t#679760\nmode\tdark\n"
        done = mock.Mock(stdout=output)
        colors_file = self.tmp / "colors.toml"
        colors_file.write_text("")
        with mock.patch.object(bt.subprocess, "run", return_value=done):
            self.assertEqual(bt.read_colors(colors_file), {"accent": "#679760", "mode": "dark"})

    def test_read_colors_missing_file(self):
        with self.assertRaises(ValueError):
            bt.read_colors(self.tmp / "nope.toml")


OURS = "/home/u/.config/chromium-browser-theme"
LINE = "--load-extension=/a,/b"


class FlagsTest(unittest.TestCase):
    def test_add_keeps_other_entries_in_order(self):
        self.assertEqual(bt.add_extension(f"--x\n{LINE}\n--y\n", OURS), f"--x\n{LINE},{OURS}\n--y\n")

    def test_add_twice_is_noop(self):
        once = bt.add_extension(LINE + "\n", OURS)
        self.assertEqual(bt.add_extension(once, OURS), once)

    def test_add_without_line_appends(self):
        self.assertEqual(bt.add_extension("--x", OURS), f"--x\n--load-extension={OURS}\n")
        self.assertEqual(bt.add_extension("", OURS), f"--load-extension={OURS}\n")

    def test_commented_line_is_ignored(self):
        self.assertEqual(
            bt.add_extension(f"# {LINE}\n", OURS), f"# {LINE}\n--load-extension={OURS}\n")

    def test_two_lines_edits_the_last(self):
        self.assertEqual(
            bt.add_extension(f"{LINE}\n--load-extension=/c\n", OURS),
            f"{LINE}\n--load-extension=/c,{OURS}\n")

    def test_remove_keeps_the_others(self):
        self.assertEqual(bt.remove_extension(f"--load-extension=/a,{OURS},/b\n", OURS), LINE + "\n")

    def test_remove_only_entry_drops_the_line(self):
        self.assertEqual(bt.remove_extension(f"--x\n--load-extension={OURS}\n", OURS), "--x\n")

    def test_remove_when_absent(self):
        self.assertEqual(bt.remove_extension(LINE + "\n", OURS), LINE + "\n")


class SetupTest(TmpCase):
    def setUp(self):
        super().setUp()
        self.loaded = f"--load-extension={bt.THEME_DIR}\n"

    def test_check_setup(self):
        blocked = self.tmp / "blocked"
        blocked.mkdir()
        (blocked / "color.json").write_text("{}")
        for flags, policy_dir, expected in [
            (self.loaded, self.tmp, []),
            (LINE, self.tmp, ["flag"]),
            (self.loaded, blocked, ["policy"]),
            ("", blocked, ["flag", "policy"]),
        ]:
            with self.subTest(expected=expected):
                self.assertEqual(bt.check_setup(flags, policy_dir), expected)

    def test_installed_lists_only_existing_binaries(self):
        here = self.tmp / "brave"
        here.write_text("")
        fake = {
            "brave": bt.replace(bt.BROWSERS["brave"], binary=str(here)),
            "chromium": bt.replace(bt.BROWSERS["chromium"], binary=str(self.tmp / "missing")),
        }
        with mock.patch.object(bt, "BROWSERS", fake):
            self.assertEqual(bt.installed(), ["brave"])

    def test_cli_installed_prints_policy_roots(self):
        fake = {
            "brave": bt.replace(bt.BROWSERS["brave"], binary=str(self.tmp / "missing")),
            "chromium": bt.replace(bt.BROWSERS["chromium"], binary=str(self.tmp)),
        }
        for argv, expected in [
            (["installed"], "chromium /etc/chromium/policies\n"),
            (["installed", "--all"], "brave /etc/brave/policies\nchromium /etc/chromium/policies\n"),
        ]:
            with self.subTest(argv=argv), mock.patch.object(bt, "BROWSERS", fake), \
                    mock.patch("sys.stdout", new_callable=io.StringIO) as out:
                self.assertEqual(bt.main(argv), 0)
                self.assertEqual(out.getvalue(), expected)

    def test_cli_flags_add_and_remove(self):
        with mock.patch.object(bt, "CONFIG_DIR", self.tmp):
            self.assertEqual(bt.main(["flags", "add", "chromium"]), 0)
            conf = self.tmp / "chromium-flags.conf"
            self.assertEqual(conf.read_text(), self.loaded)
            self.assertEqual(bt.main(["flags", "remove", "chromium"]), 0)
            self.assertEqual(conf.read_text(), "")

    def test_cli_flags_helium_has_its_own_file(self):
        with mock.patch.object(bt, "CONFIG_DIR", self.tmp):
            self.assertEqual(bt.main(["flags", "add", "helium"]), 0)
        self.assertEqual((self.tmp / "helium-browser-flags.conf").read_text(), self.loaded)
        self.assertFalse((self.tmp / "chromium-flags.conf").exists())

    def test_cli_flags_keeps_symlinked_file(self):
        real = self.tmp / "dotfiles.conf"
        real.write_text("--x\n")
        (self.tmp / "brave-flags.conf").symlink_to(real)
        with mock.patch.object(bt, "CONFIG_DIR", self.tmp):
            bt.main(["flags", "add", "brave"])
        self.assertTrue((self.tmp / "brave-flags.conf").is_symlink())
        self.assertEqual(real.read_text(), "--x\n" + self.loaded)

    def test_cli_remove_does_not_create_a_file(self):
        with mock.patch.object(bt, "CONFIG_DIR", self.tmp):
            self.assertEqual(bt.main(["flags", "remove", "brave"]), 0)
        self.assertEqual(list(self.tmp.iterdir()), [])


def window(address, cls, title, workspace):
    return {"address": address, "class": cls, "title": title, "workspace": {"name": workspace}}


class MatchTest(unittest.TestCase):
    def match(self, before, after):
        return sorted(bt.match_windows(before, after))

    def test_match_exact_titles(self):
        before = [window("1", "brave-browser", "A", "1"), window("2", "brave-browser", "B", "2")]
        after = [window("9", "brave-browser", "B", "5"), window("8", "brave-browser", "A", "5")]
        self.assertEqual(self.match(before, after), [("8", "1"), ("9", "2")])

    def test_match_duplicate_titles(self):
        before = [window("1", "chromium", "A", "1"), window("2", "chromium", "A", "2")]
        after = [window("8", "chromium", "A", "5"), window("9", "chromium", "A", "5")]
        self.assertEqual(self.match(before, after), [("8", "1"), ("9", "2")])

    def test_match_changed_titles_same_class(self):
        before = [window("1", "chromium", "A", "1"), window("2", "chromium", "B", "2")]
        after = [window("8", "chromium", "loading", "5"), window("9", "chromium", "A", "5")]
        self.assertEqual(self.match(before, after), [("8", "2"), ("9", "1")])

    def test_match_never_crosses_class(self):
        before = [window("1", "chromium", "A", "1")]
        after = [window("8", "chrome-x.com__-Default", "A", "5")]
        self.assertEqual(self.match(before, after), [])


class BrowserQueryTest(unittest.TestCase):
    def test_browser_pid_skips_helpers_and_other_profiles(self):
        output = ("  10 /opt/brave-bin/brave --type=zygote\n"
                  "  11 /opt/brave-bin/brave --user-data-dir=/tmp/x\n"
                  "  12 /opt/brave-bin/brave --ozone-platform=wayland\n")
        with mock.patch.object(bt.subprocess, "run", return_value=mock.Mock(stdout=output)):
            self.assertEqual(bt.browser_pid(bt.BROWSERS["brave"]), 12)

    def test_browser_windows_filters_by_class(self):
        clients = [window(str(i), cls, "t", "1") for i, cls in enumerate(
            ["brave-browser", "brave-x.com__-Default", "chromium", "chrome-x.com__-Default", "google-chrome", "foot",
             "helium"])]
        done = mock.Mock(stdout=json.dumps(clients))
        with mock.patch.object(bt.subprocess, "run", return_value=done):
            for name, expected in [("brave", ["0", "1"]), ("chromium", ["2", "3"]), ("helium", ["6"])]:
                with self.subTest(name=name):
                    found = bt.browser_windows(bt.BROWSERS[name])
                    self.assertEqual([w["address"] for w in found], expected)

    def test_move_window_refuses_quotes(self):
        with mock.patch.object(bt.subprocess, "run") as run:
            bt.move_window("0x1", 'a"b')
        run.assert_not_called()


class RestartTest(TmpCase):
    """A fake desktop: SIGTERM ends a process unless it is stuck, launch brings it back."""

    def setUp(self):
        super().setUp()
        self.running = {}
        self.stuck = set()
        self.windows = {}
        self.killed, self.launched, self.moved = [], [], []
        for name, fake in [
            ("browser_pid", lambda b: self.running.get(b.process)),
            ("browser_windows", lambda b: self.windows.get(b.process, [])),
            ("launch", self.launch),
            ("move_window", lambda address, workspace: self.moved.append((address, workspace))),
        ]:
            self.patch(bt, name, fake)
        self.notify = self.patch(bt, "notify", mock.Mock())
        self.patch(bt.os, "kill", self.kill)
        self.patch(bt.time, "sleep", mock.Mock())
        self.patch(bt, "RUNTIME_DIR", self.tmp)

    def patch(self, target, name, value):
        patcher = mock.patch.object(target, name, value)
        patcher.start()
        self.addCleanup(patcher.stop)
        return value

    def kill(self, pid, signal):
        self.killed.append(pid)
        for process, running in list(self.running.items()):
            if running == pid and process not in self.stuck:
                del self.running[process]

    def launch(self, browser):
        self.launched.append(browser.process)
        self.running[browser.process] = 99
        self.windows[browser.process] = [
            {**w, "address": "new" + w["address"], "workspace": {"name": "5"}}
            for w in self.windows.get(browser.process, [])]

    def test_restart_not_running(self):
        self.assertEqual(bt.restart(), 0)
        self.assertEqual((self.killed, self.launched), ([], []))

    def test_restart_no_exit(self):
        self.running = {"brave": 1}
        self.stuck = {"brave"}
        self.assertEqual(bt.restart(), 1)
        self.assertEqual(self.launched, [])
        self.assertEqual(self.notify.call_count, 1)

    def test_restart_moves_windows(self):
        self.running = {"brave": 1}
        self.windows = {"brave": [window("1", "brave-browser", "A", "11"),
                                  window("2", "brave-browser", "B", "special:scratchpad")]}
        self.assertEqual(bt.restart(), 0)
        self.assertEqual(sorted(self.moved), [("new1", "11"), ("new2", "special:scratchpad")])

    def test_restart_continues_after_failure(self):
        self.running = {"brave": 1, "chromium": 2}
        self.stuck = {"brave"}
        self.assertEqual(bt.restart(), 1)
        self.assertEqual(self.launched, ["chromium"])

    def test_restart_reports_every_failure_in_one_notification(self):
        self.running = {"brave": 1, "chromium": 2}
        self.stuck = {"brave", "chromium"}
        self.assertEqual(bt.restart(), 1)
        self.notify.assert_called_once()
        self.assertIn("Brave, Chromium", self.notify.call_args.args[0])

    def test_restart_continues_after_an_error(self):
        self.running = {"brave": 1, "chromium": 2}

        def windows(browser):
            if browser.process == "brave":
                raise subprocess.TimeoutExpired("hyprctl", 10)
            return []

        self.patch(bt, "browser_windows", windows)
        self.assertEqual(bt.restart(), 1)
        self.assertEqual(self.launched, ["chromium"])
        self.assertIn("Brave", self.notify.call_args.args[0])

    def test_restart_locked(self):
        self.running = {"brave": 1}
        with open(self.tmp / bt.LOCK_NAME, "w") as held:
            fcntl.flock(held, fcntl.LOCK_EX)
            self.assertEqual(bt.restart(), 0)
        self.assertEqual(self.killed, [])


class ApplyTest(TmpCase):
    def run_apply(self, changed, running, problems=()):
        with mock.patch.object(bt, "read_colors", return_value=COLORS), \
                mock.patch.object(bt, "write_theme", return_value=changed), \
                mock.patch.object(bt, "installed", return_value=["brave"]), \
                mock.patch.object(bt, "read_flags", return_value=""), \
                mock.patch.object(bt, "check_setup", return_value=list(problems)), \
                mock.patch.object(bt, "browser_pid", return_value=7 if running else None), \
                mock.patch.object(bt, "notify") as notify:
            self.assertEqual(bt.apply(), 0)
        return notify

    def test_apply_notifies_only_when_changed_and_running(self):
        for changed, running, expected in [(True, True, 1), (True, False, 0), (False, True, 0), (False, False, 0)]:
            with self.subTest(changed=changed, running=running):
                notify = self.run_apply(changed, running)
                self.assertEqual(notify.call_count, expected)
                if expected:
                    self.assertTrue(notify.call_args.kwargs["restart_button"])

    def test_apply_setup_problem(self):
        notify = self.run_apply(True, True, problems=["flag"])
        notify.assert_called_once_with("Browser theme needs setup", mock.ANY, restart_button=False)


class NotifyTest(TmpCase):
    def test_notify_replaces_the_previous_one(self):
        with mock.patch.object(bt, "RUNTIME_DIR", self.tmp), \
                mock.patch.object(bt.subprocess, "run", return_value=mock.Mock(stdout="42\n")) as run:
            bt.notify("H", "B", restart_button=True)
            bt.notify("H", "B", restart_button=False)
        first, second = (c.args[0] for c in run.call_args_list)
        self.assertNotIn("-r", first)
        self.assertEqual(first[first.index("--action") + 1], "Restart now")
        self.assertEqual(first[-1], "restart")
        self.assertEqual(second[second.index("-r") + 1], "42")
        self.assertNotIn("--action", second)


if __name__ == "__main__":
    unittest.main()
