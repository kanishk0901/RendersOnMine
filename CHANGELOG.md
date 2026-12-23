# RendersOnMine release notes

## 0.2.0 · Local compatibility checks

- Drop a saved ComfyUI 0.4 workflow or pick one of 15 model families for a hardware estimate.
- Detect GPU, dedicated VRAM, CPU, RAM and fixed-drive storage on Windows. Try another configuration without changing system settings.
- Inspect related runs even if your exact GPU is missing. Expand the result for the memory measurements, scope and limitations.
- Search 4,231 benchmark records across 43 GPU labels, including 1,116 additions. Filter by evidence and exclude repeated stress batches.
- Use the new desktop with keyboard controls, motion preferences and a separate Advanced editor for reviewed evidence.
- Run `--system` or `--check` in the Python CLI.

The Windows x64 executable requires the WebView2 Runtime and is unsigned.
The estimates cannot guarantee model, runtime or custom-node compatibility.
Source and third-party terms are documented in the README and notices.

## 0.1.0 · Initial release

Offline workflow inspection, reviewed run comparison, telemetry drafts and 3,115 public benchmark records.
