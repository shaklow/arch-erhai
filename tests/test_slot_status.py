from pathlib import Path
import runpy
import unittest

decode = runpy.run_path(str(Path(__file__).resolve().parents[1] / 'scripts/slot-status.py'))['decode']


class SlotStatus(unittest.TestCase):
    def test_qualcomm_gpt(self):
        for n in range(8):
            attrs = [50] + [51+i for i in range(3) if n & (1 << i)]
            self.assertEqual(decode("RequiredPartition GUID:" + ",".join(map(str, attrs))),
                             f"active=1 successful=0 retry-count={n} unbootable=0")
        self.assertEqual(decode("GUID:49,50,54"), "active=1 successful=1 retry-count=0 unbootable=0")
        self.assertEqual(decode("GUID:55"), "active=0 successful=0 retry-count=0 unbootable=1")
