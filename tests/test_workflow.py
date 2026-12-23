import json
import subprocess
import sys
import unittest
from copy import deepcopy
from pathlib import Path
from tempfile import TemporaryDirectory

from rendersonmine.workflow import inspect, read_json

FIX = Path(__file__).parent / "fixtures"


class WorkflowTests(unittest.TestCase):
    def setUp(self):
        self.graph = read_json(FIX / "cup.json")

    def test_inventory(self):
        result = inspect(self.graph)
        self.assertEqual(result["settings"]["2.width"], 512)
        self.assertEqual(result["settings"]["5.steps"], 20)
        self.assertFalse(result["unresolved"])
        self.assertNotIn("blue ceramic", json.dumps(result))

    def test_shared_model(self):
        loader = deepcopy(self.graph["nodes"][0])
        loader["id"] = 8
        self.graph["nodes"].append(loader)
        self.graph["last_node_id"] = 8
        self.assertEqual(inspect(self.graph)["models"], {"fictional.safetensors": [1, 8]})

    def test_bad_graphs(self):
        for edit, error in [({"version": 1}, "version"), ({"nodes": []}, "nodes"),
                            ({"links": [[1, 2, 0, 999, 0, "CLIP"]]}, "links"),
                            ({"last_link_id": True}, "last_link_id")]:
            with self.subTest(edit=edit), self.assertRaisesRegex(ValueError, error):
                inspect(self.graph | edit)
        with self.assertRaisesRegex(ValueError, "API prompt"):
            inspect({"1": {"class_type": "KSampler"}})
        self.graph["nodes"][1]["id"] = 1
        with self.assertRaisesRegex(ValueError, "duplicate node"):
            inspect(self.graph)

    def test_bypassed_and_linked(self):
        self.graph["nodes"][0]["mode"] = 4
        self.graph["nodes"][1]["inputs"] = [{"widget": {"name": "batch_size"}}]
        self.assertEqual(len(inspect(self.graph)["unresolved"]), 2)

    def test_cli_invalid_json(self):
        with TemporaryDirectory() as folder:
            path = Path(folder) / "test.json"
            for raw, expected in [('{"private":', "invalid JSON"), ('{"x":1,"x":2}', "duplicate")]:
                path.write_text(raw, encoding="utf-8")
                result = subprocess.run([sys.executable, "-m", "rendersonmine", str(path)],
                                        capture_output=True, text=True)
                self.assertEqual(result.returncode, 2)
                self.assertIn(expected, result.stderr)
                self.assertNotIn("private", result.stderr)
                self.assertFalse(result.stdout)
                self.assertEqual(path.read_text(encoding="utf-8"), raw)

    def test_cli_card_is_allowlisted(self):
        self.graph["nodes"][2]["widgets_values"] = ["unique private prompt"]
        self.graph["nodes"][0]["widgets_values"] = [r"C:\Users\private\checkpoint"]
        with TemporaryDirectory() as folder:
            path = Path(folder) / "test.json"
            path.write_text(json.dumps(self.graph), encoding="utf-8")
            out = subprocess.check_output([sys.executable, "-m", "rendersonmine", str(path),
                                           "--card"])
            self.assertNotIn(b"private", out)
            self.assertEqual(json.loads(out), dict(verdict="Unknown", synthetic=False,
                                                   exact_runs=0, successes=0))
