"""Conservative analogies from public measurements, separate from exact comparison."""
import re
from functools import lru_cache
from .catalog import catalog
from .workflow import inspect, parse_json

FAMILIES = (
    ("Z-Image Turbo", r"zimageturbo|zimaget2i"),
    ("FLUX.1 Schnell", r"flux1?schnell"),
    ("Anima Turbo", r"animaturbo"),
    ("FLUX.1 Dev", r"flux1dev"),
    ("Stable Diffusion 1.5", r"stablediffusion15|sd15|v15pruned"),
    ("Qwen Image 2.1", r"qwenimage21|qwen21turbo"),
    ("MiniMax H3", r"minimaxh3|pih3|h3ultimate"),
    ("LTX 2.5", r"ltxv?25"),
    ("Wan 2.2 5B", r"wan(?:22)?(?:ti2v)?5b"),
    ("Wan 2.2 14B", r"wan(?:22)?(?:i2v|t2v|a)?14b"),
    ("Krea 2", r"krea2"),
    ("MOSS Image", r"mossimage"),
    ("MAGI-2 Preview", r"magi2preview"),
    ("FLUX.2 Klein 4B", r"flux2klein4b"),
    ("SDXL", r"sdxl|sdxlbase|stablediffusionxl"),
)
MODELS = [name for name, _ in FAMILIES]


def compact(s):
    return re.sub("[^a-z0-9]", "", s.lower())


def family(label):
    label = compact(label)
    return next((k for k, pattern in FAMILIES if re.search(pattern, label)), None)


def precision(label):
    m = re.search(r"(?<![a-z0-9])(bf16|fp16|fp8|nf4|int8|nvfp4|w4a8|q[2-8])", label.lower())
    return m[1].upper() if m else ""


def vendor(name):
    s = compact(name)
    for maker, pattern in (("NVIDIA", "rtx|gtx|nvidia|a10g|l40s|^t4$"),
                           ("AMD", "amd|radeon|rx[0-9]"), ("Intel", "intel|arc[ab]"),
                           ("Apple", "apple")):
        if re.search(pattern, s):
            return maker
    return None


def gpu_key(label):
    return compact(label).replace("nvidia", "").replace("geforce", "").removesuffix("gpu")


def workflow_request(raw):
    if not isinstance(raw, str) or len(raw) > 8_388_608:
        raise ValueError("Choose a workflow under 8 MB.")
    graph = inspect(parse_json(raw))
    ids = {i for k in ("UNETLoader", "CheckpointLoaderSimple") for i in graph["nodes"].get(k, [])}
    files = [f for f, keys in graph["models"].items() if ids.intersection(keys)]
    name = files[0].replace("\\", "/").split("/")[-1] if len(files) == 1 else ""
    params = {k.split(".")[-1]: v for k, v in graph["settings"].items()}
    return dict(model=family(name) or "", precision=precision(name) or precision(str(params.get("weight_dtype", ""))),
                width=params.get("width"), height=params.get("height"), batch=params.get("batch"),
                checkpoint=name[:140], issues=graph["unresolved"][:4],
                complex=bool(graph["unresolved"] or len(files) != 1 or len(ids) != 1
                             or len(graph["nodes"].get("EmptyLatentImage", [])) != 1
                             or "LoraLoader" in graph["nodes"]))


def number(x, limit=100000):
    if x is None or x == "":
        return None
    if isinstance(x, bool) or not 0 < float(x) <= limit:
        raise ValueError("Enter a positive value within the allowed range.")
    return float(x)


def gib(measure):
    if measure:
        n, unit = measure.split()
        return float(n) * {"GB": 10**9 / 2**30, "GiB": 1, "MiB": 1/1024}[unit]
    return None


@lru_cache(maxsize=1)
def library():
    return tuple(catalog())


def board_size(row):
    d = row.get("detail", {})
    if row.get("capacity"):
        return float(row["capacity"])/1024
    m = re.match(r"([0-9.]+) (MiB|GB|GiB)", d.get("vram_capacity", ""))
    if m:
        return float(m[1]) / (1024 if m[2] == "MiB" else 1)
    return None


def candidate(r):
    d = r.get("detail", {})
    if (r.get("exclude") or d.get("series") == "stress_repeat"
            or int(d.get("gpu_count") or 1) != 1 or r["status"] not in
            {"ok", "reported", "summary", "oom", "torch.OutOfMemoryError"}):
        return None
    label = r.get("artifact") or r["model"]
    model = family(label)
    if not model:
        return None
    return dict(row=r, model=model, peak=gib(r["peak"]),
                size=board_size(r), ram=number(d.get("peak_ram_gb")), vendor=vendor(r["gpu"]),
                precision=precision(r.get("precision") or d.get("precision") or label),
                provider=d.get("attribution") or r["source"].split(" #")[0],
                oom=r["status"] in ("oom", "torch.OutOfMemoryError"))


@lru_cache(maxsize=1)
def candidates():
    return tuple(c for r in library() if (c := candidate(r)))


