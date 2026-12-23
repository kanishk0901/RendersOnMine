# Publishing RendersOnMine 0.2.0

## Local build

Use 64-bit Windows, CPython 3.12 with Tk, and Microsoft Edge WebView2
Runtime. From a clean checkout, run the following commands in PowerShell.

```powershell
py -3.12 -m venv local/buildenv
$python = ".\local\buildenv\Scripts\python.exe"
& $python -m pip install -r tools/build-requirements.txt
& $python tools/release.py
```

The script runs the Python tests, freezes the Windows executable, launches its
self-test and builds the wheel, Python source distribution, source ZIP and
SHA-256 list in `dist/0.2.0`. It performs no Git or publishing operations.
For a later release also update the version in `rendersonmine/__init__.py`,
`tools/version.txt`, README, changelog and version-specific tests. Recheck
the notices if dependency versions change.

## Verification

- Verify checksums from the output directory.

```powershell
Get-Content SHA256SUMS.txt | ForEach-Object {
    $hash, $name = $_ -split '  ', 2
    if ((Get-FileHash -Algorithm SHA256 -LiteralPath $name).Hash -ne $hash) {
        throw "Checksum mismatch for $name"
    }
}
```

- Open the executable on another Windows x64 PC with WebView2. Confirm GPU,
  RAM and free space under System. Check manual GPU entry on an unsupported
  machine. Test FLUX.1 Schnell and open the explanation.
- In Benchmarks choose New in 0.2. Expect 1,116 records, or 576 after hiding
  stress repeats. Inspect one failure and one recorded peak.
- Confirm the Advanced demo changes from Observed success to Similar only
  when precision changes from fp16 to fp32.
- Review the data terms in the README, `benchmarks/additional.csv` and
  `tools/NOTICES.txt`. Reports have different terms and scopes. Preserve
  attribution. No license for the original application is specified.
- The executable is unsigned. If signing later, sign before calculating final
  checksums and repeat the executable test.

## GitHub release

After authorizing publication, push the reviewed commit and create a release
from that commit using tag **v0.2.0**. Keep the v0.1.0 assets intact.

**Title** — RendersOnMine 0.2.0 · Can I run this ComfyUI workflow?

Use the changelog entry as release notes. Attach just these five files.

- `RendersOnMine-0.2.0-windows-x64.exe`
- `rendersonmine-0.2.0-py3-none-any.whl`
- `rendersonmine-0.2.0.tar.gz`
- `RendersOnMine-0.2.0-source.zip`
- `SHA256SUMS.txt`

**About text**

Check a ComfyUI workflow against your GPU, inspect memory requirements and search 4,231 offline benchmark records. Desktop build and testing cover Windows x64.

**Topics**

comfyui, comfyui-workflows, gpu-benchmark, vram, stable-diffusion, local-ai, offline, python, windows, image-generation

After publishing, download the attached files, verify their hashes and confirm
the Windows download link works. Publishing to a package registry is separate
from a GitHub release.
