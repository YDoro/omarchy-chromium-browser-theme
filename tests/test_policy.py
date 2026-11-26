import os
import subprocess
import tempfile
import unittest
from pathlib import Path

SCRIPT = Path(__file__).resolve().parent.parent / "policy.sh"
MOVED = "managed-chromium-browser-theme"


class PolicyTest(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        self.managed = self.root / "managed"
        self.moved = self.root / MOVED

    def populate(self):
        self.managed.mkdir()
        (self.managed / "omarchy.json").write_text("{}")
        (self.managed / "color.json").write_text("{}")

    def run_policy(self, action):
        return subprocess.run(["bash", str(SCRIPT), action, str(self.root)], capture_output=True, text=True)

    def assert_linked(self):
        self.assertTrue(self.managed.is_symlink())
        self.assertEqual(os.readlink(self.managed), MOVED)
        self.assertTrue((self.managed / "omarchy.json").is_file())
        self.assertFalse((self.managed / "color.json").exists())

    def test_link(self):
        self.populate()
        self.assertEqual(self.run_policy("link").returncode, 0)
        self.assert_linked()

    def test_link_twice(self):
        self.populate()
        self.run_policy("link")
        (self.managed / "color.json").write_text("{}")
        self.assertEqual(self.run_policy("link").returncode, 0)
        self.assert_linked()

    def test_link_refuses_foreign_symlink(self):
        (self.root / "other").mkdir()
        (self.root / "other" / "color.json").write_text("{}")
        self.managed.symlink_to("other")
        self.assertEqual(self.run_policy("link").returncode, 1)
        self.assertEqual(os.readlink(self.managed), "other")
        self.assertTrue((self.root / "other" / "color.json").exists())

    def replace_link_like_omarchy(self):
        """Omarchy's policy repair removes the link and recreates a real folder."""
        self.populate()
        self.run_policy("link")
        (self.moved / "admin.json").write_text("admin")
        self.managed.unlink()
        self.populate()
        (self.managed / "omarchy.json").write_text("new")

    def test_link_repairs_a_replaced_link(self):
        self.replace_link_like_omarchy()
        self.assertEqual(self.run_policy("link").returncode, 0)
        self.assert_linked()
        self.assertEqual((self.managed / "omarchy.json").read_text(), "new")
        self.assertEqual((self.managed / "admin.json").read_text(), "admin")

    def test_unlink_after_a_replaced_link(self):
        self.replace_link_like_omarchy()
        self.assertEqual(self.run_policy("unlink").returncode, 0)
        self.assertFalse(self.managed.is_symlink())
        self.assertFalse(self.moved.exists())
        self.assertEqual((self.managed / "omarchy.json").read_text(), "new")
        self.assertEqual((self.managed / "admin.json").read_text(), "admin")
        self.assertTrue((self.managed / "color.json").exists())

    def test_unlink_when_managed_is_gone(self):
        self.populate()
        self.run_policy("link")
        self.managed.unlink()
        self.assertEqual(self.run_policy("unlink").returncode, 0)
        self.assertTrue((self.managed / "omarchy.json").is_file())
        self.assertFalse(self.moved.exists())

    def test_link_without_managed(self):
        self.assertEqual(self.run_policy("link").returncode, 0)
        self.assertEqual(list(self.root.iterdir()), [])

    def test_unlink(self):
        self.populate()
        self.run_policy("link")
        self.assertEqual(self.run_policy("unlink").returncode, 0)
        self.assertTrue(self.managed.is_dir())
        self.assertFalse(self.managed.is_symlink())
        self.assertTrue((self.managed / "omarchy.json").is_file())
        self.assertFalse(self.moved.exists())

    def test_unlink_when_not_linked(self):
        self.populate()
        self.assertEqual(self.run_policy("unlink").returncode, 0)
        self.assertEqual(sorted(p.name for p in self.managed.iterdir()), ["color.json", "omarchy.json"])

    def test_unknown_action_fails(self):
        self.populate()
        self.assertEqual(self.run_policy("remove").returncode, 1)
        self.assertTrue((self.managed / "color.json").exists())


if __name__ == "__main__":
    unittest.main()