def estimate(request, profile, pool=None):
    """Show a screening result, never a probability or claim of a fresh run."""
    gpu = str(profile.get("name") or "")[:120]
    vram = number(profile.get("vram"))
    ram = number(profile.get("ram"))
    free = profile.get("free")
    model = request.get("model")
    fmt = request.get("precision") or ""
    width, height, frames, batch = [number(request.get(k)) for k in ("width", "height", "frames", "batch")]
    if bool(width) != bool(height):
        raise ValueError("Set both width and height or leave both blank.")
    if any(n and not n.is_integer() for n in (width, height, frames, batch)):
        raise ValueError("Use whole numbers for dimensions, frames and batch.")
    notes = []
    def result(title, tone, reason, evidence=()):
        return dict(title=title, tone=tone, reason=reason, notes=notes, model=model,
                    evidence=[c["row"] for c in evidence[:6]], groups=len(evidence))

    if not model or model not in MODELS:
        return result("Model not recognized", "neutral", "Choose the model family manually or inspect the saved graph in Advanced.")
    if not vendor(gpu) or not vram or vram < 1:
        return result("Check your GPU", "neutral", "Select a graphics card and enter dedicated VRAM in System. Shared RAM is not dedicated VRAM.")
    groups = {}
    for c in candidates() if pool is None else pool:
        r = c["row"]
        if c["model"] != model or c["vendor"] != vendor(gpu):
            continue
        if fmt and c["precision"] != fmt:
            continue
        if frames and (not r.get("frames") or not 0.8 <= frames/r["frames"] <= 1.25):
            continue
        if width and (not r.get("width") or not r.get("height")
                      or not 0.75 <= width*height/(r["width"]*r["height"]) <= 1.3):
            continue
        if batch and batch != r.get("batch", 1):
            continue
        # Keep one conservative representative per publisher, GPU and outcome.
        key = c["provider"], gpu_key(r["gpu"]), c["oom"]
        if key not in groups or (c["peak"] or 0) > (groups[key]["peak"] or 0):
            groups[key] = c
    if not groups:
        return result("Not enough data", "neutral", "No comparable test covers these settings on this GPU vendor. Try a model-only check or browse other benchmarks.")
    ordered = sorted(groups.values(), key=lambda c: (
        gpu_key(c["row"]["gpu"]) != gpu_key(gpu), c["peak"] is None,
        abs((c["peak"] or 0)-vram)))
    # Prefer the same adapter. Otherwise use measurements from the same vendor.
    same = [c for c in ordered if gpu_key(c["row"]["gpu"]) == gpu_key(gpu)]
    close = [c for c in ordered if c["size"] and .75 <= c["size"]/vram <= 1.25]
    nearby = same or close or ordered
    completed = [c for c in nearby if not c["oom"]]
    peaks = [c["peak"] for c in completed if c["peak"]]
    errors = [c for c in nearby if c["oom"]]
    if same:
        notes.append("There are reports for this GPU model. Drivers and offload settings can still differ.")
    elif close:
        notes.append("These tests used "+vendor(gpu)+" GPUs within 25% of your VRAM capacity.")
    else:
        notes.append("Based on other "+vendor(gpu)+" cards. GPU features, drivers and offloading can differ.")
    if not fmt:
        notes.append("Precision is unspecified. Smaller quantized variants can use much less memory.")
    if not width:
        notes.append("Resolution varies. Check the test settings before choosing a preset.")
    if request.get("complex"):
        notes.append("Only the model family was assessed. Extra nodes or linked settings need review.")
    if peaks:
        notes.insert(0, f"Highest comparable peak {max(peaks):.1f} GiB · your capacity {vram:g} GiB. Peaks are observations, not minimums.")
    if errors:
        notes.append("A comparable test ran out of GPU memory.")
    if not completed:
        return result("Memory risk" if same else "Not enough data", "warn" if same else "neutral",
                      "Only out-of-memory reports matched. Try a smaller model or reduce the output size.", nearby)
    if peaks and min(peaks) > vram * 1.05:
        return result("Likely too large", "warn", "All comparable measured peaks exceed your VRAM. Try a smaller quantization, lower resolution or CPU offload.", nearby)
    ram_peak = max((c["ram"] or 0 for c in completed), default=0)
    if ram_peak:
        notes.append(f"System RAM reached {ram_peak:g} GB in the selected tests.")
    if ram and ram_peak * (10**9 / 2**30) > ram:
        return result("RAM may be tight", "warn", "A similar job used more system memory than installed. Reduce offloading or try a lighter preset.", nearby)
    if errors or (peaks and max(peaks) > vram * .90):
        return result("Close to the limit", "warn", "Try one image at a lower resolution first. Some comparable tests left little room or ran out of memory.", nearby)
    if peaks and free is not None and float(free) < max(peaks):
        notes.append("Current free VRAM is below a recorded peak. Close GPU-heavy apps first.")
    if not peaks and not errors and ram and not request.get("complex") and any(
        c["size"] and c["size"] <= vram * 1.02 and c["row"].get("detail", {}).get("evidence")
        in ("run_log", "test_report") for c in completed if same or close
    ):
        return result("Likely to run", "good", "A similar GPU with no more VRAM completed this model family. Peak usage is unknown. Start with the recorded settings.", nearby)
    if request.get("complex") or not ram or (not peaks and not same):
        return result("Possible, unconfirmed", "neutral", "Related runs finished, but the available information is too limited for a reliable fit estimate.", nearby)
    if not peaks:
        return result("Possible, unconfirmed", "neutral", "This GPU has completed a related test. Its memory peak was not recorded.", nearby)
    return result("Likely to run", "good", "Similar runs fit within your VRAM. Start with the recorded settings in the comparison below.", nearby)
