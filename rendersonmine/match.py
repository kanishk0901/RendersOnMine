"""Compare reviewed records without extrapolating memory requirements."""

import math
import re
from decimal import Decimal

from .workflow import label, revision

UNITS = {"MiB": 2**20, "GiB": 2**30, "MB": 10**6, "GB": 10**9, "B": 1}
FIELDS = ("gpu", "vram", "ram", "backend", "precision", "quantization",
          "offload", "comfyui", "torch", "model_ids")


def memory(value):
    match = re.fullmatch(r"([0-9]{1,12}(?:\.[0-9]{1,6})?)\s*(MiB|GiB|MB|GB|B)", str(value))
    if not match or not Decimal(match[1]):
        raise ValueError("expected positive memory with units, e.g. 8 GiB")
    return Decimal(match[1]) * UNITS[match[2]]


def known(value):
    return bool(label(value) and value.strip().lower() not in {"unknown", "?", "n/a", "auto"})


def digest(value):
    return isinstance(value, str) and re.fullmatch("[0-9a-f]{64}", value) is not None


def normalize(config):
    if not isinstance(config, dict):
        raise ValueError("expected a configuration object")
    if set(config).difference(FIELDS):
        raise ValueError("unsupported configuration field. Check --template target")
    result = {}
    for key in FIELDS:
        value = config.get(key)
        if key == "model_ids":
            if value and isinstance(value, dict) and all(digest(v) for v in value.values()):
                result[key] = value
        elif value is not None and not isinstance(value, str):
            raise ValueError(f"expected text for {key}")
        elif known(value):
            result[key] = memory(value) if key in ("ram", "vram") else value
    return result


def template(graph, kind):
    config = dict.fromkeys(FIELDS)
    config["model_ids"] = {str(i): None for ids in graph["models"].values() for i in ids}
    if kind == "target":
        return config
    return [{"source": None, "synthetic": False, "workflow_sha256": graph["workflow_sha256"],
             "settings": graph["settings"], "config": config, "fresh": None,
             "outcome": None, "cause": None, "seconds": None, "peak_vram": None,
             "method": None}]


def duration(value):
    if value is not None and (type(value) not in (int, float) or value <= 0
                              or not math.isfinite(value)):
        raise ValueError("expected positive elapsed seconds")
    return value


def compare(graph, target, runs):
    if not isinstance(runs, list):
        raise ValueError("expected a JSON list of runs")
    wanted = normalize(target)
    missing = [k for k in FIELDS if k not in wanted]
    node_ids = {str(i) for ids in graph["models"].values() for i in ids}
    if "model_ids" in wanted and set(wanted["model_ids"]) != node_ids:
        missing.append("model_ids for each loader node")
    blockers = graph["unresolved"].copy()
    if missing:
        blockers.append("target missing " + ", ".join(missing))

    seen, rows, outcomes = {}, [], []
    synthetic = None
    for i, run in enumerate(runs):
        if not isinstance(run, dict) or not known(run.get("source")):
            raise ValueError(f"runs[{i}] needs a unique source")
        source = run["source"]
        if source in seen:
            if revision(seen[source]) != revision(run):
                raise ValueError(f"runs[{i}] conflicts with an earlier source")
            continue
        seen[source] = run
        demo = run.get("synthetic", False)
        if type(demo) is not bool or (synthetic is not None and demo != synthetic):
            raise ValueError("keep synthetic runs separate from measured runs")
        synthetic = demo
        config = run.get("config", {})
        actual = normalize(config)
        outcome = run.get("outcome")
        if outcome not in ("success", "failure"):
            raise ValueError(f"runs[{i}] needs outcome success or failure")
        cause = run.get("cause")
        if outcome == "failure" and not known(cause):
            raise ValueError(f"runs[{i}] needs a recorded failure cause")
        if outcome == "success" and cause:
            raise ValueError(f"runs[{i}] success cannot have a failure cause")
        fresh = run.get("fresh")
        if type(fresh) is not bool:
            fresh = None
        notes = []
        if fresh is not True:
            notes.append("cached or freshness unknown")
        if not digest(run.get("workflow_sha256")):
            notes.append("missing workflow revision")
        settings = run.get("settings")
        if not isinstance(settings, dict) or not settings or any(
                type(v) not in (int, str) or (type(v) is str and not known(v))
                for v in settings.values()):
            notes.append("missing workflow settings")
        elif run.get("workflow_sha256") == graph["workflow_sha256"] and settings != graph["settings"]:
            notes.append("settings conflict with workflow revision")
        absent = [k for k in FIELDS if k not in actual]
        if absent:
            notes.append("run missing " + ", ".join(absent))
        peak = run.get("peak_vram")
        method = run.get("method")
        if peak is not None:
            if memory(peak) > actual.get("vram", Decimal("Infinity")):
                raise ValueError(f"runs[{i}] peak exceeds device capacity")
        differences = {k: [target[k], config[k]] for k in FIELDS
                       if k in wanted and k in actual and wanted[k] != actual[k]}
        for key in ("workflow_sha256", "settings"):
            if run.get(key) != graph[key]:
                differences[key] = [graph[key], run.get(key)]
        if blockers or notes:
            group = "excluded"
        elif differences:
            group = "similar"
        else:
            group = "exact"
            outcomes.append(outcome)
        rows.append({"source": source, "group": group, "outcome": outcome, "fresh": fresh,
                     "cause": cause if outcome == "failure" else None,
                     "seconds": duration(run.get("seconds")),
                     "peak_vram": peak if known(method) and fresh is True else None,
                     "method": method if known(method) else None,
                     "differences": differences, "notes": notes})

    if len(set(outcomes)) > 1:
        verdict = "Mixed evidence"
    elif outcomes:
        verdict = "Observed " + outcomes[0]
    elif any(row["group"] == "similar" for row in rows):
        verdict = "Similar only"
    else:
        verdict = "Unknown"
    return {"verdict": verdict, "synthetic": bool(synthetic), "exact_runs": len(outcomes),
            "blockers": blockers, "runs": rows, "lower_peaks": lower_peaks(rows)}


def lower_peaks(rows):
    """Compare like-for-like successful observations, never predict a savings."""
    baselines, variants = {}, {}
    for row in rows:
        if row["group"] == "exact" and row["outcome"] == "success" and row["peak_vram"]:
            baselines.setdefault(row["method"], []).append(row)
        elif row["group"] == "similar" and set(row["differences"]) <= {
                "offload", "precision", "quantization"}:
            key = tuple(sorted((k, v[1]) for k, v in row["differences"].items()))
            variants.setdefault(key, []).append(row)
    suggestions = []
    for changes, group in variants.items():
        if any(r["outcome"] == "failure" for r in group):
            continue
        for method, refs in baselines.items():
            samples = [r for r in group if r["method"] == method and r["peak_vram"]]
            if not samples:
                continue
            baseline = min(refs, key=lambda r: memory(r["peak_vram"]))
            candidate = max(samples, key=lambda r: memory(r["peak_vram"]))
            if memory(candidate["peak_vram"]) < memory(baseline["peak_vram"]):
                suggestions.append({"changes": dict(changes), "method": method,
                                    "source": candidate["source"], "peak": candidate["peak_vram"],
                                    "baseline": baseline["source"], "baseline_peak": baseline["peak_vram"],
                                    "samples": len(samples)})
    return suggestions


def card(result):
    # Only fixed labels and counts are public. Never copy input strings.
    return {key: result[key] for key in ("verdict", "synthetic", "exact_runs")} | {
        "successes": sum(r["group"] == "exact" and r["outcome"] == "success"
                         for r in result["runs"])}
