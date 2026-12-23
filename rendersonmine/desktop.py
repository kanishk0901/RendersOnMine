"""Local desktop frontend. All inputs stay in memory until an explicit save."""

import json
import tkinter as tk
from pathlib import Path
from tkinter import filedialog, messagebox, ttk
from tkinter.scrolledtext import ScrolledText

from . import __version__
from .benchmark import draft
from .catalog import catalog, search
from .match import FIELDS, card, compare, digest, normalize, template
from .workflow import inspect, read_json

NAVY, INK, MUTED = "#282a25", "#24251e", "#63645b"
TEAL, BG, WHITE = "#bf431a", "#f7f6f2", "#ffffff"
FONT = "Segoe UI"
FIXTURES = Path(__file__).resolve().parent / "fixtures"
if not FIXTURES.is_dir():
    FIXTURES = Path(__file__).resolve().parent.parent / "tests" / "fixtures"
LABELS = ("GPU model", "VRAM", "System RAM", "Backend", "Precision",
          "Quantization", "Offload", "ComfyUI revision", "PyTorch version")
HINTS = {
    "Unknown": "Some evidence is missing. Review the details below.",
    "Similar only": "Settings differ. Check the recorded differences before adapting this workflow.",
    "Mixed evidence": "Matching runs disagree. Review both successes and failures.",
    "Observed success": "Matching fresh runs completed. Peaks are observations, not minimum requirements.",
    "Observed failure": "Check the cause below. A failure alone does not establish a VRAM limit.",
}


def text(parent, value, size=10, color=INK, bold=False, **kwargs):
    return tk.Label(parent, text=value, bg=parent["bg"], fg=color, anchor="w",
                    font=(FONT, size, "bold" if bold else "normal"), **kwargs)


def button(parent, value, action, primary=False):
    return tk.Button(parent, text=value, command=action, relief="flat", bd=0, cursor="hand2",
                     font=(FONT, 10, "bold"), bg=TEAL if primary else "#eeeae1",
                     activebackground="#f6d0b6", fg=WHITE if primary else INK, padx=13, pady=7)


def choose(title):
    return filedialog.askopenfilename(title=title, filetypes=[("JSON", "*.json")])


def save(data, name):
    path = filedialog.asksaveasfilename(initialfile=name, defaultextension=".json",
                                        filetypes=[("JSON", "*.json")], confirmoverwrite=False)
    if path:
        try:
            with open(path, "x", encoding="utf-8") as f:
                json.dump(data, f, indent=2, allow_nan=False)
                f.write("\n")
        except FileExistsError:
            messagebox.showerror("Choose a new file", "That file already exists. Choose an unused name.")


def header(root, title, subtitle):
    bar = tk.Frame(root, bg=NAVY, padx=22, pady=13)
    bar.pack(fill="x")
    text(bar, title, 16, WHITE, True).pack(side="left")
    text(bar, subtitle, 10, "#ffc09d").pack(side="left", padx=18)
    return bar


def open_catalog(root):
    rows = list(catalog())
    win = tk.Toplevel(root, bg=BG)
    win.title("Public benchmarks  •  RendersOnMine")
    win.geometry("1040x640")
    header(win, "Benchmark library", "REFERENCE ONLY    /    Exact comparison uses your reviewed runs only")
    bar = tk.Frame(win, bg=BG)
    bar.pack(fill="x", padx=18, pady=14)
    text(bar, "Filter", bold=True).pack(side="left")
    query = tk.StringVar()
    entry = ttk.Entry(bar, textvariable=query, font=(FONT, 11))
    entry.pack(side="left", fill="x", expand=True, padx=12)
    entry.focus_set()
    count = text(bar, "", color=TEAL, bold=True)
    count.pack(side="right")
    info = text(win, "Select a row for source details. Search by GPU, workload or error type.",
                wraplength=950, justify="left", height=4)
    info.pack(side="bottom", fill="x", padx=18, pady=10)
    body = tk.Frame(win, bg=WHITE)
    body.pack(fill="both", expand=True, padx=18)
    columns = ("gpu", "model", "status", "seconds", "peak", "source")
    table = ttk.Treeview(body, columns=columns, show="headings", selectmode="browse")
    for col, name, width in zip(columns, ("GPU", "Workload", "Result", "Time (s)", "Peak", "Source"),
                                (211, 170, 140, 82, 104, 150)):
        table.heading(col, text=name, anchor="w")
        table.column(col, width=width, minwidth=55)
    scroll = ttk.Scrollbar(body, command=table.yview)
    scroll.pack(side="right", fill="y")
    table.configure(yscrollcommand=scroll.set)
    table.pack(fill="both", expand=True)
    table.tag_configure("odd", background="#faf9f4")
    visible = []

    def redraw(*_):
        table.delete(*table.get_children())
        visible[:] = search(rows, query.get())
        count.config(text=f"{len(visible):,} of {len(rows):,} records")
        info.config(text="Select a row for measurement details. See README for licenses and sources.")
        for i, r in enumerate(visible):
            values = [r[c] if r[c] is not None else "—" for c in columns]
            if r["seconds"] is not None:
                values[3] = f"{r['seconds']:.3f}"
            table.insert("", "end", iid=str(i), values=values, tags=("odd" if i % 2 else "even",))

    def detail(_):
        selected = table.selection()
        if selected:
            row = visible[int(selected[0])]
            info.config(text=f"{row['source']}   /   {row['gpu']}   /   {row['model']}   /   "
                             f"{row['status']}\n{row['context']}")

    table.bind("<<TreeviewSelect>>", detail)
    query.trace_add("write", redraw)
    redraw()


