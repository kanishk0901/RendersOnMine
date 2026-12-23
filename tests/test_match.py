import unittest
from pathlib import Path

from rendersonmine.benchmark import telemetry
from rendersonmine.match import compare, memory, template
from rendersonmine.workflow import inspect, read_json

FIX = Path(__file__).parent / "fixtures"


class EvidenceTests(unittest.TestCase):
    def setUp(self):
        self.workflow = read_json(FIX / "cup.json")
        self.graph = inspect(self.workflow)
        self.target = read_json(FIX / "target.json")
        self.ok, self.other = read_json(FIX / "runs.json")
        self.fail = self.ok | dict(source="failure", outcome="failure", cause="out of memory")

    def check(self, *runs):
        return compare(self.graph, self.target, list(runs))

    def test_success_and_deduplication(self):
        result = self.check(self.ok, self.ok, self.other)
        self.assertEqual(result["verdict"], "Observed success")
        self.assertEqual(result["exact_runs"], 1)
        self.assertEqual(result["runs"][0]["source"], "demo-1")
        self.assertTrue(result["synthetic"])

    def test_same_source_conflict(self):
        with self.assertRaisesRegex(ValueError, "conflicts"):
            self.check(self.ok, self.fail | {"source": "demo-1"})

    def test_mixed_outcomes(self):
        self.assertEqual(self.check(self.fail)["verdict"], "Observed failure")
        result = self.check(self.ok, self.fail)
        self.assertEqual(result["verdict"], "Mixed evidence")
        self.assertEqual(result["exact_runs"], 2)

    def test_differences(self):
        self.assertEqual(self.check(self.other)["verdict"], "Similar only")
        for change in ({"precision": "fp32"}, {"offload": "disabled"},
                       {"model_ids": {"1": "b" * 64}}, {"gpu": "Other GPU"}):
            result = self.check(self.ok | {"config": self.target | change})
            self.assertEqual(result["verdict"], "Similar only")
            self.assertEqual(result["runs"][0]["group"], "similar")
        self.workflow["nodes"][1]["widgets_values"][0] = 768
        self.graph = inspect(self.workflow)
        result = self.check(self.ok)
        self.assertIn("settings", result["runs"][0]["differences"])
        self.assertEqual(result["verdict"], "Similar only")

    def test_unresolved_node(self):
        self.workflow["nodes"][-1]["type"] = "ThirdParty"
        self.graph = inspect(self.workflow)
        result = self.check(self.ok | {"workflow_sha256": self.graph["workflow_sha256"]})
        self.assertEqual(result["verdict"], "Unknown")
        self.assertIn("ThirdParty", result["blockers"][0])

    def test_missing_data(self):
        self.assertEqual(self.check()["verdict"], "Unknown")
        for change in ({"fresh": False}, {"fresh": "true"}, {"settings": {}},
                       {"config": self.target | {"precision": "unknown"}}):
            self.assertEqual(self.check(self.ok | change)["verdict"], "Unknown")
        self.target.pop("model_ids")
        self.assertEqual(self.check(self.ok)["verdict"], "Unknown")

    def test_no_peak_inferred(self):
        rows = self.check(self.ok | {"fresh": False},
                          self.fail | {"cause": "missing model", "peak_vram": None})["runs"]
        self.assertTrue(all(r["peak_vram"] is None for r in rows))
        self.assertEqual(rows[1]["cause"], "missing model")

    def test_units(self):
        self.assertEqual(memory("8192 MiB"), memory("8 GiB"))
        self.assertNotEqual(memory("8GB"), memory("8 GiB"))
        self.target["vram"] = "8192 MiB"
        self.assertEqual(self.check(self.ok)["exact_runs"], 1)
        for value in ("8", "-1 GB", "0 B", "GB", "8 gib"):
            with self.assertRaises(ValueError):
                memory(value)

    def test_no_synthetic_pooling(self):
        with self.assertRaisesRegex(ValueError, "synthetic"):
            self.check(self.ok, self.other | {"synthetic": False})

    def test_templates(self):
        target = template(self.graph, "target")
        run, = template(self.graph, "runs")
        self.assertEqual(target["model_ids"], {"1": None})
        self.assertEqual(run["config"], target)
        self.assertEqual(run["workflow_sha256"], self.ok["workflow_sha256"])
        self.assertEqual(run["settings"], self.ok["settings"])
        self.assertIsNone(run["outcome"])

    def test_inconsistent_record(self):
        result = self.check(self.ok | {"settings": {"2.batch": True}})
        self.assertEqual(result["verdict"], "Unknown")
        result = self.check(self.ok | {"settings": {"2.batch": 7}})
        self.assertIn("conflict", result["runs"][0]["notes"][0])
        with self.assertRaisesRegex(ValueError, "peak exceeds"):
            self.check(self.ok | {"peak_vram": "10 GiB"})

    def test_without_measurement_method(self):
        result = self.check(self.ok | {"method": None})
        self.assertIsNone(result["runs"][0]["peak_vram"])
        self.assertEqual(result["verdict"], "Observed success")

    def test_synthetic_telemetry(self):
        raw = {"device_info": {"name": "GPU A"},
               "benchmark_data": {"execution_elapsed_time": 3.1},
               "nvidia_smi_data_info": {"nvidia_smi_query_params": "timestamp, memory.used"},
               "nvidia_smi_data": ["t1, 315\n", "t2, 400\n", "t3, 200\n"]}
        result = telemetry(raw)
        self.assertEqual(result["peak_vram"], "400 MiB")
        self.assertEqual(result["seconds"], 3.1)
        self.assertEqual(result["device"], "GPU A")
        self.assertIsNone(telemetry(raw | {"nvidia_smi_data": []})["peak_vram"])
        with self.assertRaises(ValueError):
            telemetry(raw | {"nvidia_smi_data": ["t1, 100\nt1, 900"]})
