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


if __name__ == "__main__":
    unittest.main()
