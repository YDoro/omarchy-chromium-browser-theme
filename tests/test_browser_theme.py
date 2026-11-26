import io
import json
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


if __name__ == "__main__":
    unittest.main()
