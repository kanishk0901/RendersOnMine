# RendersOnMine — ComfyUI workflow and GPU comparison

Before downloading a checkpoint, inspect the saved workflow to see which models and nodes it references. Compare your GPU, VRAM and runtime settings with a recorded run. If the evidence is incomplete, RendersOnMine shows what is missing. Everything runs locally.

**Platform** — The standalone app is built for Windows x64. Testing so far covers Windows x64 only.

[Download for Windows](https://github.com/kanishk0901/RendersOnMine/releases/latest) | [Report a problem](https://github.com/kanishk0901/RendersOnMine/issues/new)

![RendersOnMine demo showing a Simulation / Similar only result with fp32 settings](RendersOnMine-demo.png)

The desktop app and CLI work offline. They never execute nodes, fetch models,
detect hardware or upload data. Use Python 3.12 or later with Tk for the desktop.
The CLI needs only the Python standard library.

## Download v0.1.0

Choose an asset on the [GitHub release page](https://github.com/kanishk0901/RendersOnMine/releases/tag/v0.1.0).

- **Windows x64** — Open `RendersOnMine-0.1.0-windows-x64.exe` to start the desktop app.
  The standalone executable includes Python and Tk. It is unsigned.
- **Python 3.12 or newer** — Download the wheel. From the download folder run
  `python -m pip install ./rendersonmine-0.1.0-py3-none-any.whl`.
  Try `rendersonmine --catalog "5060 wan"` or `rendersonmine --desktop`.
  The desktop command requires Tk.
- **Source** — Extract `RendersOnMine-0.1.0-source.zip` to run the examples below.
  Compare each download's SHA-256 against `SHA256SUMS.txt` using
  `Get-FileHash -Algorithm SHA256 -LiteralPath 'filename'` in PowerShell.

Comparison supports saved ComfyUI 0.4 image graphs. The public library
provides reference measurements. Exact matches require reviewed run files.

## Open the desktop app from source

On Windows, double-click **RendersOnMine.cmd** in the extracted folder.
Alternatively run `python -m rendersonmine --desktop` from this directory.

- **Try demo** loads a fictional workflow. Change precision from fp16 to fp32
  to see why the recorded runs move to Similar only.
- **Benchmark library** searches 3,115 public records offline. Try
  `5060 wan`, `3050 OutOfMemoryError`, `B50 zimage` or `Radeon 780M`.
  Select a result for timing scope and source. The library works without a workflow.
- **Open workflow** lists dependencies. Enter a machine profile and model
  hashes. **Add run files** opens reviewed arrays. **Record run** starts
  with the target values, which you must check against the actual run.
  **Import benchmark** starts with telemetry from a Comfy-Org extension
  export. Confirm the graph, outcome and cache state before adding a run.
- Save profiles and runs before closing or switching workflows. The app
  keeps them in memory and only saves to new files. **Preview sharing card**
  shows the exact public fields before writing a local copy.

## Try it in PowerShell

From this folder, set `$python` to your Python executable. For example, with
a per-user Python 3.12 installation, run

```powershell
$python = "$HOME\AppData\Local\Programs\Python\Python312\python.exe"
& $python -m rendersonmine tests/fixtures/cup.json
& $python -m rendersonmine tests/fixtures/cup.json --target tests/fixtures/target.json --runs tests/fixtures/runs.json
& $python -m rendersonmine --catalog "5060 wan"
& $python -m unittest discover -s tests -v
```

The first example lists seven nodes and reports **Unknown**. The second
simulates one exact success and one different GPU. The workflow, checkpoint
name and both runs are fictional. No GPU is needed. On other platforms
replace `& $python` with `python3`. Tested with Python 3.12 and 3.15.

## Check your own setup

1. Use a private `local` folder here. Put a saved editor graph in
   `local/workflow.json`. Use the [ComfyUI 0.4 format](https://docs.comfy.org/specs/workflow_json_0.4)
   with integer node IDs, six-item links and positional widget lists.
2. Inspect the graph and create new forms in an empty folder. PowerShell's
   `-NoClobber` protects existing forms.

```powershell
& $python -m rendersonmine local/workflow.json
& $python -m rendersonmine local/workflow.json --template target | Out-File local/target.json -Encoding utf8 -NoClobber
& $python -m rendersonmine local/workflow.json --template runs | Out-File local/runs.json -Encoding utf8 -NoClobber
```

3. Fill in the target and each run's actual configuration independently.
   Use the exact GPU name, backend, VRAM, system RAM, precision, quantization,
   offload policy, ComfyUI revision and PyTorch version. Use explicit units
   such as `8192 MiB`, `8 GiB` or `8 GB`. Leave unknown fields null.
   For each loader node ID use the model file's lowercase SHA-256 in
   `model_ids`. PowerShell can calculate it with
   `(Get-FileHash -Algorithm SHA256 -LiteralPath 'path-to-model').Hash.ToLowerInvariant()`.
4. Generate the runs form from the **actual graph used for that run**.
   Collect related runs in one JSON array. Give each a stable unique
   `source` and set `fresh` to true only for an uncached run.
   Use `success` or `failure` for `outcome`. Include the recorded `cause`
   for failures. Enter elapsed `seconds` and `peak_vram` with its measurement
   `method` only when available. Keep synthetic records separate and set
   `synthetic` to true on each. See [example runs](tests/fixtures/runs.json).
5. Compare locally. Use `--json` for the full private report or `--card`
   for a counts-only preview with the verdict and simulation flag. Review
   before sharing. Full reports can contain paths and other private details.

```powershell
& $python -m rendersonmine local/workflow.json --target local/target.json --runs local/runs.json
```

## Reading the evidence
| Verdict | Meaning | Next step |
| --- | --- | --- |
| Observed success | A matching fresh run succeeded. | Review the run and settings; the result is not a guarantee. |
| Observed failure | A matching fresh run failed. | Review the cause; a missing model does not establish a VRAM limit. |
| Mixed evidence | Matching evidence has conflicting outcomes. | Inspect the source runs and their differences. |
| Similar only | Related records differ from the target. | Review the differences and collect a matching fresh run. |
| Unknown | There is insufficient evidence for an exact match. | Fill missing settings and add reviewed runs. |

- **Observed success / failure** describes matching fresh runs. A missing
  model can cause failure without saying anything about VRAM.
- **Mixed evidence** preserves conflicting outcomes. Duplicate sources count
  once. Conflicting copies of the same source are rejected.
- **Similar only** lists differences for the related records you supplied.
  The tool trusts your grouping and source labels. Even a layout or prompt
  edit changes the workflow digest, computed from sorted, compact JSON.
- **Unknown** means there is insufficient evidence. Unsupported nodes,
  unresolved settings and missing configuration block exact matches.

The pilot understands CheckpointLoaderSimple, VAELoader, LoraLoader,
UNETLoader, CLIPLoader, CLIPTextEncode, VAEDecode, VAEEncode, SaveImage,
PreviewImage, EmptyLatentImage and KSampler. Comparison requires a loader,
EmptyLatentImage and KSampler. This is a static inventory with basic graph
checks. It cannot validate executability, infer a minimum VRAM requirement,
or evaluate video workflows, API prompts or v1 graphs.

Add `--benchmark local/benchmark.json` to inspect a
[ComfyUI benchmark export](https://github.com/Comfy-Org/comfyui-benchmark)
alongside the inventory. Repeat for more files. This experimental reader
extracts the device name, elapsed seconds and highest single-GPU
`nvidia-smi` memory.used sample in MiB when present. Sampling can miss
peaks and include other processes. Verify the values against the export
before recording them. Raw telemetry alone never counts as a fresh run.
The extension-specific adapter has been tested on simulated JSON. Public
real-world data below uses other formats. To prepare a run from an extension
export, or search a directory of saved graphs, use the following examples.

```powershell
& $python -m rendersonmine local/workflow.json --template runs --benchmark local/benchmark.json | Out-File local/draft.json -Encoding utf8 -NoClobber
& $python -m rendersonmine local/workflows --target local/target.json --runs local/runs.json --json
```

Edit the draft to confirm the remaining fields before passing it to `--runs`.
Repeat `--runs` for multiple files. Folder search only compares each graph
against records with its own revision. Use a single graph for comparisons
across revisions. Lower peak observations require the same measurement
method, graph, models, hardware and software. Only precision, quantization
and offload may differ. The comparison uses the lowest successful baseline
and the highest successful variant peak, and excludes variants with failures.

## Public measurements and attribution

The library counts records, including summaries, errors and partial jobs.
15 GPU labels include separately named B50 variants. The data is unevenly
distributed. The RTX 3050 Laptop alone accounts for 2,482 rows. Do not pool
process and device memory, warm and cold times, or reported GB and GiB.
Use the source file and one-based record number to check the underlying data.
The app keeps these datasets separate from exact workflow evidence.

| Source | Files and interpretation | Terms |
| --- | --- | --- |
| [Zrn59, ComfyUI-GGUF-Next](https://huggingface.co/datasets/Zrn59/ComfyUI-GGUF-Next-benchmark/tree/3541de288ac2dc745788024489c01e8e6afa772f) | `gguf.csv` is the original jobs table. Includes component tests, errors, incomplete jobs and cached nodes. | [Measurements under CC BY 4.0](https://creativecommons.org/licenses/by/4.0/) |
| [Smeltcore](https://huggingface.co/datasets/Smeltcore/measurements/tree/b2654511e82e62b5f72865bc2f14e4c2036f8b71) | `smeltcore.csv` contains the original runs. Only 39 ComfyUI rows are shown. `runs-original.csv` and `vram-samples.csv` are original LTX session evidence. Run 1 reports 15,038 MiB in both tables but this value is absent from the sample file. | [CC BY-SA 4.0](https://creativecommons.org/licenses/by-sa/4.0/), including the filtered view |
| [anla1234-itachi, ComfyUI quant bench](https://huggingface.co/datasets/anla1234-itachi/comfyui-quant-bench/tree/0d145777f5ca32e7ef32dac7718747c0bef00224) | `moss.csv` and `moss-followup.csv` contain 36 original summary rows, median time per image and published GB. | [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/) |
| [Yonggang Lin, Intel Arc local AI](https://github.com/lygsam75-buddy/intel-arc-local-ai/tree/b34c4fdefe717fcb8a3360554d2c9a2e2973d19d/bench/data) | `arc.csv` extracts 513 samples from 140 active ComfyUI exports, omitting seven discarded files. Server or wall time is identified per row. | [MIT](benchmarks/ARC-LICENSE.txt) |
| [mkhomutskyi, ComfyUI Intel Arc](https://github.com/mkhomutskyi/comfyui-intel-arc/tree/6aaff9aefb8cc808c583d519f1598737ea17098c/docs/benchmarks) | `b50.json` is the original seven-configuration summary. Process VRAM and warm medians. | [Apache 2.0](benchmarks/INTEL-LICENSE.txt) |
| [vallicgrr, RX 6800](https://github.com/vallicgrr/rx6800-comfyui/tree/ae505b10afe638666e676cb9413f9236c7e13633) | `radeon.json` is the original music run file. `radeon.csv` transcribes the other seven pairs of execution times. ROCm builds and flags differ. | [GPLv3](benchmarks/RADEON-LICENSE.txt) |
| [Evangelion91, Krea 2](https://github.com/Evangelion91/comfyui-krea2-performance/blob/c021d91a9c8fe3ac5c5ed7c031112072481f552e/docs/benchmark-data.json) | `krea.csv` extracts 20 request timings for separate packaged and research configurations. | [Upstream GPLv3](https://github.com/Evangelion91/comfyui-krea2-performance/blob/c021d91a9c8fe3ac5c5ed7c031112072481f552e/LICENSE) |

These notices cover the referenced data. No application code license has been selected.
