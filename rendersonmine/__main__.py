"""Command-line entry point."""

import argparse
import json
import sys
from pathlib import Path

from . import __version__
from .benchmark import draft, telemetry
from .catalog import catalog, search
from .match import FIELDS, card, compare, template
from .workflow import inspect, read_json


def render(report):
    graph = report["inventory"]
    result = report["comparison"]
    print("RendersOnMine  |  ComfyUI 0.4")
    print("Workflow SHA-256", graph["workflow_sha256"])
    for heading, group in (("Nodes", "nodes"), ("Models", "models")):
        print(heading)
        for name, ids in graph[group].items():
            print(f"  {name}  {', '.join('#' + str(i) for i in ids)}")
    print("Settings")
    for name, value in graph["settings"].items():
        print(f"  #{name} = {value}")
    if report["target"]:
        print("Target")
        for key in FIELDS:
            if key in report["target"]:
                print(f"  {key} = {report['target'][key]}")
    for data in report["benchmarks"]:
        print("\nBenchmark  | ", data["device"] or "unknown device")
        print("  Source:", data["source"])
        print("  Capacity:", data["vram"] or "unknown", " | PyTorch:", data["torch"] or "unknown")
        print(f"  Time: {data['seconds'] or 'unknown'} s")
        print(f"  Sampled peak: {data['peak_vram'] or 'unknown'} ({data['samples']} samples)")
        print(" ", data["note"])
    prefix = "SIMULATION  |  " if result["synthetic"] else ""
    print(f"\n{prefix}{result['verdict']}  |  {result['exact_runs']} exact fresh run(s)")
    for reason in result["blockers"]:
        print("  -", reason)
    if not result["runs"]:
        print("  No reviewed runs supplied. Use --target and --runs to compare.")
    for row in result["runs"]:
        cause = f" ({row['cause']})" if row["cause"] else ""
        print(f"  [{row['group']}] {row['source']}  {row['outcome']}{cause}")
        if row["seconds"]:
            print(f"    Elapsed: {row['seconds']} s")
        if row["peak_vram"]:
            print(f"    Peak: {row['peak_vram']} ({row['method']})")
        for note in row["notes"]:
            print("   ", note)
        for field, (wanted, actual) in row["differences"].items():
            print(f"    {field}: target {wanted}, run {actual}")
    for alt in result["lower_peaks"]:
        print(f"  Lower measured peak: {alt['changes']}  {alt['peak']} ({alt['source']}) "
              f"vs {alt['baseline_peak']} ({alt['baseline']}) using {alt['method']}")
    if result["runs"]:
        print("  Run outcomes apply only to their recorded setups. Peaks are not minimum VRAM.")


def load(path, role):
    try:
        return read_json(path)
    except OSError as exc:
        raise ValueError(f"cannot read {role}: {exc.strerror}") from None
    except ValueError as exc:
        raise ValueError(f"{role}: {exc}") from None


def read_runs(paths):
    runs = []
    for i, path in enumerate(paths):
        batch = load(path, f"run file {i + 1}")
        if not isinstance(batch, list):
            raise ValueError(f"run file {i + 1} must be a JSON array")
        runs.extend(batch)
    return runs


def library(folder, target, runs):
    """Only use records for each candidate's exact revision in a directory scan."""
    results = []
    for path in sorted(folder.glob("*.json")):
        if not path.is_file() or path.is_symlink():
            continue
        try:
            graph = inspect(load(path, "workflow"))
            matches = [r for r in runs if isinstance(r, dict)
                       and r.get("workflow_sha256") == graph["workflow_sha256"]]
            result = compare(graph, target, matches)
            results.append({"file": path.name, **card(result), "blockers": result["blockers"]})
        except (ValueError, OverflowError, RecursionError) as exc:
            results.append({"file": path.name, "error": str(exc)})
    if not results:
        raise ValueError("no workflow JSON files in this folder")
    return sorted(results, key=lambda r: r.get("verdict") != "Observed success")


