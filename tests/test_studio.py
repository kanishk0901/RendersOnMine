import json
import unittest
from pathlib import Path

from rendersonmine.fit import candidate, candidates, estimate, family, gib, library, workflow_request
from rendersonmine.hardware import merge_gpus
from rendersonmine.studio import Bridge, document

GPU = {"name": "NVIDIA RTX 4060 Laptop GPU", "ram": 16, "vram": 8}
JOB = {"model": "Z-Image Turbo"}


def sample(**changes):
    row = dict(gpu="GeForce RTX 3060", model=JOB["model"], status="ok",
               peak="4096 MiB", source="lab.csv #1", width=1024, height=1024)
    return candidate(row | changes)


class CheckTests(unittest.TestCase):
    def test_vendor_transfer(self):
        self.assertEqual(estimate(JOB, GPU, [sample()])["title"], "Likely to run")
        self.assertEqual(estimate(JOB, GPU, [sample(gpu="AMD RX 6800")])["groups"], 0)

    def test_capacity_and_pressure(self):
        self.assertEqual(estimate(JOB, GPU, [sample(peak="12 GiB")])["title"], "Likely too large")
        self.assertEqual(estimate(JOB, GPU, [sample(peak="7600 MiB")])["tone"], "warn")
        self.assertEqual(estimate(JOB, GPU, [sample(detail={"peak_ram_gb": "25"})])["tone"], "warn")
        self.assertEqual(estimate(JOB, GPU, [sample(peak=None)])["tone"], "neutral")
        self.assertEqual(estimate(JOB, {}, [sample()])["tone"], "neutral")
        self.assertAlmostEqual(gib("10 GB"), 9.3132257, places=5)

    def test_no_duplicate_votes(self):
        rows = [sample(source=f"lab.csv #{i}", peak=f"{i} GiB") for i in range(1, 7)]
        result = estimate(JOB, GPU, rows)
        self.assertEqual(result["groups"], 1)
        self.assertEqual(result["evidence"][0]["peak"], "6 GiB")
        self.assertIsNone(sample(detail={"series": "stress_repeat"}))
        self.assertIsNone(sample(detail={"gpu_count": "2"}))
        self.assertIsNone(sample(exclude=True))
        self.assertIsNone(sample(status="quality_warning"))
        self.assertIsNone(sample(status="ValueError"))
        self.assertEqual(estimate(JOB, GPU, rows+[sample(status="oom")])["tone"], "warn")

    def test_model_filters(self):
        for name in ["flux1-schnell-Q4_K_S.gguf", "flux1-dev-fp8.safetensors"]:
            self.assertIn("FLUX.1", family(name))
        self.assertNotEqual(family("flux1-dev"), family("flux1-schnell"))
        for req in [dict(batch=4), dict(width=2048, height=2048), dict(precision="Q8"),
                    dict(frames=70), dict(model="Krea 2")]:
            self.assertEqual(estimate(JOB | req, GPU, [sample()])["groups"], 0)
        self.assertEqual(estimate(JOB | dict(complex=True), GPU, [sample()])["tone"], "neutral")

    def test_json(self):
        graph = (Path(__file__).parent / "fixtures/cup.json").read_text()
        request = workflow_request(graph.replace("fictional", "flux1-schnell-Q4_K_S"))
        self.assertEqual(request["precision"], "Q4")
        self.assertEqual(request["model"], "FLUX.1 Schnell")
        self.assertEqual(request["width"], 512)
        self.assertIn("error", Bridge().check(json.dumps({"raw": "{", "profile": GPU})))
        self.assertIn("error", Bridge().check(json.dumps({"request": JOB, "profile": {"vram": -8}})))

    def test_system(self):
        nv = [dict(name="RTX 4090", vram=24), dict(name="RTX 4090", vram=24)]
        dx = [dict(name="RTX 4090", vram=23)]*3 + [dict(name="Intel", vram=1)]
        self.assertEqual(merge_gpus(dx, nv), nv+[dx[-1]])

    def test_index(self):
        api = Bridge()
        self.assertEqual(api.info()["count"], 4231)
        self.assertEqual(api.search("", "new", False, 0)["total"], 1116)
        self.assertEqual(api.search("", "new", True, 0)["total"], 576)
        self.assertEqual(api.search("", "community", False, 0)["total"], 50)
        self.assertEqual(api.search("zzznotfound", "", False, 0)["rows"], [])
        self.assertFalse(any(c["row"].get("exclude") for c in candidates()))
        self.assertEqual(len(library()), 4231)
        html = document()
        self.assertNotIn("{{app.js}}", html)
        self.assertIn("Can I run it?", html)
