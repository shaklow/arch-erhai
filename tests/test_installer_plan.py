import json
from pathlib import Path
import subprocess
import tempfile
import unittest


INSTALLER = Path(__file__).resolve().parents[1] / "installer/erhai-plan"
ROOT = "11111111-1111-4111-8111-111111111111"
ESP = "22222222-2222-4222-8222-222222222222"
ROOT_TYPE = "0FC63DAF-8483-4772-8E79-3D69D8477DE4"
ESP_TYPE = "C12A7328-F81F-11D2-BA4B-00A0C93EC93B"


class InstallerPlanTest(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)
        self.observation = self.root / "observations.json"
        self.observation.write_text(json.dumps({
            "model": "OPD2413", "device": "erhai", "platform": "sun", "android_build": "fixture",
        }))

    def map(self, filename, partition, partition_type, node):
        path = self.root / filename
        path.write_text(json.dumps({"partitiontable": {
            "label": "gpt", "unit": "sectors", "sectorsize": 4096, "partitions": [{
                "node": node, "uuid": partition, "type": partition_type, "start": 2048, "size": 76800,
            }],
        }}))
        return path

    def plan(self, *layouts):
        layout_args = [argument for path in layouts for argument in ("--layout", path)]
        return subprocess.run([
            INSTALLER, "plan", self.observation, "--root-partuuid", ROOT, "--esp-partuuid", ESP,
            *layout_args,
        ], text=True, capture_output=True)

    def test_plan_confirms_partitions_in_two_saved_maps(self):
        root = self.map("root.json", ROOT, ROOT_TYPE, "/dev/sda18")
        esp = self.map("esp.json", ESP, ESP_TYPE, "/dev/sdb17")
        result = self.plan(root, esp)
        self.assertEqual(result.returncode, 0, result.stderr)
        mapping = json.loads(result.stdout)["partition_map"]
        self.assertEqual(mapping["root"]["node"], "/dev/sda18")
        self.assertEqual(mapping["esp"]["size_bytes"], 300 * 1024 ** 2)

    def test_plan_refuses_missing_duplicate_and_wrongly_typed_partitions(self):
        root = self.map("root.json", ROOT, ROOT_TYPE, "/dev/sda18")
        wrong_esp = self.map("wrong.json", ESP, ROOT_TYPE, "/dev/sdb17")
        for layouts, diagnostic in (
            ((root,), "missing from the saved maps"),
            ((root, root), "appears more than once"),
            ((root, wrong_esp), "unexpected GPT type"),
        ):
            with self.subTest(diagnostic=diagnostic):
                result = self.plan(*layouts)
                self.assertNotEqual(result.returncode, 0)
                self.assertIn(diagnostic, result.stderr)


if __name__ == "__main__":
    unittest.main()