def main():
    # Redirected command output on Windows otherwise defaults to a legacy code page.
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")
    parser = argparse.ArgumentParser(description="Inspect a saved ComfyUI 0.4 graph offline.")
    parser.add_argument("--version", action="version", version=f"RendersOnMine {__version__}")
    parser.add_argument("workflow", nargs="?", type=Path, help="editor workflow JSON or local workflow folder")
    parser.add_argument("--catalog", nargs="?", const="", metavar="QUERY",
                        help="browse bundled public benchmarks, e.g. --catalog \"5060 wan\"")
    parser.add_argument("--desktop", action="store_true", help="open the offline desktop app")
    parser.add_argument("--advanced", action="store_true", help="open the detailed evidence editor")
    parser.add_argument("--system", action="store_true", help="show local hardware as JSON")
    parser.add_argument("--check", metavar="MODEL", nargs="?", const="", help="estimate fit for a model or workflow")
    parser.add_argument("--target", help="hardware and runtime configuration JSON")
    parser.add_argument("--runs", action="append", default=[], help="reviewed JSON array (repeatable)")
    parser.add_argument("--benchmark", action="append", default=[],
                        help="raw ComfyUI benchmark JSON (repeatable, telemetry only)")
    output = parser.add_mutually_exclusive_group()
    output.add_argument("--json", action="store_true", help="print full local report as JSON")
    output.add_argument("--card", action="store_true", help="preview counts and verdict only as JSON")
    output.add_argument("--template", choices=("target", "runs"),
                        help="print a blank JSON form for this workflow")
    args = parser.parse_args()
    try:
        if args.system or args.check is not None:
            from .hardware import detect
            from .fit import estimate, workflow_request, family, MODELS
            if any((args.desktop, args.advanced, args.catalog is not None, args.target,
                    args.runs, args.benchmark, args.card, args.template)):
                parser.error("use --system or --check separately")
            if args.system and (args.check is not None or args.workflow):
                parser.error("use --system by itself")
            system = detect()
            if args.system:
                print(json.dumps(system, indent=2))
                return
            if args.workflow and args.check:
                parser.error("choose a workflow or a model")
            if args.workflow:
                request = workflow_request(args.workflow.read_text(encoding="utf-8-sig"))
            elif args.check:
                request = dict(model=family(args.check) or args.check)
            else:
                parser.error("provide a workflow before --check or a model after it: "+", ".join(MODELS))
            gpu = next(iter(system["gpus"]), {})
            report = estimate(request, dict(gpu, ram=system["ram"]))
            if args.json:
                print(json.dumps(report, indent=2))
            else:
                print("Estimate:", report["title"], "|", gpu.get("name", "GPU unknown"))
                print(report["reason"], *report["notes"], sep="\n")
            return
        if args.desktop or args.advanced:
            if any((args.workflow, args.target, args.runs, args.benchmark, args.template,
                    args.json, args.card, args.catalog is not None, args.desktop and args.advanced)):
                parser.error("use --desktop or --advanced by itself")
            if args.advanced:
                from .desktop import launch
            else:
                from .studio import launch
                try:
                    import webview
                except ImportError:
                    parser.error("install the desktop extra with pip install 'rendersonmine[desktop]'")
            launch()
            return
        if args.catalog is not None:
            if args.workflow or args.target or args.runs or args.benchmark or args.template or args.card:
                parser.error("catalog accepts only a query and --json")
            rows = list(search(catalog(), args.catalog))
            if args.json:
                print(json.dumps(rows, indent=2))
            else:
                print(f"{len(rows)} public records | Reference only | See README for sources")
                for row in rows:
                    seconds = f"{row['seconds']:.3f} s" if row["seconds"] else "time unknown"
                    print(f"{row['source']} | {row['gpu']} | {row['model']} | {row['status']} | "
                          f"{seconds} | {row['peak'] or 'peak unknown'} | {row['context']}")
            return
        if args.workflow is None:
            parser.error("provide a workflow, --desktop or --catalog")
        if args.workflow.is_dir():
            if args.template or args.card or args.benchmark:
                parser.error("a directory accepts --target, --runs and --json")
            target = load(args.target, "target") if args.target else {}
            rows = library(args.workflow, target, read_runs(args.runs))
            if args.json:
                print(json.dumps(rows, indent=2))
            else:
                for row in rows:
                    if "error" in row:
                        print(f"{row['file']} | Skipped: {row['error']}")
                    else:
                        flag = "SIMULATION | " if row["synthetic"] else ""
                        print(f"{row['file']} | {flag}{row['verdict']} | {row['exact_runs']} exact")
            return
        graph = inspect(load(args.workflow, "workflow"))
        if args.template:
            if args.target or args.runs or (args.benchmark and args.template != "runs"):
                parser.error("only --template runs accepts --benchmark")
            form = template(graph, args.template)
            if args.benchmark:
                form = [draft(graph, load(p, "benchmark")) for p in args.benchmark]
            print(json.dumps(form, indent=2))
            return
        target = load(args.target, "target") if args.target else {}
        runs = read_runs(args.runs)
        result = compare(graph, target, runs)
        report = {"inventory": graph, "target": target, "comparison": result,
                  "benchmarks": [telemetry(load(p, "benchmark")) for p in args.benchmark]}
    except (ValueError, OverflowError, RecursionError, OSError) as exc:
        parser.error(str(exc))
    if args.json or args.card:
        print(json.dumps(card(result) if args.card else report, indent=2, allow_nan=False))
    else:
        render(report)


if __name__ == "__main__":
    main()
