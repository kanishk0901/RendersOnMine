"""Extract telemetry from Comfy-Org/comfyui-benchmark exports."""

from .match import duration, template
from .workflow import label, revision


def telemetry(data):
    if not isinstance(data, dict):
        raise ValueError("expected a benchmark object")
    device, timing = data.get("device_info"), data.get("benchmark_data")
    if not isinstance(device, dict) or not isinstance(timing, dict):
        raise ValueError("expected device_info and benchmark_data")
    name = device.get("name")
    seconds = duration(timing.get("execution_elapsed_time"))
    info = data.get("nvidia_smi_data_info", {})
    samples = data.get("nvidia_smi_data", [])
    if not isinstance(info, dict) or not isinstance(samples, list):
        raise ValueError("invalid nvidia-smi metadata or samples")
    fields = info.get("nvidia_smi_query_params", "")
    columns = [field.strip() for field in fields.split(",")] if isinstance(fields, str) else []
    values, totals = [], set()
    if columns.count("memory.used") == 1:
        index = columns.index("memory.used")
        for sample in samples:
            if not isinstance(sample, str) or len(sample.strip().splitlines()) != 1:
                raise ValueError("expected one GPU per nvidia-smi sample")
            parts = sample.strip().split(",")
            if len(parts) != len(columns) or not parts[index].strip().isdecimal():
                raise ValueError("invalid memory.used sample (expected integer MiB)")
            values.append(int(parts[index]))
            if columns.count("memory.total") == 1:
                total = parts[columns.index("memory.total")].strip()
                if not total.isdecimal() or int(total) < values[-1] or not int(total):
                    raise ValueError("invalid memory.total sample (expected capacity in MiB)")
                totals.add(int(total))
    if len(totals) > 1:
        raise ValueError("device capacity changed across samples")
    torch = device.get("pytorch_version")
    return {"device": name if label(name) else None, "seconds": seconds,
            "source": "benchmark-" + revision(data),
            "torch": torch if label(torch) else None,
            "vram": f"{next(iter(totals))} MiB" if totals else None,
            "peak_vram": f"{max(values)} MiB" if values else None,
            "samples": len(values), "method": "nvidia-smi sampled device usage",
            "note": "Telemetry only. Workflow identity, freshness and outcome unverified."}


def draft(graph, data):
    """Keep provenance and measurements. Leave user attestations unset."""
    info = telemetry(data)
    run, = template(graph, "runs")
    run.update(source=info["source"], method=info["method"], seconds=info["seconds"],
               peak_vram=info["peak_vram"], synthetic=data.get("synthetic", False))
    run["config"].update(gpu=info["device"], vram=info["vram"], torch=info["torch"])
    return run
