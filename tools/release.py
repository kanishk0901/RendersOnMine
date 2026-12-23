"""Local packaging only. Run from the repository root under Python 3.12 on Windows."""
import hashlib
import os
import subprocess
import sys
import tarfile
import tomllib
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from rendersonmine import __version__ as VERSION

NAME = f"RendersOnMine-{VERSION}"
OUT = ROOT / "dist" / VERSION
EXE = OUT / (NAME + "-windows-x64.exe")


def run(*args):
    subprocess.run(args, cwd=ROOT, check=True)


def freeze():
    run(sys.executable, "-m", "PyInstaller", "--noconfirm", "--clean",
        "--onefile", "--windowed", "--name", EXE.stem,
        "--version-file", ROOT / "tools/version.txt", "--icon", ROOT / "rendersonmine/ui/brand.ico",
        "--specpath", "local/spec020", "--workpath", "local/freeze020",
        "--distpath", OUT,
        "--add-data", f"{ROOT / 'benchmarks'};benchmarks",
        "--add-data", f"{ROOT / 'tests/fixtures'};tests/fixtures",
        "--add-data", f"{ROOT / 'rendersonmine/ui'};rendersonmine/ui",
        "--add-data", f"{ROOT / 'README.md'};rendersonmine",
        "--add-data", f"{ROOT / 'tools/NOTICES.txt'};rendersonmine", "windows_app.py")


def main():
    if os.name != "nt" or sys.version_info[:2] != (3, 12):
        raise SystemExit("Use the Windows Python 3.12 build environment.")
    OUT.mkdir(exist_ok=True, parents=True)
    run(sys.executable, "-m", "unittest", "discover", "-s", "tests")
    if sys.argv[1:] != ["--reuse-exe"]:
        freeze()
    run(EXE, "--self-test")
    run(sys.executable, "-m", "hatchling", "build", "-t", "wheel", "-t", "sdist", "-d", OUT)
    wheel = OUT / f"rendersonmine-{VERSION}-py3-none-any.whl"
    sdist = OUT / f"rendersonmine-{VERSION}.tar.gz"
    source = OUT / (NAME+"-source.zip")
    with zipfile.ZipFile(wheel) as wh:
        for file in ["benchmarks/additional.csv", "ui/app.js", "ui/index.html",
                     "ui/device.svg", "ui/style.css", "ui/brand.ico", "fixtures/cup.json",
                     "NOTICES.txt"]:
            assert "rendersonmine/"+file in wh.namelist(), file
    with tarfile.open(sdist) as tar, zipfile.ZipFile(source, "w", zipfile.ZIP_DEFLATED) as dst:
        for member in tar:
            if not member.isfile():
                continue
            name = member.name.split("/", 1)[1]
            if name == "PKG-INFO":
                continue
            assert not name.startswith(("local/", ".git/", "dist/"))
            contents = tar.extractfile(member).read()
            if name == "pyproject.toml":
                tomllib.loads(contents.decode())
            dst.writestr(f"{NAME}/{name}", contents)
    with zipfile.ZipFile(source) as archive:
        for item in ["tools/release.py", "tools/version.txt", "README.md", "RendersOnMine-demo.png",
                     "benchmarks/additional.csv", "rendersonmine/ui/app.js", "tests/test_studio.py",
                     "windows_app.py", "RendersOnMine.cmd", "PUBLISHING.md"]:
            assert NAME+"/"+item in archive.namelist(), item
    sums = OUT / "SHA256SUMS.txt"
    files = [EXE, wheel, sdist, source]
    sums.write_text("".join(f"{hashlib.sha256(f.read_bytes()).hexdigest()}  {f.name}\n"
                            for f in files), encoding="ascii", newline="\n")
    print(sums.read_text())


if __name__ == "__main__":
    main()
