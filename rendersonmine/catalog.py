"""Read bundled public measurements. These rows never enter the matching engine."""

import csv
from pathlib import Path

from .workflow import read_json

PACKAGE = Path(__file__).resolve().parent
ROOT = PACKAGE / "benchmarks"
if not ROOT.is_dir():
    ROOT = PACKAGE.parent / "benchmarks"


def csv_rows(name):
    with (ROOT / name).open(encoding="utf-8-sig", newline="") as stream:
        yield from csv.DictReader(stream)


def measurement(file, index, gpu, model, status, seconds, peak, unit, context, **detail):
    return {"source": f"{file} #{index}", "gpu": gpu, "model": model, "status": status,
            "seconds": float(seconds) if seconds else None,
            "peak": f"{float(peak):g} {unit}" if peak else None, "context": context, **detail}


def shape(r):
    return {k: int(float(r[k])) for k in ("width", "height", "frames", "batch", "steps")
            if r.get(k)}


def catalog():
    for i, r in enumerate(csv_rows("additional.csv"), 1):
        note = " | ".join(filter(None, (r["task"], r["precision"], r["timing"],
                                       r["peak_method"], r["context"])))
        yield measurement("additional.csv", i, r["gpu"], r["model"], r["status"],
                          r["seconds"], r["peak"], r["peak_unit"], note,
                          detail={k: v for k, v in r.items() if v}, **shape(r))

    for i, r in enumerate(csv_rows("smeltcore.csv"), 1):
        if r["runtime"] != "comfyui":
            continue
        size = f'{r["width"]}x{r["height"]}'
        if r["frames"]:
            size += 'x' + r["frames"]
        caution = " | reported peak absent from raw sample log" if i == 1 else ""
        yield measurement("smeltcore.csv", i, r["gpu_name"], r["model_slug"],
                          "ok" if r["ok"] == "true" else "failure", r["wall_s"],
                          r["peak_device_mib"], "MiB",
                          f'{r["session_id"]} run {r["run"]} | {size} | {r["quantization"]} | '
                          f'{r["steps"]} steps | cold start {r["cold_start"]} | '
                          f'wall time, device peak sampled every {r["sample_ms"]} ms{caution}',
                          **shape(r), precision=r["quantization"], capacity=r["vram_total_mib"],
                          exclude=bool(caution))

    for i, r in enumerate(csv_rows("arc.csv"), 1):
        size = "x".join(r[k] for k in ("width", "height", "frames") if r[k])
        yield measurement("arc.csv", i, r["gpu"], r["model"], r["status"], r["seconds"],
                          None, None, f'{r["file"]} sample {r["sample"]} | {r["task"]} | '
                          f'{size} | steps {r["steps"] or "unknown"} | {r["timing"]} | '
                          f'{r["role"] or "role unknown"}', **shape(r))

    for file in ("moss.csv", "moss-followup.csv"):
        for i, r in enumerate(csv_rows(file), 1):
            yield measurement(file, i, r["gpu"], "MOSS Image " + r["format"], "summary",
                              r["median_s_per_image"], r["peak_vram_gb"], "GB",
                              f'Median seconds/image | {r["images"]} images | '
                              f'timed images {r.get("timed_images", "unspecified")} | '
                              'peak unit as published')

    for i, r in enumerate(read_json(ROOT / "b50.json")["summary"], 1):
        status = r["errors"][0]["type"] if r["errors"] else "summary"
        yield measurement("b50.json", i, "Intel Arc Pro B50", r["model"], status,
                          r["warm_wall_median_s"], r["peak_process_vram_gib"], "GiB",
                          f'{r["resolution"]} square | {r["successful_jobs"]}/{r["attempted_jobs"]} '
                          'completed | warm median, caches enabled, process peak, CPU offload')

    for gpu, field, seed in (("AMD Radeon RX 6800", "rx6800_s", "rx"),
                             ("AMD Radeon 780M", "780m_s", "780m")):
        for i, r in enumerate(read_json(ROOT / "radeon.json")["music_rows"], 1):
            yield measurement("radeon.json", f"{i}/{seed}", gpu, r["workflow"], "ok",
                              r[seed + "_execution_seconds"], None, None,
                              f'ComfyUI 0.37.2 | ROCm | execution time | seed {r[seed + "_seed"]}')
        for i, r in enumerate(csv_rows("radeon.csv"), 1):
            yield measurement("radeon.csv", f"{i}/{seed}", gpu, r["task"], "reported",
                              r[field], None, None, "ComfyUI 0.37.2 | ROCm | reported time")

    for i, r in enumerate(csv_rows("krea.csv"), 1):
        yield measurement("krea.csv", i, "GeForce RTX 5090", "Krea 2", "reported",
                          r["seconds"], None, None,
                          f'{r["test"]} | {r["mode"]} | input {r["input"]} | 1920x2560 | '
                          '8 steps | warm request time')

    for i, r in enumerate(csv_rows("gguf.csv"), 1):
        size = "x".join(str(int(float(r[k]))) for k in ("w", "h", "frames") if r[k])
        yield measurement("gguf.csv", i, "NVIDIA GeForce RTX 3050 Laptop", r["workflow"],
                          r["error_type"] or r["status"], r["wall_s"], r["vram_peak_mib"], "MiB",
                          f'{r["suite"]} / {r["group"]} / {r["job"]} | {r["env"]} | '
                          f'{r["unet"]} {r["quant"]} | {size} | wall time, device peak (250 ms) | '
                          f'cached nodes: {r["cached"] or "none listed"}',
                          **shape(dict(r, width=r["w"], height=r["h"])), artifact=r["unet"],
                          exclude=bool(r["cached"]) or "synthetic" in r["unet"].lower()
                          or r["workflow"] not in {"anima_t2i", "zimage_t2i", "flux_schnell_t2i",
                                                  "wan5b_t2v", "wan14b_t2v", "ltx25_full", "minimax_full"})


def search_text(row):
    # Avoid accidental matches in long fractional timings, URLs and revision IDs.
    d = row.get("detail", {})
    values = [row[k] for k in ("gpu", "model", "status", "source", "peak", "context")]
    values.extend((row.get("artifact"), d.get("series"), d.get("evidence"), d.get("attribution")))
    if row.get("width"):
        values.append(f"{row['width']}x{row['height']}")
    return " ".join(str(v) for v in values if v).casefold()


def search(rows, query):
    terms = query.casefold().split()
    for row in rows:
        text = search_text(row)
        if all(term in text for term in terms):
            yield row
