"""Read-only, local hardware inventory. Never return host names or serial numbers."""
import ctypes as c
import os
import platform
import shutil
import subprocess
import uuid
from pathlib import Path

GIB = 1024 ** 3


def _dxgi():
    """Read dedicated memory from DXGI. Win32_VideoController.AdapterRAM wraps at 4 GiB."""
    class Desc(c.Structure):
        _fields_ = [
            ("name", c.c_wchar * 128), ("vendor", c.c_uint), ("device", c.c_uint),
            ("subsys", c.c_uint), ("revision", c.c_uint), ("dedicated", c.c_size_t),
            ("system", c.c_size_t), ("shared", c.c_size_t), ("luid", c.c_byte * 8),
            ("flags", c.c_uint),
        ]

    def call(ptr, slot, *types):
        vt = c.cast(ptr, c.POINTER(c.POINTER(c.c_void_p)))[0]
        return c.WINFUNCTYPE(c.c_long, c.c_void_p, *types)(vt[slot])

    factory = c.c_void_p()
    iid = uuid.UUID("770aae78-f26f-4dba-a829-253c83d1b387").bytes_le
    if c.WinDLL("dxgi.dll", winmode=0x800).CreateDXGIFactory1(iid, c.byref(factory)):
        return []
    found = []
    try:
        for index in range(32):
            adapter = c.c_void_p()
            if call(factory, 12, c.c_uint, c.c_void_p)(factory, index, c.byref(adapter)):
                break
            try:
                desc = Desc()
                if call(adapter, 10, c.c_void_p)(adapter, c.byref(desc)) or desc.flags & 2:
                    continue
                found.append(dict(name=desc.name, vram=round(desc.dedicated/GIB, 2) or None,
                                  shared=round(desc.shared/GIB, 1), method="DXGI"))
            finally:
                call(adapter, 2)(adapter)
    finally:
        call(factory, 2)(factory)
    return found


def _nvidia():
    if os.name == "nt":
        exe = Path(os.environ["SystemRoot"]) / "System32" / "nvidia-smi.exe"
    else:
        exe = shutil.which("nvidia-smi")
    if not exe:
        return []
    cmd = [str(exe), "--query-gpu=name,memory.total,memory.free,driver_version",
           "--format=csv,noheader,nounits"]
    output = subprocess.check_output(cmd, timeout=4, text=True, stderr=subprocess.DEVNULL,
                                     creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
    result = []
    for line in output.splitlines():
        name, total, free, driver = (x.strip() for x in line.split(","))
        result.append(dict(name=name, vram=round(float(total)/1024, 2),
                           free=round(float(free)/1024, 2), driver=driver, method="NVIDIA SMI"))
    return result


def merge_gpus(dxgi, nv):
    result = list(nv)
    pending = [r["name"].casefold() for r in nv]
    for adapter in dxgi:
        name = adapter["name"].casefold()
        if name not in pending:
            result.append(adapter)
    return sorted(result, key=lambda r: r.get("vram") or 0, reverse=True)


def _drives():
    if os.name == "nt":
        k = c.windll.kernel32
        mask = k.GetLogicalDrives()
        roots = [chr(65+i) + ":\\" for i in range(26) if mask & (1 << i)]
        roots = [s for s in roots if k.GetDriveTypeW(s) == 3]
    else:
        roots = ["/"]
    drives = []
    for path in roots:
        try:
            total, _, free = shutil.disk_usage(path)
            drives.append(dict(name=path, total=round(total/GIB, 1), free=round(free/GIB, 1)))
        except OSError:
            continue
    return drives


def detect():
    result = dict(cpu=platform.processor() or platform.machine(), threads=os.cpu_count(),
                  os=platform.system()+" "+platform.release(), ram=None, available=None,
                  drives=[], gpus=[])
    adapters, nvidia = [], []
    if os.name == "nt":
        import winreg
        try:
            with winreg.OpenKey(winreg.HKEY_LOCAL_MACHINE,
                                r"HARDWARE\DESCRIPTION\System\CentralProcessor\0") as key:
                result["cpu"] = winreg.QueryValueEx(key, "ProcessorNameString")[0].strip()
        except OSError:
            pass
        mem = (c.c_ulonglong * 8)()
        mem[0] = c.sizeof(mem)
        if c.windll.kernel32.GlobalMemoryStatusEx(c.byref(mem)):
            result.update(ram=round(mem[1]/GIB, 1), available=round(mem[2]/GIB, 1))
        try:
            adapters = _dxgi()
        except (OSError, AttributeError, ValueError):
            pass
    elif hasattr(os, "sysconf"):
        try:
            result["ram"] = round(os.sysconf("SC_PAGE_SIZE")*os.sysconf("SC_PHYS_PAGES")/GIB, 1)
        except (ValueError, OSError):
            pass
    try:
        nvidia = _nvidia()
    except (OSError, ValueError, subprocess.SubprocessError):
        pass
    result.update(gpus=merge_gpus(adapters, nvidia), drives=_drives())
    return result
