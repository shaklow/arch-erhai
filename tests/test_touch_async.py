from pathlib import Path
import subprocess
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[1]


class TouchAsyncTests(unittest.TestCase):
    def test_touch_async_c_suite(self):
        with tempfile.TemporaryDirectory() as tmp:
            binary = Path(tmp) / "touch-async"
            subprocess.run(
                ["gcc", "-Wall", "-Wextra", "-Werror", str(ROOT / "tests/touch_async.c"), "-o", str(binary)],
                check=True,
            )
            subprocess.run([str(binary)], check=True)


if __name__ == "__main__":
    unittest.main()
