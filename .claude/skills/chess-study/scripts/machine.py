"""What this computer offers an engine: usable CPUs and memory (not a command-line tool).

Used for the default engine settings (chesskit.engine_settings, chesskit.hash_size), so
that no benchmark is needed. Containers matter here: os.cpu_count() and the total memory
report the host, while a container may be limited to a fraction of it.

Standard library only. Anything that can't be determined is None, never a guess.
"""

from __future__ import annotations

import os
import platform
import re
import subprocess
from pathlib import Path

MB = 1024 * 1024


# --------------------------------------------------------------------------- Linux cgroups

def _cgroup_dirs(root: Path, controller: str) -> list[Path]:
    """This process's cgroup directories for `controller`, innermost first. A limit set on
    any parent applies too."""
    base = root / "sys/fs/cgroup"
    path, v1 = "/", (base / controller).is_dir()
    try:
        for line in (root / "proc/self/cgroup").read_text().splitlines():
            _, names, p = line.split(":", 2)
            if (controller in names.split(",")) if v1 else names == "":
                path = p
    except (OSError, ValueError):
        pass
    if v1:
        base = base / controller
    dirs, d = [], base / path.strip("/")
    while d != base and base in d.parents:
        dirs.append(d)
        d = d.parent
    return [x for x in dirs + [base] if x.is_dir()]


def _read_int(path: Path) -> int | None:
    try:
        return int(path.read_text().split()[0])
    except (OSError, ValueError, IndexError):
        return None  # missing, or "max"


def _cgroup_cpus(root: Path) -> float | None:
    """CPU quota in CPUs (1.5 = one and a half), if there is one."""
    limits = []
    for d in _cgroup_dirs(root, "cpu"):
        try:
            quota, period = (d / "cpu.max").read_text().split()  # v2
        except (OSError, ValueError):
            quota, period = _read_int(d / "cpu.cfs_quota_us"), _read_int(d / "cpu.cfs_period_us")  # v1
        try:
            if quota is not None and int(quota) > 0 and int(period) > 0:
                limits.append(int(quota) / int(period))
        except (TypeError, ValueError):
            pass  # "max": no limit
    return min(limits) if limits else None


def _cgroup_free_mb(root: Path) -> float | None:
    """Memory this cgroup may still use. File cache it can drop counts as free."""
    free = []
    for d in _cgroup_dirs(root, "memory"):
        limit = _read_int(d / "memory.max")
        used = _read_int(d / "memory.current")
        if limit is None:
            limit, used = _read_int(d / "memory.limit_in_bytes"), _read_int(d / "memory.usage_in_bytes")
        if limit is None or used is None or limit > 1 << 60:  # v1 writes "no limit" as a huge number
            continue
        try:
            cache = re.search(r"^(?:total_)?inactive_file (\d+)", (d / "memory.stat").read_text(), re.M)
        except OSError:
            cache = None
        free.append(max(0, limit - used + (int(cache.group(1)) if cache else 0)) / MB)
    return min(free) if free else None


# --------------------------------------------------------------------------- public

def available_cpus(root: Path = Path("/")) -> int:
    """Logical CPUs this process may use: affinity and container quotas included."""
    try:
        n = len(os.sched_getaffinity(0))
    except AttributeError:  # Windows, macOS
        n = os.cpu_count() or 1
    if platform.system() == "Linux":
        quota = _cgroup_cpus(root)
        if quota:
            n = min(n, max(1, int(quota)))
    return max(1, n)


def _windows_free_mb() -> float | None:
    import ctypes

    class Status(ctypes.Structure):
        _fields_ = [("length", ctypes.c_ulong), ("load", ctypes.c_ulong)] + [
            (n, ctypes.c_ulonglong) for n in ("total", "avail", "total_page", "avail_page",
                                              "total_virtual", "avail_virtual", "avail_extended")]
    st = Status(length=ctypes.sizeof(Status))
    if not ctypes.windll.kernel32.GlobalMemoryStatusEx(ctypes.byref(st)):
        return None
    return st.avail / MB


def _linux_free_mb(root: Path) -> float | None:
    try:
        m = re.search(r"^MemAvailable:\s+(\d+) kB", (root / "proc/meminfo").read_text(), re.M)
    except OSError:
        m = None
    values = [v for v in (int(m.group(1)) / 1024 if m else None, _cgroup_free_mb(root)) if v is not None]
    return min(values) if values else None


def _mac_free_mb() -> float | None:
    out = subprocess.run(["vm_stat"], capture_output=True, text=True, timeout=10).stdout
    size = re.search(r"page size of (\d+) bytes", out)
    pages = re.findall(r"^Pages (?:free|inactive|speculative|purgeable):\s+(\d+)", out, re.M)
    return sum(map(int, pages)) * int(size.group(1)) / MB if size and pages else None


def free_memory_mb(root: Path = Path("/")) -> int | None:
    """Memory that can be used right now without swapping, in MB, or None if unknown."""
    try:
        system = platform.system()
        mb = {"Windows": _windows_free_mb, "Darwin": _mac_free_mb,
              "Linux": lambda: _linux_free_mb(root)}.get(system, lambda: None)()
    except (OSError, ValueError, AttributeError, subprocess.SubprocessError):
        return None
    return int(mb) if mb is not None else None
