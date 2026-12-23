"""Entry point for the single-file Windows application."""

import sys
import tkinter as tk

from rendersonmine.desktop import Desktop, launch as advanced
from rendersonmine.studio import launch
from rendersonmine.catalog import catalog, search


def smoke_test():
    root = tk.Tk()
    root.withdraw()
    try:
        app = Desktop(root)
        app.example()
        root.update()
        if not app.result["synthetic"] or app.result["exact_runs"] != 1:
            raise RuntimeError("Demo comparison failed")
        app.inputs["precision"].set("fp32")
        if app.result["verdict"] != "Similar only":
            raise RuntimeError("Live comparison failed")
        rows = list(catalog())
        if len(rows) != 4231 or len(list(search(rows, "5060 wan"))) != 6:
            raise RuntimeError("Bundled benchmark library failed")
    finally:
        root.destroy()


if __name__ == "__main__":
    if sys.argv[1:] == ["--self-test"]:
        smoke_test()
        launch(smoke=True)
    elif sys.argv[1:] == ["--advanced"]:
        advanced()
    else:
        launch()
