"""Inspect a narrow subset of saved editor graphs. Never import node code."""

import hashlib
import json
import math
from pathlib import Path


def _unique(pairs):
    result = {}
    for key, value in pairs:
        if key in result:
            raise ValueError("duplicate JSON key")
        result[key] = value
    return result


def read_json(path):
    try:
        raw = Path(path).read_text(encoding="utf-8-sig")
    except UnicodeError:
        raise ValueError("expected UTF-8 JSON") from None
    return parse_json(raw)


def parse_json(raw):
    try:
        return json.loads(raw, object_pairs_hook=_unique, parse_constant=_invalid_number,
                          parse_float=_finite)
    except json.JSONDecodeError as exc:
        raise ValueError(f"invalid JSON at line {exc.lineno}, column {exc.colno}") from None
    except (UnicodeError, RecursionError):
        raise ValueError("expected UTF-8 JSON with moderate nesting") from None


def _invalid_number(_):
    raise ValueError("invalid JSON number")


def _finite(text):
    number = float(text)
    if not math.isfinite(number):
        raise ValueError("number outside supported range")
    return number


def revision(graph):
    data = json.dumps(graph, sort_keys=True, separators=(",", ":"), allow_nan=False)
    return hashlib.sha256(data.encode()).hexdigest()


def label(value):
    return isinstance(value, str) and value.strip() and value.isprintable()


def integer(value):
    return type(value) is int and value >= 0


def pair(value):
    if isinstance(value, dict):
        value = [value.get("0"), value.get("1")]
    return (isinstance(value, list) and len(value) == 2
            and all(type(v) in (float, int) and math.isfinite(v) for v in value))


def validate(graph):
    if not isinstance(graph, dict):
        raise ValueError("expected a saved ComfyUI graph object")
    if "nodes" not in graph and any(isinstance(v, dict) and "class_type" in v
                                    for v in graph.values()):
        raise ValueError("API prompt detected. Save an editor workflow instead")
    if graph.get("version") != 0.4:
        raise ValueError("unsupported or missing workflow version (requires 0.4)")
    for key in ("last_node_id", "last_link_id"):
        if not integer(graph.get(key)):
            raise ValueError(f"expected non-negative integer {key}")
    if not isinstance(graph.get("nodes"), list) or not graph["nodes"]:
        raise ValueError("expected a non-empty nodes list")
    if not isinstance(graph.get("links"), list):
        raise ValueError("expected a links list")

    ids = set()
    for i, node in enumerate(graph["nodes"]):
        if not isinstance(node, dict) or not integer(node.get("id")) or not label(node.get("type")):
            raise ValueError(f"nodes[{i}] requires an integer id and type")
        if node["id"] in ids:
            raise ValueError(f"duplicate node id at nodes[{i}]")
        ids.add(node["id"])
        for key, check in (("pos", pair), ("size", pair), ("order", integer), ("mode", integer),
                           ("flags", dict_check), ("properties", dict_check)):
            if not check(node.get(key)):
                raise ValueError(f"invalid or missing nodes[{i}].{key}")

    links, destinations = set(), set()
    for i, link in enumerate(graph["links"]):
        if (not isinstance(link, list) or len(link) != 6
                or not all(integer(v) for v in link[:5]) or not label(link[5])
                or link[1] not in ids or link[3] not in ids or link[0] in links):
            raise ValueError(f"invalid, duplicate or dangling links[{i}]")
        dest = (link[3], link[4])
        if dest in destinations:
            raise ValueError(f"multiple connections to one input at links[{i}]")
        destinations.add(dest)
        links.add(link[0])


def dict_check(value):
    return isinstance(value, dict)


LOADERS = {"CheckpointLoaderSimple", "VAELoader", "LoraLoader", "UNETLoader", "CLIPLoader"}
OTHER = {"CLIPTextEncode", "VAEDecode", "VAEEncode", "SaveImage", "PreviewImage",
         "EmptyLatentImage", "KSampler"}


def inspect(graph):
    validate(graph)
    models, types, settings, issues = {}, {}, {}, []
    connections = {(dest, slot): link for link, _, _, dest, slot, _ in graph["links"]}
    for node in graph["nodes"]:
        kind, key = node["type"], node["id"]
        types.setdefault(kind, []).append(key)
        widgets = node.get("widgets_values", [])
        if kind not in LOADERS | OTHER:
            issues.append(f"#{key} unresolved node {kind}")
            continue
        if node["mode"] != 0:
            issues.append(f"#{key} inactive or bypassed")
        if not isinstance(widgets, list):
            issues.append(f"#{key} unsupported widget layout")
            continue
        inputs = node.get("inputs", [])
        if not isinstance(inputs, list) or any(not isinstance(v, dict) or "widget" in v
                                               for v in inputs):
            issues.append(f"#{key} settings may be linked")
        elif any(item.get("link") != connections.get((key, index))
                 for index, item in enumerate(inputs)):
            issues.append(f"#{key} inconsistent input link")
        if kind in LOADERS:
            if not widgets or not label(widgets[0]):
                issues.append(f"#{key} missing model reference")
                continue
            models.setdefault(widgets[0], []).append(key)
            if kind == "UNETLoader" and len(widgets) > 1 and label(widgets[1]):
                settings[f"{key}.weight_dtype"] = widgets[1]
        elif kind == "EmptyLatentImage":
            if len(widgets) != 3 or not all(integer(v) and v > 0 for v in widgets):
                issues.append(f"#{key} unresolved width, height or batch")
                continue
            for field, value in zip(("width", "height", "batch"), widgets):
                settings[f"{key}.{field}"] = value
        elif kind == "KSampler":
            if (len(widgets) != 7 or not integer(widgets[2]) or widgets[2] == 0
                    or not label(widgets[4]) or not label(widgets[5])):
                issues.append(f"#{key} unsupported sampler settings")
                continue
            settings[f"{key}.steps"] = widgets[2]
            settings[f"{key}.sampler"] = widgets[4]
            settings[f"{key}.scheduler"] = widgets[5]
    if not models or "EmptyLatentImage" not in types or "KSampler" not in types:
        issues.append("comparison requires a model, EmptyLatentImage and KSampler")
    else:
        for node_id in types["KSampler"]:
            if any((node_id, slot) not in connections for slot in range(4)):
                issues.append(f"#{node_id} incomplete sampler connections")
    return {"workflow_sha256": revision(graph), "nodes": types, "models": models,
            "settings": settings, "unresolved": issues}
