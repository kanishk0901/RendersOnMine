import csv
import json
import subprocess
import sys
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory

from rendersonmine.benchmark import draft, telemetry
from rendersonmine.catalog import ROOT, catalog, csv_rows, search
from rendersonmine.match import compare
from rendersonmine.workflow import inspect, read_json

FIX = Path(__file__).parent / "fixtures"


def cli(*args):
    return json.loads(subprocess.check_output([sys.executable, "-m", "rendersonmine", *args]))


class PilotTests(unittest.TestCase):
    def setUp(self):
        self.graph = inspect(read_json(FIX / "cup.json"))
        self.target = read_json(FIX / "target.json")
        self.ok, self.other = read_json(FIX / "runs.json")
        self.raw = {"device_info": {"name": "Demo", "pytorch_version": "test"},
                    "benchmark_data": {"execution_elapsed_time": 12.25},
                    "synthetic": True,
                    "nvidia_smi_data_info": {"nvidia_smi_query_params": "memory.total, memory.used"},
                    "nvidia_smi_data": ["8192, 7034\n", "8192, 6922\n"]}

    def test_benchmark_draft(self):
        with TemporaryDirectory() as temp:
            file = Path(temp) / "benchmark.json"
            file.write_text(json.dumps(self.raw), encoding="utf-8")
            row, = cli(FIX / "cup.json", "--template", "runs", "--benchmark", file)
        self.assertEqual(row["config"]["vram"], "8192 MiB")
        self.assertEqual(row["config"]["gpu"], "Demo")
        self.assertEqual(row["config"]["torch"], "test")
        self.assertEqual(row["peak_vram"], "7034 MiB")
        self.assertEqual(row["seconds"], 12.25)
        self.assertTrue(row["synthetic"])
        self.assertIsNone(row["fresh"])
        self.assertIsNone(row["outcome"])
        self.assertEqual(row["source"], draft(self.graph, self.raw)["source"])

    def test_reject_inconsistent_telemetry(self):
        for rows in (["8192, 9000"], ["8192, 123", "16384, 456"]):
            with self.assertRaises(ValueError):
                telemetry(self.raw | {"nvidia_smi_data": rows})

    def test_lower_peak_only_with_comparable_data(self):
        alt = self.ok | {"source": "variant", "config": self.target | {"offload": "full"},
                         "peak_vram": "5 GiB"}
        def suggestions(*runs):
            return compare(self.graph, self.target, [self.ok, *runs])["lower_peaks"]
        self.assertEqual(suggestions(alt)[0]["changes"], {"offload": "full"})
        self.assertFalse(suggestions(alt | {"fresh": False}))
        self.assertFalse(suggestions(alt | {"method": "allocator"}))
        self.assertFalse(suggestions(alt | {"config": self.other["config"]}))
        self.assertFalse(suggestions(alt, alt | {"source": "conflict", "outcome": "failure",
                                                 "cause": "out of memory"}))

    def test_directory_and_repeated_inputs(self):
        with TemporaryDirectory() as temp:
            folder = Path(temp)
            graph = read_json(FIX / "cup.json")
            (folder / "a.json").write_text(json.dumps(graph))
            graph["nodes"][1]["widgets_values"][0] = 768
            (folder / "b.json").write_text(json.dumps(graph))
            (folder / "bad.json").write_text("{")
            results = cli(folder, "--target", FIX / "target.json", "--runs", FIX / "runs.json",
                          "--runs", FIX / "runs.json", "--json")
            self.assertEqual(results[0]["exact_runs"], 1)
            self.assertEqual(results[1]["verdict"], "Unknown")
            self.assertIn("invalid JSON", results[2]["error"])

    def test_disconnected_sampler(self):
        workflow = read_json(FIX / "cup.json")
        workflow["links"] = []
        graph = inspect(workflow)
        self.assertTrue(any("sampler connections" in issue for issue in graph["unresolved"]))

    def test_private_source_and_cause_do_not_escape(self):
        failure = self.ok | {"source": "private path", "outcome": "failure", "cause": "private text"}
        with TemporaryDirectory() as temp:
            file = Path(temp) / "failure.json"
            file.write_text(json.dumps([failure]))
            result = cli(FIX / "cup.json", "--target", FIX / "target.json", "--runs", file, "--card")
        self.assertEqual(result["verdict"], "Observed failure")
        self.assertNotIn("private", json.dumps(result))


class PublishedDataTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.rows = list(catalog())

    def test_catalog_identity(self):
        self.assertEqual(len(self.rows), 4231)
        self.assertEqual(len({r["source"] for r in self.rows}), len(self.rows))
        self.assertEqual(len({r["gpu"] for r in self.rows}), 43)
        self.assertTrue(all("workflow_sha256" not in r for r in self.rows))

    def test_real_smeltcore_run_and_device_log(self):
        # Compare the normalized export with the original session and GPU sample log.
        ltx = list(search(self.rows, "5060 ltx-2-5"))
        original = list(csv_rows("runs-original.csv"))
        self.assertEqual(len(ltx), len(original))
        self.assertEqual(len(ltx), 15)
        for record, raw in zip(ltx, original):
            self.assertEqual(record["gpu"], "NVIDIA GeForce RTX 5060 Ti")
            self.assertEqual(record["seconds"], float(raw["wall_s"]))
            self.assertEqual(record["peak"], raw["peak_mib"] + " MiB")
            self.assertIn("run " + raw["run"] + " |", record["context"])
        with (ROOT / "vram-samples.csv").open(newline="") as stream:
            samples = [(int(row[1]), int(row[2])) for row in csv.reader(stream)]
        self.assertEqual(max(samples), (15912, 16311))
        self.assertEqual(ltx[12]["peak"], "15912 MiB")
        self.assertEqual(ltx[12]["seconds"], 143.39)
        self.assertIn("absent", ltx[0]["context"])

    def test_radeon_and_krea(self):
        self.assertEqual(len(list(search(self.rows, "radeon."))), 18)
        self.assertEqual(len(list(search(self.rows, "5090 krea"))), 20)
        a, b = search(self.rows, "music3_20s")
        self.assertEqual([a["seconds"], b["seconds"]], [178.2, 470.5])

    def test_real_gguf_result(self):
        row = next(r for r in self.rows if r["source"] == "gguf.csv #1")
        self.assertIn("3050 Laptop", row["gpu"])
        self.assertAlmostEqual(row["seconds"], 19.038426876068115)
        self.assertEqual(row["peak"], "2808 MiB")
        self.assertTrue(list(search(self.rows, "3050 OutOfMemoryError")))

    def test_real_intel_export(self):
        row, = search(self.rows, "B50 zimage-fp8 512 square")
        self.assertEqual(row["gpu"], "Intel Arc Pro B50")
        self.assertAlmostEqual(row["seconds"], 5.026780507003423)
        self.assertEqual(row["peak"], "12.5411 GiB")
        self.assertIn("process peak", row["context"])
        error, = search(self.rows, "B50 zimage-int8")
        self.assertEqual(error["status"], "AssertionError")
        self.assertIsNone(error["seconds"])

    def test_filtered_arc_records(self):
        rows = cli("--catalog", "arc.csv", "--json")
        self.assertEqual(len(rows), 513)
        self.assertEqual(sum(r["status"] == "ok" for r in rows), 488)
        self.assertTrue(all(r["peak"] is None for r in rows))
