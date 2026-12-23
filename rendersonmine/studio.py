"""Local HTML desktop. The bridge has no general file access or URL handlers."""
import os
import subprocess
import sys
from functools import lru_cache
from pathlib import Path

from . import __version__
from .fit import MODELS, estimate, library, workflow_request
from .hardware import detect
from .catalog import search_text
from .workflow import parse_json

ASSETS = Path(__file__).parent / "ui"
PAGE = 25


def document():
    html = (ASSETS / "index.html").read_text(encoding="utf8")
    for name in ("style.css", "app.js", "device.svg"):
        html = html.replace("{{"+name+"}}", (ASSETS / name).read_text(encoding="utf8"))
    return html.replace("{{version}}", __version__)


@lru_cache(maxsize=1)
def index():
    return tuple(map(search_text, library()))


class Bridge:
    def info(self):
        return dict(count=len(library()), models=MODELS, version=__version__)

    def system(self):
        return detect()

    def check(self, payload):
        try:
            data = parse_json(payload)
            req = workflow_request(data["raw"]) if "raw" in data else data["request"]
            return dict(request=req, result=estimate(req, data["profile"]))
        except (TypeError, ValueError, OverflowError, KeyError, RecursionError, AttributeError) as exc:
            return dict(error=str(exc)[:200] or "Invalid workflow or settings.")

    def search(self, query, category, omit_repeats, page):
        terms = str(query)[:150].casefold().split()
        def wanted(row):
            d = row.get("detail", {})
            if omit_repeats and d.get("series") == "stress_repeat":
                return False
            if category == "memory":
                return bool(row["peak"])
            if category == "fail":
                return row["status"] not in ("ok", "reported", "summary", "quality_warning")
            if category == "community":
                return d.get("evidence") in ("forum_report", "issue_report")
            if category == "new":
                return bool(d)
            return True
        matches = [row for row, text in zip(library(), index())
                   if wanted(row) and all(t in text for t in terms)]
        start = max(0, int(page))*PAGE
        return dict(rows=matches[start:start+PAGE], total=len(matches), size=PAGE)

    def advanced(self):
        command = [sys.executable]
        if not getattr(sys, "frozen", False):
            command += ["-m", "rendersonmine"]
        subprocess.Popen(command+["--advanced"], creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
        return True


def launch(smoke=False):
    import webview
    webview.settings["ALLOW_FILE_URLS"] = False
    window = webview.create_window("RendersOnMine", html=document(), js_api=Bridge(),
                                   width=1150, height=800, min_size=(700, 550),
                                   text_select=True, background_color="#F7F6F2", focus=not smoke,
                                   x=-10000 if smoke else None, y=-10000 if smoke else None)
    passed = []
    def verify():
        import time
        try:
            if not window.events.loaded.wait(50):
                return
            for _ in range(150):
                if window.evaluate_js("document.body.dataset.ready === 'yes'"):
                    break
                time.sleep(.1)
            else:
                return
            window.evaluate_js("document.querySelector('[data-model]').click()")
            for _ in range(100):
                if window.evaluate_js("!!document.querySelector('#resultTitle')"):
                    passed.append(True)
                    break
                time.sleep(.1)
        finally:
            window.destroy()
    webview.start(verify if smoke else None, gui="edgechromium" if os.name == "nt" else None,
                  private_mode=True, icon=str(ASSETS / "brand.ico") if os.name == "nt" else None)
    if smoke and not passed:
        raise RuntimeError("Desktop bridge self-test failed")
