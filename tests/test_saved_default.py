from pathlib import Path
import subprocess
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[1]


class SavedDefaultTests(unittest.TestCase):
    def test_saved_default_c_suite(self):
        with tempfile.TemporaryDirectory() as tmp:
            binary = Path(tmp) / "saved-default"
            subprocess.run(
                ["gcc", "-Wall", "-Wextra", "-Werror", str(ROOT / "tests/saved_default.c"), "-o", str(binary)],
                check=True,
            )
            subprocess.run([str(binary)], check=True)


if __name__ == "__main__":
    unittest.main()
