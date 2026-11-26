import os
import subprocess
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent


class ScriptsTest(unittest.TestCase):
    def test_declining_changes_nothing(self):
        for script in ("setup.sh", "uninstall.sh"):
            with self.subTest(script=script), tempfile.TemporaryDirectory() as home:
                done = subprocess.run(
                    ["bash", str(ROOT / script)], input="n\n", capture_output=True, text=True,
                    env={**os.environ, "HOME": home, "PYTHONDONTWRITEBYTECODE": "1"}, timeout=30,
                )
                self.assertEqual(done.returncode, 1, done.stderr)
                self.assertIn("Aborted", done.stdout)
                self.assertEqual(list(Path(home).iterdir()), [])


if __name__ == "__main__":
    unittest.main()