class Desktop:
    def __init__(self, root):
        self.root = root
        self.graph, self.runs, self.ids = None, [], {}
        self.result = None
        self.demo = False
        root.title(f"RendersOnMine Advanced {__version__}")
        root.geometry("1120x755")
        root.minsize(980, 670)
        root.configure(bg=BG)
        root.report_callback_exception = self.error
        style = ttk.Style()
        style.configure("Treeview", rowheight=27, font=(FONT, 10))
        style.configure("Treeview.Heading", font=(FONT, 10, "bold"))
        bar = header(root, "RendersOnMine", "COMFYUI    /    OFFLINE")
        button(bar, "Open workflow", self.open_graph, True).pack(side="right")
        button(bar, "Try demo", self.example).pack(side="right", padx=10)
        button(bar, "Benchmark library", lambda: open_catalog(root)).pack(side="right")
        footer = tk.Frame(root, bg=BG)
        footer.pack(side="bottom", fill="x", padx=20, pady=(0, 13))
        text(footer, "Read-only inspection   /   No node execution or network access", 9, MUTED).pack(side="left")
        button(footer, "Preview sharing card", self.preview).pack(side="right")
        button(footer, "Save runs", self.save_runs).pack(side="right", padx=10)
        left = tk.Frame(root, bg=WHITE, padx=18, pady=14)
        left.pack(side="left", fill="y", padx=(18, 0), pady=16)
        text(left, "Target machine", 14, bold=True).pack(fill="x")
        text(left, "Use MiB, GiB, MB or GB for memory.", 9, MUTED).pack(fill="x", pady=(1, 8))
        fields = tk.Frame(left, bg=WHITE)
        fields.pack(fill="x")
        self.inputs = {}
        for index, (key, label) in enumerate(zip(FIELDS, LABELS)):
            row, col = divmod(index + 1, 2)
            if not index:
                col = 0
            span = 1 if index else 2
            text(fields, label, 9, MUTED, True).grid(row=row*2, column=col, sticky="w", pady=(7, 3))
            var = tk.StringVar()
            entry = ttk.Entry(fields, width=17, textvariable=var, font=(FONT, 10))
            entry.grid(row=row*2+1, column=col, columnspan=span, sticky="ew", padx=(0, 7), ipady=3)
            self.inputs[key] = var
            var.trace_add("write", self.refresh)
        self.hash_button = button(left, "Model hashes", self.edit_hashes)
        self.hash_button.pack(fill="x", pady=(14, 8))
        row = tk.Frame(left, bg=WHITE)
        row.pack(fill="x")
        button(row, "Load profile", self.load_profile).pack(side="left")
        button(row, "Save profile", self.save_profile).pack(side="right")
        text(left, "Changes update the comparison live.", 9, MUTED).pack(fill="x", pady=9)
        right = tk.Frame(root, bg=BG)
        right.pack(fill="both", expand=True, padx=18, pady=16)
        box = tk.Frame(right, bg=NAVY, padx=18, pady=12)
        box.pack(fill="x")
        self.filename = text(box, "NO WORKFLOW", 10, "#ffc09d", True)
        self.filename.pack(fill="x")
        self.verdict = text(box, "Open a workflow to begin", 19, WHITE, True)
        self.verdict.pack(fill="x", pady=3)
        self.hint = text(box, "Choose a saved ComfyUI 0.4 graph, or try the fictional demo.", 10,
                         "#efefe9", wraplength=545, justify="left")
        self.hint.pack(fill="x")
        actions = tk.Frame(right, bg=BG)
        actions.pack(fill="x", pady=12)
        button(actions, "Add run files", self.add_runs, True).pack(side="left")
        button(actions, "Record run", lambda: self.record(False)).pack(side="left", padx=8)
        button(actions, "Import benchmark", lambda: self.record(True)).pack(side="left")
        button(actions, "Clear runs", self.clear).pack(side="right")
        self.output = ScrolledText(right, bg=WHITE, fg=INK, font=(FONT, 10), padx=16, pady=12,
                                   wrap="word", bd=0, width=1, height=1, spacing3=4, relief="flat")
        self.output.pack(fill="both", expand=True)
        self.output.tag_configure("title", font=(FONT, 11, "bold"), foreground=TEAL, spacing1=6)
        self.output.tag_configure("small", foreground=MUTED)
        self.refresh()

    def error(self, kind, exc, tb):
        if issubclass(kind, (ValueError, OSError, OverflowError, RecursionError)):
            messagebox.showerror("Unable to complete action", str(exc))
        else:
            tk.Tk.report_callback_exception(self.root, kind, exc, tb)
            messagebox.showerror("Unexpected error", kind.__name__)

    def require_graph(self):
        if self.graph is None:
            raise ValueError("Open a saved workflow first.")

    def profile(self):
        return {k: v.get().strip() or None for k, v in self.inputs.items()} | {"model_ids": self.ids}

    def set_profile(self, profile):
        normalize(profile)
        ids = profile.get("model_ids") or {}
        if not isinstance(ids, dict):
            raise ValueError("model_ids must be an object")
        self.ids = ids
        for k, var in self.inputs.items():
            var.set(profile.get(k) or "")
        self.refresh()

    def load_profile(self):
        path = choose("Open target profile")
        if path:
            self.set_profile(read_json(path))

    def save_profile(self):
        normalize(self.profile())
        save(self.profile(), "target.json")

    def save_runs(self):
        if not self.runs:
            raise ValueError("No runs to save.")
        save(self.runs, "runs.json")

    def clear(self):
        if self.runs and messagebox.askyesno("Clear runs", "Remove all runs from this session? Save any new records first."):
            self.runs = []
            self.refresh()

    def switch(self, path, demo=False):
        graph = inspect(read_json(path))
        if self.runs and not messagebox.askyesno("Change workflow", "Clear current runs and load another workflow? Save any new records first."):
            return
        self.filename.config(text=("DEMO    /    " if demo else "") + Path(path).name[:70])
        first = self.graph is None
        self.graph, self.runs = graph, []
        if demo or self.demo:
            self.set_profile({})
        elif not first:
            self.ids = {}
        self.demo = demo
        self.refresh()

    def open_graph(self):
        path = choose("Open workflow JSON")
        if path:
            self.switch(path)

    def example(self):
        previous = self.graph
        self.switch(FIXTURES / "cup.json", True)
        if previous is not self.graph:
            self.runs = read_json(FIXTURES / "runs.json")
            self.set_profile(read_json(FIXTURES / "target.json"))

    def merge(self, batch):
        if not isinstance(batch, list):
            raise ValueError("Use a JSON array of run records.")
        combined = self.runs + batch
        compare(self.graph, {}, combined)
        self.runs = list({r["source"]: r for r in combined}.values())
        self.refresh()

    def add_runs(self):
        self.require_graph()
        paths = filedialog.askopenfilenames(title="Add reviewed runs", filetypes=[("JSON", "*.json")])
        batch = []
        for path in paths:
            runs = read_json(path)
            if not isinstance(runs, list):
                raise ValueError("Each run file must contain an array.")
            batch.extend(runs)
        self.merge(batch)

    def form(self, title, hint, fields, commit, action):
        win = tk.Toplevel(self.root, bg=BG)
        win.title(title)
        win.geometry("740x600")
        win.transient(self.root)
        text(win, title, 15, bold=True).pack(fill="x", padx=18, pady=(14, 5))
        text(win, hint, wraplength=655, justify="left").pack(fill="x", padx=18)
        area = tk.Frame(win, bg=WHITE)
        canvas = tk.Canvas(area, bg=WHITE, highlightthickness=0)
        scroll = ttk.Scrollbar(area, command=canvas.yview)
        scroll.pack(side="right", fill="y")
        canvas.configure(yscrollcommand=scroll.set)
        canvas.pack(fill="both", expand=True)
        panel = tk.Frame(canvas, bg=WHITE, padx=12, pady=8)
        panel.columnconfigure(1, weight=1)
        panel_id = canvas.create_window(0, 0, window=panel, anchor="nw")
        panel.bind("<Configure>", lambda _: canvas.configure(scrollregion=canvas.bbox("all")))
        canvas.bind("<Configure>", lambda e: canvas.itemconfig(panel_id, width=e.width))
        win.bind("<MouseWheel>", lambda e: canvas.yview_scroll(-int(e.delta / 120), "units"))
        values = {}
        for i, (key, name, initial, choices) in enumerate(fields):
            text(panel, name, 10, MUTED, True).grid(row=i, column=0, sticky="w", padx=(0, 14))
            var = tk.StringVar(value="" if initial is None else str(initial))
            values[key] = var
            if choices:
                widget = ttk.Combobox(panel, textvariable=var, values=choices, state="readonly")
            else:
                widget = ttk.Entry(panel, textvariable=var, state="readonly" if choices == () else "normal")
            widget.grid(row=i, column=1, sticky="ew", pady=5, ipady=3)
            widget.bind("<FocusIn>", lambda _, w=widget: reveal(w))

        def reveal(widget):
            top = canvas.canvasy(0)
            if widget.winfo_y() < top or widget.winfo_y() + widget.winfo_height() > top + canvas.winfo_height():
                canvas.yview_moveto(max(0, widget.winfo_y() - 12) / panel.winfo_height())

        def apply():
            commit({k: v.get().strip() or None for k, v in values.items()})
            win.destroy()

        button(win, action, apply, True).pack(side="bottom", anchor="e", padx=18, pady=(0, 12))
        area.pack(fill="both", expand=True, padx=18, pady=12)
        win.grab_set()

    def edit_hashes(self):
        self.require_graph()
        fields = template(self.graph, "target")["model_ids"]
        if not fields:
            raise ValueError("No supported model loaders in this graph.")

        def apply(values):
            if set(fields) != set(values) or any(v is not None and not digest(v) for v in values.values()):
                raise ValueError("Enter a lowercase SHA-256 or leave the field blank.")
            self.ids = values
            self.refresh()

        self.form("Model file hashes", "Enter each model file's lowercase SHA-256. "
                  "See the inventory for loader IDs. Leave unknown hashes blank.",
                  [(k, f"Loader #{k}", self.ids.get(k), None) for k in fields], apply, "Apply hashes")

    def record(self, importing):
        self.require_graph()
        if self.demo:
            raise ValueError("Open your own workflow before recording a run.")
        if importing:
            path = choose("Open Comfy-Org benchmark export")
            if not path:
                return
            original = draft(self.graph, read_json(path))
        else:
            original, = template(self.graph, "runs")
            original["config"] = self.profile()

        locked = () if importing else None
        fields = [("source", "Source ID", original.get("source"), locked),
                  ("fresh", "Execution", "Unknown", ("Unknown", "Fresh", "Cached")),
                  ("outcome", "Outcome", None, ("success", "failure")),
                  ("cause", "Failure cause", None, None),
                  ("seconds", "Elapsed seconds", original.get("seconds"), locked),
                  ("peak_vram", "Peak VRAM", original.get("peak_vram"), locked),
                  ("method", "Peak method", original.get("method"), locked)]
        for key, label in zip(FIELDS, LABELS):
            value = original["config"].get(key)
            fields.append((key, label, value, () if importing and value else None))
        ids = template(self.graph, "target")["model_ids"]
        for key in ids:
            fields.append((key, f"SHA-256   #{key}", original["config"]["model_ids"].get(key), None))

        def apply(values):
            run = original.copy()
            for key in ("source", "outcome", "cause", "peak_vram", "method"):
                run[key] = values[key]
            run["fresh"] = {"Unknown": None, "Fresh": True, "Cached": False}[values["fresh"]]
            try:
                run["seconds"] = float(values["seconds"]) if values["seconds"] else None
            except ValueError:
                raise ValueError("Elapsed seconds must be a number.") from None
            run["config"] = {k: values[k] for k in self.inputs}
            run["config"]["model_ids"] = {k: values[k] for k in ids}
            if any(values[k] and not digest(values[k]) for k in ids):
                raise ValueError("Enter lowercase SHA-256 model IDs or leave them blank.")
            self.merge([run])

        self.form("Review benchmark" if importing else "Record a run",
                  "Confirm this graph was used. Check the actual machine and model hashes below. "
                  "Choose Fresh only for an uncached run. Leave unknown settings blank. "
                  "Save runs separately to keep them.", fields, apply, "Confirm and add run")

    def preview(self):
        if not self.result:
            raise ValueError("Open a valid workflow and correct any field errors first.")
        data = card(self.result)
        if messagebox.askyesno("Preview sharing card", json.dumps(data, indent=2) +
                               "\n\nSave these fields locally? Nothing is uploaded."):
            save(data, "card.json")

    def refresh(self, *_):
        out = self.output
        out.config(state="normal")
        out.delete("1.0", "end")
        self.result = None
        self.hash_button.config(text=f"Model hashes   ({sum(bool(v) for v in self.ids.values())} entered)")
        if self.graph is None:
            out.insert("end", "Check your workflow\n", "title")
            out.insert("end", "1.  Open a saved editor graph to list its nodes, models and settings.\n"
                       "2.  Load a profile or enter the hardware and software you plan to use.\n"
                       "3.  Add reviewed runs to compare settings and outcomes.\n\n")
            out.insert("end", "Explore published results\n", "title")
            out.insert("end", "Open the benchmark library to browse public measurements offline. "
                       "Those records stay separate from your workflow comparisons.")
        else:
            try:
                self.result = compare(self.graph, self.profile(), self.runs)
            except (ValueError, OverflowError) as exc:
                self.verdict.config(text="Check target settings")
                self.hint.config(text=str(exc))
            if self.result:
                self.render_result()
            out.insert("end", "Workflow inventory\n", "title")
            for name, ids in self.graph["models"].items():
                out.insert("end", f"Model    {name}    /    nodes {ids}\n")
            for name, ids in self.graph["nodes"].items():
                out.insert("end", f"{name}    {ids}\n", "small")
            for name, val in self.graph["settings"].items():
                out.insert("end", f"#{name}    {val}\n")
            out.insert("end", "SHA-256   " + self.graph["workflow_sha256"], "small")
        out.config(state="disabled")

    def render_result(self):
        result = self.result
        add = self.output.insert
        verdict = result["verdict"]
        prefix = "Simulation   /   " if result["synthetic"] else ""
        self.verdict.config(text=prefix + verdict)
        self.hint.config(text=HINTS[verdict])
        add("end", f"{result['exact_runs']} exact fresh runs    /    {len(self.runs)} records\n", "title")
        for reason in result["blockers"]:
            add("end", reason + "\n")
        if not self.runs:
            add("end", "Add a run file, record a result or import a benchmark.\n", "small")
        for alt in result["lower_peaks"]:
            add("end", "Lower peak observed\n", "title")
            add("end", f"{alt['changes']}   {alt['peak']} vs {alt['baseline_peak']}\n"
                f"{alt['source']} vs {alt['baseline']}   /   {alt['method']}\n")
        for r in result["runs"]:
            add("end", f"{r['group'].upper()}    /    {r['outcome']}    /    {r['source']}\n", "title")
            if r["cause"]:
                add("end", r["cause"] + "\n")
            add("end", f"Time   {r['seconds'] or '—'} s      Peak   {r['peak_vram'] or '—'}   "
                f"{r['method'] or ''}\n", "small")
            for note in r["notes"]:
                add("end", note + "\n")
            for key, (target, actual) in r["differences"].items():
                add("end", f"{key}    Target {target}    /    Run {actual}\n")


def launch():
    root = tk.Tk()
    Desktop(root)
    root.mainloop()
