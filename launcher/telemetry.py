"""Basalt 启动器：硬件与引擎遥测（CPU / 内存 / 磁盘 / GPU / 引擎指标）。"""
from __future__ import annotations

from pathlib import Path

import json
import math
import os
import re
import shutil
import subprocess
import sys
import threading
import time

try:
    import psutil
except Exception:      # noqa: BLE001 - 没有 psutil 时退回 ctypes
    psutil = None

CREATE_NO_WINDOW = 0x08000000

_lock = threading.Lock()
_state: dict = {
    "cpu_at": 0.0,
    "disk_at": 0.0,
    "disk_io": None,
    "cpu_pct": 0.0,
    "cpu_freq": 0.0,
    "mem_modules": None,
    "mem_modules_at": 0.0,
    "net_at": 0.0,
    "net_io": None,
    "power_at": 0.0,
    "power_since": 0.0,
    "power_wsum": 0.0,
    "power_peak": 0.0,
}


def _run(args: list[str], timeout: float = 8.0) -> tuple[int, str]:
    try:
        proc = subprocess.run(args, capture_output=True, text=True, encoding="mbcs",
                              errors="replace", timeout=timeout, creationflags=CREATE_NO_WINDOW)
        return proc.returncode, (proc.stdout or "") + (proc.stderr or "")
    except Exception as exc:      # noqa: BLE001
        return 1, str(exc)


# ---------- CPU ----------
def _cpu_name() -> str:
    """真实 CPU 型号（注册表，无需管理员）；读不到时退回环境变量。"""
    try:
        import winreg
        with winreg.OpenKey(winreg.HKEY_LOCAL_MACHINE,
                            r"HARDWARE\DESCRIPTION\System\CentralProcessor\0") as key:
            name, _ = winreg.QueryValueEx(key, "ProcessorNameString")
            name = str(name).strip()
            if name:
                return name
    except Exception:      # noqa: BLE001
        pass
    return os.environ.get("PROCESSOR_IDENTIFIER", "CPU")


def _cpu() -> dict:
    cores = psutil.cpu_count(logical=False) if psutil else None
    threads = psutil.cpu_count(logical=True) if psutil else None
    usage = 0.0
    freq = 0.0
    if psutil:
        if _state["cpu_at"] == 0.0:
            usage = float(psutil.cpu_percent(interval=0.12))     # 首次要有个采样窗口
            _state["cpu_at"] = time.time()
        else:
            usage = float(psutil.cpu_percent(interval=None))
        try:
            f = psutil.cpu_freq()
            freq = float(f.current) if f else 0.0
        except Exception:      # noqa: BLE001
            freq = 0.0
    return {
        "name": _cpu_name(),
        "cores": cores or (os.cpu_count() or 0),
        "threads": threads or (os.cpu_count() or 0),
        "usage": round(usage, 1),
        "freq_mhz": round(freq),
    }


# ---------- 内存 ----------
def _memory_modules() -> list:
    """内存条信息（WMI，缓存 5 分钟，放后台线程避免卡住轮询）。"""
    now = time.time()
    if _state["mem_modules"] is not None and now - _state["mem_modules_at"] < 300:
        return _state["mem_modules"]
    if _state["mem_modules"] is None and now - _state["mem_modules_at"] < 30:
        return []          # 后台还在查

    def worker():
        script = ("Get-CimInstance Win32_PhysicalMemory | "
                  "Select-Object Capacity,Speed,ConfiguredClockSpeed,Manufacturer,PartNumber,"
                  "SMBIOSMemoryType,DeviceLocator | "
                  "ConvertTo-Json -Compress")
        code, out = _run(["powershell", "-NoProfile", "-NonInteractive", "-Command", script], timeout=20)
        modules = []
        if code == 0 and out.strip():
            try:
                data = json.loads(out.strip())
                if isinstance(data, dict):
                    data = [data]
                for item in data:
                    modules.append({
                        "size_gib": round((item.get("Capacity") or 0) / 1024 ** 3, 0),
                        "speed": item.get("ConfiguredClockSpeed") or item.get("Speed") or 0,
                        "rated": item.get("Speed") or 0,
                        "manufacturer": (item.get("Manufacturer") or "").strip(),
                        "part_number": (item.get("PartNumber") or "").strip(),
                        "slot": (item.get("DeviceLocator") or "").strip(),
                        "smbios_mem_type": item.get("SMBIOSMemoryType") or 0,
                    })
            except Exception:      # noqa: BLE001
                modules = []
        with _lock:
            _state["mem_modules"] = modules
            _state["mem_modules_at"] = time.time()

    _state["mem_modules_at"] = now
    threading.Thread(target=worker, daemon=True).start()
    return []


_DDR_SLOT_RE = re.compile(r"DDRs?([2-5])", re.IGNORECASE)


def _ddr_generation(modules: list) -> str:
    """DDR 代数：先看插槽名（主板丝印，如 DDR4-A2），再按速度判断
    （DDR5 的 JEDEC 起步 4800 MT/s，DDR4 至多 ~4600）。SMBIOSMemoryType
    仅保留在模块数据中供诊断——固件实现不一（部分国产主板对 DDR4 报 26），
    不直接用于判定。"""
    for m in modules:
        mm = _DDR_SLOT_RE.search(str(m.get("slot") or ""))
        if mm:
            return "DDR" + mm.group(1)
    speeds = [int(m.get("speed") or 0) for m in modules if m.get("speed")]
    if speeds:
        s = max(speeds)
        if s >= 4800:
            return "DDR5"
        if s <= 4600:
            return "DDR4"
    return ""


def _memory() -> dict:
    total = used = available = 0
    if psutil:
        vm = psutil.virtual_memory()
        total, used, available = vm.total, vm.total - vm.available, vm.available
    else:
        import ctypes

        class MEMSTATUS(ctypes.Structure):
            _fields_ = [("dwLength", ctypes.c_ulong), ("dwMemoryLoad", ctypes.c_ulong),
                        ("ullTotalPhys", ctypes.c_ulonglong), ("ullAvailPhys", ctypes.c_ulonglong),
                        ("ullTotalPageFile", ctypes.c_ulonglong), ("ullAvailPageFile", ctypes.c_ulonglong),
                        ("ullTotalVirtual", ctypes.c_ulonglong), ("ullAvailVirtual", ctypes.c_ulonglong),
                        ("ullAvailExtendedVirtual", ctypes.c_ulonglong)]
        stat = MEMSTATUS()
        stat.dwLength = ctypes.sizeof(MEMSTATUS)
        ctypes.windll.kernel32.GlobalMemoryStatusEx(ctypes.byref(stat))
        total, available = stat.ullTotalPhys, stat.ullAvailPhys
        used = total - available
    mods = _memory_modules()
    return {
        "total": total,
        "used": used,
        "available": available,
        "percent": round((used / total) * 100, 1) if total else 0,
        "modules": mods,
        "ddr": _ddr_generation(mods),
    }


# ---------- 磁盘 ----------
def _disk() -> dict:
    drive = (Path(__file__).resolve().parent.parent.drive or "C:") + "\\"
    total, used, free = shutil.disk_usage(drive)
    read_mb = write_mb = 0.0
    if psutil:
        try:
            io = psutil.disk_io_counters()
            now = time.time()
            with _lock:
                prev = _state["disk_io"]
                prev_at = _state["disk_at"]
                _state["disk_io"] = (io.read_bytes, io.write_bytes)
                _state["disk_at"] = now
            if prev and now - prev_at > 0.2:
                dt = now - prev_at
                read_mb = (io.read_bytes - prev[0]) / dt / 1024 ** 2
                write_mb = (io.write_bytes - prev[1]) / dt / 1024 ** 2
        except Exception:      # noqa: BLE001
            pass
    return {
        "drive": "C:",
        "total": total,
        "used": used,
        "free": free,
        "percent": round((used / total) * 100, 1) if total else 0,
        "read_mbps": round(max(read_mb, 0.0), 1),
        "write_mbps": round(max(write_mb, 0.0), 1),
    }


# ---------- GPU ----------
_GPU_FIELDS_BASE = (
    "index,name,memory.total,memory.used,utilization.gpu,temperature.gpu,"
    "power.draw,power.limit,clocks.sm,fan.speed"
)
# 追加 PCIe 链路字段：当前运行代际/通道宽度与最大能力（空闲时驱动会降到 Gen1 省电）
_GPU_FIELDS_PCIE = (
    _GPU_FIELDS_BASE + ",pcie.link.gen.current,pcie.link.gen.max,"
    "pcie.link.width.current,pcie.link.width.max"
)


def _gpu_query(fields: str):
    code, out = _run([
        "nvidia-smi",
        f"--query-gpu={fields}",
        "--format=csv,noheader,nounits",
    ], timeout=6)
    if code != 0:
        return None
    return out


def _gpu() -> list:
    out = _gpu_query(_GPU_FIELDS_PCIE)
    if out is None:
        out = _gpu_query(_GPU_FIELDS_BASE)      # 老驱动不认 PCIe 字段时退回基础查询
    if out is None:
        return []
    gpus = []
    for line in out.strip().splitlines():
        parts = [p.strip() for p in line.split(",")]
        if len(parts) < 10:
            continue

        def num(i, cast=float):
            try:
                return cast(float(parts[i]))
            except (ValueError, IndexError):
                return 0

        gpus.append({
            "index": num(0, int),
            "name": parts[1],
            "vram_total_mib": num(2, int),
            "vram_used_mib": num(3, int),
            "util": num(4, int),
            "temp_c": num(5, int),
            "power_w": num(6),
            "power_limit_w": num(7),
            "clock_mhz": num(8, int),
            "fan_pct": num(9, int),
            # PCIe 当前链路与最大能力；老驱动/不支持时保持 0
            "pcie_gen": num(10, int) if len(parts) > 10 else 0,
            "pcie_gen_max": num(11, int) if len(parts) > 11 else 0,
            "pcie_width": num(12, int) if len(parts) > 12 else 0,
            "pcie_width_max": num(13, int) if len(parts) > 13 else 0,
        })
    return gpus


# ---------- 功耗与累计电量 ----------
# 常见桌面 CPU 的额定功率(PBP/TDP,瓦)。用于功耗卡「当前 / 最大」显示;
# 表里没有的型号回退为本次会话观测峰值(见前端)。只收录有把握的型号。
_CPU_TDP_W = {
    # Intel 10 代
    "i5-10400": 65, "i5-10400F": 65,
    "i7-10700": 65, "i7-10700F": 65, "i7-10700K": 125, "i7-10700KF": 125,
    "i9-10900": 65, "i9-10900K": 125, "i9-10900KF": 125,
    # Intel 11 代
    "i5-11400": 65, "i5-11400F": 65,
    "i7-11700": 65, "i7-11700F": 65, "i7-11700K": 125, "i7-11700KF": 125,
    "i9-11900": 65, "i9-11900K": 125, "i9-11900KF": 125,
    # Intel 12 代
    "i5-12400": 65, "i5-12400F": 65,
    "i5-12600K": 125, "i5-12600KF": 125,
    "i7-12700": 65, "i7-12700F": 65, "i7-12700K": 125, "i7-12700KF": 125,
    "i9-12900K": 125, "i9-12900KF": 125,
    # Intel 13 代
    "i5-13400": 65, "i5-13400F": 65,
    "i5-13600K": 125, "i5-13600KF": 125,
    "i7-13700": 65, "i7-13700F": 65, "i7-13700K": 125, "i7-13700KF": 125,
    "i9-13900K": 125, "i9-13900KF": 125,
    # Intel 14 代
    "i5-14400": 65, "i5-14400F": 65,
    "i5-14600K": 125, "i5-14600KF": 125,
    "i7-14700": 65, "i7-14700F": 65, "i7-14700K": 125, "i7-14700KF": 125,
    "i9-14900K": 125, "i9-14900KF": 125,
    # AMD
    "Ryzen 5 5500": 65, "Ryzen 5 5600": 65, "Ryzen 5 5600X": 65,
    "Ryzen 7 5700X": 65, "Ryzen 7 5800X": 105, "Ryzen 7 5800X3D": 105,
    "Ryzen 9 5900X": 65, "Ryzen 9 5950X": 105,
    "Ryzen 5 7600X": 105, "Ryzen 7 7700X": 105, "Ryzen 7 7800X3D": 120,
    "Ryzen 9 7900X": 170, "Ryzen 9 7950X": 170,
    "Ryzen 5 9600X": 65, "Ryzen 7 9800X3D": 120, "Ryzen 9 9950X": 170,
}

_CPU_INTEL_RE = re.compile(r"i[3579]-\d{4,5}(?:KF|KS|K|F|S|T|TF)?")
_CPU_AMD_RE = re.compile(r"Ryzen\s+\d\s+\d{4}\w*")


def _cpu_tdp_w(cpu_name) -> float | None:
    """按 CPU 型号查额定功率;查不到返回 None(前端回退为观测峰值)。"""
    name = str(cpu_name or "")
    m = _CPU_INTEL_RE.search(name)
    if m and m.group(0) in _CPU_TDP_W:
        return float(_CPU_TDP_W[m.group(0)])
    m = _CPU_AMD_RE.search(name)
    if m and m.group(0) in _CPU_TDP_W:
        return float(_CPU_TDP_W[m.group(0)])
    return None


def _power(gpus: list, cpu: dict | None = None) -> dict:
    """GPU + CPU 实时功耗与累计耗电（按采样时间积分，W·s → Wh / kWh）。

    GPU 来自 nvidia-smi 的 power.draw；CPU 来自 LibreHardwareMonitor 的
    CPU Package 功耗（拿不到时为 None，不影响 GPU 统计）。
    两次采样间隔过短（<0.2s）或过长（>15s，休眠/长时间无轮询）时跳过积分，避免虚增。
    """
    now = time.time()
    gpu_total = 0.0
    limit = 0.0
    gpu_ok = False
    cards = []
    for gpu in gpus or []:
        try:
            watts = float(gpu.get("power_w") or 0.0)
            cap = float(gpu.get("power_limit_w") or 0.0)
        except (TypeError, ValueError):
            watts, cap = 0.0, 0.0
        if watts > 0 or cap > 0:
            gpu_ok = True
        gpu_total += max(watts, 0.0)
        limit += max(cap, 0.0)
        cards.append({
            "index": gpu.get("index"),
            "name": gpu.get("name") or "",
            "power_w": round(max(watts, 0.0), 1),
            "power_limit_w": round(max(cap, 0.0), 1),
        })

    cpu_w = None
    cpu_source = ""
    cpu_limit_w = _cpu_tdp_w((cpu or {}).get("name"))
    if cpu:
        raw = cpu.get("power_w")
        if raw is not None:
            try:
                value = float(raw)
                if 0.0 < value < 2000.0:
                    cpu_w = value
                    cpu_source = str(cpu.get("power_source") or "")
            except (TypeError, ValueError):
                cpu_w = None
    total = gpu_total + (cpu_w or 0.0)
    supported = bool(gpu_ok or cpu_w is not None)

    with _lock:
        prev_at = float(_state.get("power_at") or 0.0)
        if not _state.get("power_since"):
            _state["power_since"] = now
        dt = now - prev_at if prev_at else 0.0
        if supported and 0.2 <= dt <= 15.0:
            _state["power_wsum"] = float(_state.get("power_wsum") or 0.0) + total * dt
            _state["power_peak"] = max(float(_state.get("power_peak") or 0.0), total)
        _state["power_at"] = now
        wsum = float(_state.get("power_wsum") or 0.0)
        since = float(_state.get("power_since") or now)
        peak = float(_state.get("power_peak") or 0.0)

    wh = wsum / 3600.0
    return {
        "available": supported,
        "gpu_available": bool(gpus) and gpu_ok,
        "cpu_available": cpu_w is not None,
        "gpu_w": round(gpu_total, 1),
        "gpu_limit_w": round(limit, 1),
        "cpu_w": round(cpu_w, 1) if cpu_w is not None else None,
        "cpu_limit_w": cpu_limit_w,
        "total_w": round(total, 1),
        "limit_w": round(limit, 1),
        "cards": cards,
        "kwh": round(wh / 1000.0, 5),
        "wh": round(wh, 2),
        "peak_w": round(peak, 1),
        "since": int(since),
        "elapsed_s": int(max(0.0, now - since)),
        "gpu_source": "nvidia-smi" if gpu_ok else "",
        "cpu_source": cpu_source if cpu_w is not None else "",
    }


# 后台采样：每 2 秒读一次 nvidia-smi 并积分，窗口最小化/切走时累计电量也不中断
_power_sample: dict = {"at": 0.0, "gpus": [], "info": None, "started": False}


def _power_loop() -> None:
    while True:
        try:
            gpus = _gpu()
            info = _power(gpus, _latest_cpu_sensors())
            with _lock:
                _power_sample["at"] = time.time()
                _power_sample["gpus"] = gpus
                _power_sample["info"] = info
        except Exception:      # noqa: BLE001
            gpus = []
        time.sleep(2.0 if gpus else 5.0)


def _ensure_power_loop() -> None:
    with _lock:
        if _power_sample["started"]:
            return
        _power_sample["started"] = True
    threading.Thread(target=_power_loop, daemon=True).start()


def _latest_gpus() -> list:
    _ensure_power_loop()
    with _lock:
        at = float(_power_sample["at"] or 0.0)
        gpus = [dict(g) for g in _power_sample["gpus"]]
    if at > 0.0:
        return gpus
    return _gpu()


def _merge_gpu_temps(gpus: list, gpu_temps: list) -> list:
    """把 LHM/NVAPI 读到的 GPU 热点/显存结温并入 nvidia-smi 的显卡列表（按枚举顺序对应）。"""
    out = [dict(g) for g in (gpus or [])]
    cards = gpu_temps or []
    for i, g in enumerate(out):
        card = cards[i] if i < len(cards) else None
        g["hotspot_c"] = card.get("hotspot_c") if card else None
        g["mem_temp_c"] = card.get("mem_c") if card else None
        if card and card.get("core_c") is not None and not (float(g.get("temp_c") or 0.0) > 0.0):
            g["temp_c"] = card["core_c"]
    return out


# GPU 核心/热点/显存温度的会话峰值(启动器重启清零)。
# 每次快照时更新并写回各卡字段:temp_c_peak / hotspot_c_peak / mem_temp_c_peak。
_gpu_temp_peaks: dict = {"core": 0.0, "hotspot": 0.0, "mem": 0.0}


def _track_gpu_temp_peaks(gpus: list) -> list:
    """跟踪 GPU 三项温度的会话峰值并写回各卡字典(仅供展示,尽力而为)。"""
    for g in gpus or []:
        for key, field in (("temp_c", "core"), ("hotspot_c", "hotspot"), ("mem_temp_c", "mem")):
            try:
                v = float(g.get(key))
            except (TypeError, ValueError):
                continue
            if v > _gpu_temp_peaks[field]:
                _gpu_temp_peaks[field] = v
            g[key + "_peak"] = round(_gpu_temp_peaks[field], 1) if _gpu_temp_peaks[field] > 0 else None
    return gpus


def _latest_power(gpus: list) -> dict:
    _ensure_power_loop()
    with _lock:
        info = _power_sample["info"]
        if info is not None:
            return dict(info)
    return _power(gpus, _latest_cpu_sensors())


# ---------- CPU 温度 / 封装功耗（HWMonitor 的 Package 读数） ----------
# Windows 没有统一的 CPU 传感器接口：核心温度（DTS）和封装功耗（RAPL/MSR）
# 都在特权寄存器里，需要内核驱动 + 管理员权限。这里内置 LibreHardwareMonitorLib
# （0.9.6，PawnIO 后端，不含会被 Defender 标记的 WinRing0）；拿不到核心温度时
# 退回固件 ACPI 热区（普通权限可读，但只是热区温度而非核心 DTS）。
_TEMP_PRIORITY = ("cpu package", "core average", "core (tctl/tdie)", "tctl/tdie",
                  "core (tdie)", "package", "cpu (tctl)", "core max")
_POWER_PRIORITY = ("cpu package", "package", "cpu cores", "cores", "cpu platform")

_cpu_sensor: dict = {
    "started": False,
    "info": None,
    "temp_peak": None,
    "power_peak": None,
    "lhm": None,
    "resolver": None,
    "resolver_hooked": False,
    "driver": None,
    "reload": False,
}


def _vendor_dir() -> Path:
    """内置传感器库目录：源码模式在 launcher/vendor，打包后在 _MEIPASS/launcher/vendor。"""
    base = getattr(sys, "_MEIPASS", "")
    cands = []
    if base:
        cands += [Path(base) / "launcher" / "vendor", Path(base) / "vendor"]
    cands.append(Path(__file__).resolve().parent / "vendor")
    for cand in cands:
        if (cand / "LibreHardwareMonitorLib.dll").exists():
            return cand
    return cands[-1]


def _is_elevated() -> bool:
    try:
        import ctypes
        return bool(ctypes.windll.shell32.IsUserAnAdmin())
    except Exception:      # noqa: BLE001
        return False


def _hook_assemblies(vendor: Path) -> None:
    """pythonnet 没有 app.config，用 AssemblyResolve 把内置依赖解析到 vendor 目录。"""
    if _cpu_sensor["resolver_hooked"]:
        return
    import clr      # noqa: F401
    import System
    from System import ResolveEventHandler
    from System.Reflection import Assembly, AssemblyName
    vendor_s = str(vendor)

    def _resolve(sender, args):
        try:
            path = vendor / (str(AssemblyName(args.Name).Name) + ".dll")
            if path.exists():
                return Assembly.LoadFrom(str(path))
        except Exception:      # noqa: BLE001
            pass
        return None

    System.AppDomain.CurrentDomain.AssemblyResolve += ResolveEventHandler(_resolve)
    _cpu_sensor["resolver"] = _resolve          # 保活，避免委托被回收
    _cpu_sensor["resolver_hooked"] = True
    if vendor_s not in sys.path:
        sys.path.insert(0, vendor_s)


def _load_lhm():
    """加载内置 LibreHardwareMonitor 并打开 CPU（+GPU）硬件；失败返回 None。"""
    try:
        vendor = _vendor_dir()
        if not (vendor / "LibreHardwareMonitorLib.dll").exists():
            return None
        _hook_assemblies(vendor)
        import clr
        clr.AddReference(str(vendor / "LibreHardwareMonitorLib.dll"))
        from LibreHardwareMonitor.Hardware import Computer

        def _open(with_gpu: bool):
            computer = Computer()
            computer.IsCpuEnabled = True
            if with_gpu:
                try:
                    computer.IsGpuEnabled = True     # NVAPI：GPU 核心 / Hot Spot / Memory Junction
                except Exception:      # noqa: BLE001
                    pass
            computer.Open()
            hws = list(computer.Hardware)
            cpu_hws = [h for h in hws if str(h.HardwareType) == "Cpu"]
            gpu_hws = [h for h in hws if str(h.HardwareType).startswith("Gpu")]
            return {"computer": computer, "hardware": cpu_hws, "gpu_hardware": gpu_hws}

        try:
            return _open(True)
        except Exception:      # noqa: BLE001 - GPU 枚举失败时退回纯 CPU，别拖累 CPU 温度
            return _open(False)
    except Exception:      # noqa: BLE001
        return None


def pawnio_installed() -> bool:
    """PawnIO 驱动是否已安装（LHM 0.9.6 读 MSR 的前置条件）。

    先查卸载登记表（安装完成即写入，不依赖 LHM 内部缓存），查不到再问 LHM。
    """
    try:
        import winreg
        for sub in (r"SOFTWARE\Microsoft\Windows\CurrentVersion\Uninstall\PawnIO",
                    r"SOFTWARE\WOW6432Node\Microsoft\Windows\CurrentVersion\Uninstall\PawnIO"):
            try:
                with winreg.OpenKey(winreg.HKEY_LOCAL_MACHINE, sub):
                    return True
            except OSError:
                continue
    except Exception:      # noqa: BLE001
        pass
    try:
        from LibreHardwareMonitor.PawnIo import PawnIo
        return bool(PawnIo.IsInstalled)
    except Exception:      # noqa: BLE001
        return False


_pawnio_installed = pawnio_installed      # 兼容旧名


def _lhm_read(lhm: dict) -> dict:
    """遍历 CPU 硬件（含子硬件）的传感器，返回 {"temps": {...}, "powers": {...}}。"""
    temps: dict = {}
    powers: dict = {}

    def visit(hw) -> None:
        try:
            hw.Update()
        except Exception:      # noqa: BLE001
            pass
        try:
            sensors = list(hw.Sensors)
        except Exception:      # noqa: BLE001
            sensors = []
        for sensor in sensors:
            try:
                raw = sensor.Value
                if raw is None:
                    continue
                value = float(raw)
            except Exception:      # noqa: BLE001
                continue
            kind = str(sensor.SensorType)
            name = str(sensor.Name)
            if kind == "Temperature":
                temps[name] = value
            elif kind == "Power":
                powers[name] = value
        try:
            children = list(hw.SubHardware)
        except Exception:      # noqa: BLE001
            children = []
        for child in children:
            visit(child)

    for hw in lhm.get("hardware", []):
        visit(hw)
    return {"temps": temps, "powers": powers}


def _pick_sensor(values: dict, priority: tuple,
                low: float, high: float) -> tuple[str | None, float | None]:
    """按名称优先级挑读数；超出 (low, high) 的视为无效（驱动缺失时 LHM 报 0.0）。"""
    lowered: dict = {}
    for name, value in values.items():
        try:
            v = float(value)
        except (TypeError, ValueError):
            continue
        if low < v < high:
            lowered.setdefault(name.strip().lower(), (name, v))
    for want in priority:
        if want in lowered:
            return lowered[want]
    return None, None


def _gpu_extra_from_temps(temps: dict) -> dict:
    """从 GPU 温度传感器名里挑出核心 / 热点 / 显存结温（LHM NVAPI 命名）。

    LHM 的 NvidiaGpu 提供 "GPU Core"、"GPU Hot Spot"、"GPU Memory Junction"；
    另外还有 "GPU Shutdown/Slowdown/Max Operating/Target" 这类限值，不是读数，要排除。
    """
    core = hotspot = mem = None
    for name, value in (temps or {}).items():
        try:
            v = float(value)
        except (TypeError, ValueError):
            continue
        if not (0.1 < v < 150.0):
            continue
        low = str(name).strip().lower()
        if "hot spot" in low or "hotspot" in low:
            hotspot = v if hotspot is None else max(hotspot, v)
        elif "memory junction" in low or "vram" in low:
            mem = v if mem is None else max(mem, v)
        elif "memory" in low and not any(k in low for k in ("max", "limit", "operating", "used", "total")):
            mem = v if mem is None else max(mem, v)
        elif low == "gpu core" or low.startswith("gpu core"):
            core = v if core is None else max(core, v)
    return {
        "core_c": round(core, 1) if core is not None else None,
        "hotspot_c": round(hotspot, 1) if hotspot is not None else None,
        "mem_c": round(mem, 1) if mem is not None else None,
    }


def _lhm_read_gpu(gpu_hws: list) -> list:
    """遍历 GPU 硬件的温度传感器，返回每张卡的 {core_c, hotspot_c, mem_c}。"""
    cards = []
    for hw in gpu_hws or []:
        temps: dict = {}

        def visit(h) -> None:
            try:
                h.Update()
            except Exception:      # noqa: BLE001
                pass
            try:
                sensors = list(h.Sensors)
            except Exception:      # noqa: BLE001
                sensors = []
            for sensor in sensors:
                try:
                    if str(sensor.SensorType) != "Temperature":
                        continue
                    raw = sensor.Value
                    if raw is None:
                        continue
                    temps[str(sensor.Name)] = float(raw)
                except Exception:      # noqa: BLE001
                    continue
            try:
                children = list(h.SubHardware)
            except Exception:      # noqa: BLE001
                children = []
            for child in children:
                visit(child)

        visit(hw)
        item = _gpu_extra_from_temps(temps)
        try:
            item["name"] = str(hw.Name or "")
        except Exception:      # noqa: BLE001
            item["name"] = ""
        cards.append(item)
    return cards


def _acpi_thermal() -> dict:
    """固件 ACPI 热区温度（Win32 性能计数器，普通权限可读）。仅作兜底。"""
    try:
        vendor = _vendor_dir()
        if not (vendor / "System.Management.dll").exists():
            return {}
        _hook_assemblies(vendor)
        import clr
        clr.AddReference(str(vendor / "System.Management.dll"))
        from System.Management import ManagementObjectSearcher
        query = ("SELECT Name, HighPrecisionTemperature FROM "
                 "Win32_PerfFormattedData_Counters_ThermalZoneInformation")
        searcher = ManagementObjectSearcher("root\\CIMV2", query)
        zones = []
        try:
            for mo in searcher.Get():
                try:
                    name = str(mo["Name"] or "")
                    raw = mo["HighPrecisionTemperature"]
                    if raw is None:
                        continue
                    celsius = float(raw) / 10.0 - 273.15      # 单位 0.1 K
                except Exception:      # noqa: BLE001
                    continue
                if 5.0 <= celsius <= 125.0:
                    zones.append((name, celsius))
        finally:
            try:
                searcher.Dispose()
            except Exception:      # noqa: BLE001
                pass
        if not zones:
            return {}
        preferred = [z for z in zones
                     if any(k in z[0].lower() for k in ("cpu", "hptz", "pkg", "thm"))]
        name, temp = max(preferred or zones, key=lambda z: z[1])
        return {"temp_c": round(temp, 1), "zone": name}
    except Exception:      # noqa: BLE001
        return {}


def _read_cpu_sensors(lhm) -> dict:
    info = {
        "available": False,
        "temp_c": None,
        "temp_peak_c": None,
        "core_max_c": None,
        "temp_name": "",
        "power_w": None,
        "power_peak_w": None,
        "power_name": "",
        "temp_source": "",
        "power_source": "",
        "zone": "",
        "elevated": _is_elevated(),
        "driver": _cpu_sensor["driver"],
        "lhm": bool(lhm),
        "temp_pending": False,
        "power_pending": False,
        "pending": False,
    }
    temps: dict = {}
    powers: dict = {}
    if lhm:
        try:
            data = _lhm_read(lhm)
            temps, powers = data["temps"], data["powers"]
        except Exception:      # noqa: BLE001
            temps, powers = {}, {}

    if temps:
        name, value = _pick_sensor(temps, _TEMP_PRIORITY, 0.1, 150.0)
        if value is None:
            cores = []
            for k, v in temps.items():
                kl = k.lower()
                if ("core" in kl or "cpu" in kl) and "distance" not in kl:
                    try:
                        if 0.1 < float(v) < 150.0:
                            cores.append(float(v))
                    except (TypeError, ValueError):
                        pass
            if cores:
                name, value = "Core Max", max(cores)
        if value is not None:
            info["temp_c"] = round(float(value), 1)
            info["temp_name"] = name or ""
            info["temp_source"] = "LibreHardwareMonitor"
        core_vals = []
        for k, v in temps.items():
            kl = k.lower()
            if "core" in kl and "distance" not in kl:
                try:
                    if 0.1 < float(v) < 150.0:
                        core_vals.append(float(v))
                except (TypeError, ValueError):
                    pass
        if core_vals:
            info["core_max_c"] = round(max(core_vals), 1)
        elif info["temp_c"] is not None:
            info["core_max_c"] = info["temp_c"]

    if powers:
        name, value = _pick_sensor(powers, _POWER_PRIORITY, 0.05, 2000.0)
        if value is not None:
            info["power_w"] = round(float(value), 1)
            info["power_name"] = name or ""
            info["power_source"] = "LibreHardwareMonitor"

    # 兜底：拿不到核心温度时用固件 ACPI 热区（非核心 DTS，界面上会标注）
    if info["temp_c"] is None:
        acpi = _acpi_thermal()
        if acpi.get("temp_c") is not None:
            info["temp_c"] = acpi["temp_c"]
            info["temp_name"] = "ACPI 热区"
            info["temp_source"] = "ACPI 热区"
            info["zone"] = acpi.get("zone", "")

    # GPU 附加传感器：核心 / 热点（Hot Spot）/ 显存结温（Memory Junction），来自 LHM NVAPI
    gpu_temps: list = []
    if lhm and lhm.get("gpu_hardware"):
        try:
            gpu_temps = _lhm_read_gpu(lhm["gpu_hardware"])
        except Exception:      # noqa: BLE001
            gpu_temps = []
    info["gpu_temps"] = gpu_temps
    info["gpu_temp_source"] = "LibreHardwareMonitor" if any(
        c.get("core_c") is not None or c.get("hotspot_c") is not None or c.get("mem_c") is not None
        for c in gpu_temps
    ) else ""

    info["available"] = info["temp_c"] is not None or info["power_w"] is not None
    info["temp_pending"] = info["temp_c"] is None
    info["power_pending"] = info["power_w"] is None
    return info


def _cpu_sensor_loop() -> None:
    lhm = None
    first = True
    while True:
        try:
            with _lock:
                reload = bool(_cpu_sensor.pop("reload", False))
            if first or reload:
                first = False
                if reload and lhm:
                    try:
                        lhm["computer"].Close()
                    except Exception:      # noqa: BLE001
                        pass
                lhm = _load_lhm()
                _cpu_sensor["lhm"] = lhm
                _cpu_sensor["driver"] = _pawnio_installed()
            info = _read_cpu_sensors(lhm)
            with _lock:
                if info.get("temp_c") is not None:
                    peak = _cpu_sensor.get("temp_peak")
                    peak = max(float(peak or 0.0), float(info["temp_c"]))
                    _cpu_sensor["temp_peak"] = round(peak, 1)
                    info["temp_peak_c"] = _cpu_sensor["temp_peak"]
                else:
                    info["temp_peak_c"] = _cpu_sensor.get("temp_peak")
                if info.get("power_w") is not None:
                    peak_w = _cpu_sensor.get("power_peak")
                    peak_w = max(float(peak_w or 0.0), float(info["power_w"]))
                    _cpu_sensor["power_peak"] = round(peak_w, 1)
                    info["power_peak_w"] = _cpu_sensor["power_peak"]
                else:
                    info["power_peak_w"] = _cpu_sensor.get("power_peak")
                info["at"] = time.time()
                _cpu_sensor["info"] = info
        except Exception:      # noqa: BLE001
            pass
        time.sleep(2.5)


def _ensure_cpu_sensor_loop() -> None:
    with _lock:
        if _cpu_sensor["started"]:
            return
        _cpu_sensor["started"] = True
    threading.Thread(target=_cpu_sensor_loop, daemon=True).start()


def reset_cpu_sensors() -> None:
    """安装 PawnIO 后让采样线程重新加载 LHM 并刷新 driver 标记（无需重启启动器）。"""
    with _lock:
        _cpu_sensor["reload"] = True
        _cpu_sensor["driver"] = _pawnio_installed()


def _latest_cpu_sensors() -> dict:
    _ensure_cpu_sensor_loop()
    with _lock:
        info = _cpu_sensor["info"]
        if info is not None:
            out = dict(info)
            out["pending"] = False
            return out
    return {
        "available": False, "temp_c": None, "temp_peak_c": None, "core_max_c": None,
        "temp_name": "", "power_w": None, "power_peak_w": None, "power_name": "",
        "temp_source": "", "power_source": "", "zone": "",
        "elevated": _is_elevated(), "driver": _cpu_sensor["driver"],
        "lhm": False, "temp_pending": True, "power_pending": True, "pending": True,
        "gpu_temps": [], "gpu_temp_source": "",
    }


# ---------- CPU 指令集（Basalt-Ada 需要 AVX2；12600KF 无 AVX-512） ----------
_FEATURE_FLAGS = (
    ("SSE4.2", 38, False),       # PF_SSE4_2_INSTRUCTIONS_AVAILABLE
    ("AVX", 39, False),          # PF_AVX_INSTRUCTIONS_AVAILABLE
    ("AVX2", 40, True),          # PF_AVX2_INSTRUCTIONS_AVAILABLE（Basalt-Ada 必需）
    ("AVX-512F", 41, False),     # PF_AVX512F_INSTRUCTIONS_AVAILABLE（Win11）
)


def _cpu_features() -> list:
    cached = _state.get("cpu_features")
    if cached is not None:
        return cached
    out = []
    try:
        import ctypes
        present = ctypes.windll.kernel32.IsProcessorFeaturePresent
        present.restype = ctypes.c_int
        present.argtypes = [ctypes.c_uint]
        for name, flag, required in _FEATURE_FLAGS:
            out.append({"name": name, "ok": bool(present(flag)), "required": required})
    except Exception:      # noqa: BLE001
        out = []
    with _lock:
        _state["cpu_features"] = out
    return out


# ---------- 网络 ----------
def _network() -> dict:
    """网卡吞吐（累计值与实时速率，psutil 不在时返回 0）。"""
    down = up = 0.0
    total_down = total_up = 0
    if psutil:
        try:
            io = psutil.net_io_counters()
            now = time.time()
            with _lock:
                prev = _state["net_io"]
                prev_at = _state["net_at"]
                _state["net_io"] = (io.bytes_recv, io.bytes_sent)
                _state["net_at"] = now
            total_down, total_up = io.bytes_recv, io.bytes_sent
            if prev and now - prev_at > 0.2:
                dt = now - prev_at
                down = max((io.bytes_recv - prev[0]) / dt / 1024 ** 2, 0.0)
                up = max((io.bytes_sent - prev[1]) / dt / 1024 ** 2, 0.0)
        except Exception:      # noqa: BLE001
            pass
    return {
        "down_mbps": round(down, 2),
        "up_mbps": round(up, 2),
        "total_down": total_down,
        "total_up": total_up,
        "available": bool(psutil),
    }


def snapshot() -> dict:
    """一次硬件快照（前端每 2 秒拉一次）。"""
    gpus = _latest_gpus()
    cpu_sensors = _latest_cpu_sensors()
    gpus = _merge_gpu_temps(gpus, cpu_sensors.get("gpu_temps"))
    gpus = _track_gpu_temp_peaks(gpus)
    return {
        "at": time.time(),
        "cpu": {**_cpu(), "features": _cpu_features()},
        "memory": _memory(),
        "disk": _disk(),
        "net": _network(),
        "gpus": gpus,
        "power": _latest_power(gpus),
        "cpu_sensors": cpu_sensors,
        "psutil": bool(psutil),
    }


# ---------- 引擎指标 ----------
_PROM_LINE = re.compile(r"^([a-zA-Z_:][a-zA-Z0-9_:]*)(?:\{(.*)\})?\s+(\S+)(?:\s+\S+)?$")
_PROM_LABEL = re.compile(r'([a-zA-Z_][a-zA-Z0-9_]*)\s*=\s*"((?:\\.|[^"\\])*)"')


def _prom_unescape(value: str) -> str:
    return value.replace(r'\"', '"').replace(r'\\', '\\').replace(r'\n', '\n')


def _parse_prometheus(text: str) -> dict:
    """解析 Prometheus 文本：保留每条样本的标签，同时提供按指标名求和的旧口径。

    返回 {"series": [(name, labels, value), ...], "sums": {name: sum}}。
    同名指标（例如 basalt_kv_refused_total{reason="admit"} 与 {reason="grow"}）
    在 series 中保持区分；直方图 _bucket 不进 sums，但完整保留在 series 中。
    """
    series: list = []
    sums: dict = {}
    for raw in text.splitlines():
        line = raw.strip()
        if not line or line.startswith("#"):
            continue
        m = _PROM_LINE.match(line)
        if not m:
            continue
        name, label_blob, val_s = m.groups()
        try:
            value = float(val_s)
        except ValueError:
            continue
        labels = {}
        if label_blob:
            for k, v in _PROM_LABEL.findall(label_blob):
                labels[k] = _prom_unescape(v)
        series.append((name, labels, value))
        if not name.endswith("_bucket"):
            sums[name] = sums.get(name, 0.0) + value
    return {"series": series, "sums": sums}


def _prom_labeled(series: list, name: str, label: str) -> dict:
    out: dict = {}
    for n, labels, value in series:
        if n != name:
            continue
        key = labels.get(label)
        if key is not None:
            out[key] = out.get(key, 0.0) + value
    return out


def _prom_sum(series: list, name: str):
    vals = [v for n, _l, v in series if n == name]
    return sum(vals) if vals else None


def _prom_histogram(series: list, base: str):
    """收集一个直方图（按除 le 外的标签分组，取样本最多的一组）。"""
    groups: dict = {}
    for name, labels, value in series:
        if name == base + "_bucket" and "le" in labels:
            key = tuple(sorted((k, v) for k, v in labels.items() if k != "le"))
            g = groups.setdefault(key, {"buckets": {}, "count": None, "sum": 0.0})
            le_s = labels["le"]
            try:
                le = float("inf") if le_s in ("+Inf", "Inf", "+inf", "inf") else float(le_s)
            except ValueError:
                continue
            g["buckets"][le] = g["buckets"].get(le, 0.0) + value
        elif name == base + "_count":
            key = tuple(sorted(labels.items()))
            g = groups.setdefault(key, {"buckets": {}, "count": None, "sum": 0.0})
            g["count"] = (g["count"] or 0.0) + value
        elif name == base + "_sum":
            key = tuple(sorted(labels.items()))
            g = groups.setdefault(key, {"buckets": {}, "count": None, "sum": 0.0})
            g["sum"] += value
    best = None
    for g in groups.values():
        if not g["buckets"] and g["count"] is None:
            continue
        score = g["count"] if g["count"] is not None else max(g["buckets"].values(), default=0)
        if best is None or score > best[0]:
            best = (score, g)
    if best is None:
        return None
    g = best[1]
    if g["count"] is None and g["buckets"]:
        g["count"] = max(g["buckets"].values())
    return g


def _hist_quantile(hist, q: float):
    """直方图分位数（线性插值，Prometheus histogram_quantile 口径）。"""
    if not isinstance(hist, dict):
        return None
    count = hist.get("count") or 0
    buckets = hist.get("buckets") or {}
    if count <= 0 or not buckets:
        return None
    target = q * count
    prev_le = 0.0
    prev_c = 0.0
    for le, cum in sorted(buckets.items()):
        if cum >= target:
            if math.isinf(le):
                return round(prev_le, 3) if prev_le > 0 else None
            if cum <= prev_c:
                return round(le, 3)
            frac = (target - prev_c) / (cum - prev_c)
            frac = max(0.0, min(1.0, frac))
            return round(prev_le + (le - prev_le) * frac, 3)
        prev_le, prev_c = le, cum
    return round(prev_le, 3) if prev_le > 0 else None


def _hist_avg(hist):
    if not isinstance(hist, dict):
        return None
    count = hist.get("count") or 0
    if count <= 0:
        return None
    return round((hist.get("sum") or 0.0) / count, 3)


def _num(value, as_int: bool = False):
    if value is None or isinstance(value, bool):
        return None
    try:
        num = float(value)
    except (TypeError, ValueError):
        return None
    if math.isnan(num) or math.isinf(num):
        return None
    if as_int:
        return int(round(num))
    return num


def _pct_series(values: list):
    """列表样本的 P50/P95（最近请求兜底，非直方图）。"""
    if not values:
        return None, None
    s = sorted(values)

    def pick(q: float):
        idx = max(0, min(len(s) - 1, int(math.ceil(q * len(s))) - 1))
        return round(s[idx], 2)

    return pick(0.5), pick(0.95)


def _prom_extra(series: list) -> dict:
    kv_ref = _prom_labeled(series, "basalt_kv_refused_total", "reason")
    lookups = _prom_labeled(series, "basalt_expert_lookups_total", "tier")
    finished = _prom_labeled(series, "basalt_requests_finished_total", "finished_reason")
    states = _prom_labeled(series, "basalt_model_state", "state")
    slot_vals = _prom_labeled(series, "basalt_gpu_expert_slots", "gpu")
    return {
        "has": bool(series),
        "kv_used": _prom_sum(series, "basalt_kv_cache_used_tokens"),
        "kv_capacity": _prom_sum(series, "basalt_kv_cache_capacity_tokens"),
        "kv_used_peak": _prom_sum(series, "basalt_kv_cache_used_tokens_peak"),
        "refused": {r: int(kv_ref[r]) for r in ("admit", "grow") if r in kv_ref},
        "preempted_now": _prom_sum(series, "basalt_requests_preempted"),
        "preemptions_total": _prom_sum(series, "basalt_preemptions_total"),
        "preemption_seconds": _prom_sum(series, "basalt_preemption_seconds_total"),
        "lookups": {t: int(lookups[t]) for t in ("vram", "peer", "ram", "ssd") if t in lookups},
        "finished": {k: int(v) for k, v in finished.items()},
        "ttft_hist": _prom_histogram(series, "basalt_time_to_first_token_seconds"),
        "queue_hist": _prom_histogram(series, "basalt_request_queue_time_seconds"),
        "duration_hist": _prom_histogram(series, "basalt_request_duration_seconds"),
        "states": {k: v for k, v in states.items() if v > 0},
        "ram_experts_bytes": _prom_sum(series, "basalt_ram_experts_bytes"),
        "budget_bytes": _prom_sum(series, "basalt_resident_budget_requested_bytes"),
        "spill_experts": _prom_sum(series, "basalt_experts_spilled"),
        "spill_bytes": _prom_sum(series, "basalt_experts_spilled_bytes"),
        "expert_total": _prom_sum(series, "basalt_experts"),
        "gpu_expert_slots": int(sum(slot_vals.values())) if slot_vals else None,
        "requests_running_peak": _prom_sum(series, "basalt_requests_running_peak"),
        "requests_waiting_peak": _prom_sum(series, "basalt_requests_waiting_peak"),
    }


def _apply_monitor_view(metrics: dict, status: dict, data: dict, series: list) -> dict:
    """把 KV / 专家分层 / 延迟完成质量 / 加载状态四块汇总进 metrics（JSON 与纯 Prom 两路通用）。"""
    pe = _prom_extra(series) if series else {"has": False}
    live = data.get("live") or {} if isinstance(data, dict) else {}
    engine = data.get("engine") or {} if isinstance(data, dict) else {}
    hw = data.get("hardware") or {} if isinstance(data, dict) else {}
    status = status if isinstance(status, dict) else {}
    reqs = data.get("requests") or [] if isinstance(data, dict) else []
    if not isinstance(reqs, list):
        reqs = []
    last = reqs[0] if reqs else {}
    conc = status.get("concurrency") or {}

    # ---- 运行状态与加载进度 ----
    state = str(live.get("state") or "")
    if not state:
        if status.get("loading"):
            state = "loading"
        elif status.get("asleep"):
            state = "asleep"
        elif status.get("loaded") is False:
            state = "unloaded"
        elif pe.get("states"):
            state = next(iter(pe["states"]))
    metrics["state"] = state
    metrics["phase"] = str(live.get("phase") or "")

    load_raw = live.get("load") if isinstance(live.get("load"), dict) else status.get("load")
    load = None
    if isinstance(load_raw, dict):
        load = {
            "kind": str(load_raw.get("kind") or ""),
            "percent": _num(load_raw.get("percent")),
            "gib": _num(load_raw.get("gib")),
        }
        if not load["kind"] and load["percent"] is None and load["gib"] is None:
            load = None
    metrics["load"] = load
    metrics["loaded"] = status.get("loaded")
    metrics["loading"] = bool(status.get("loading")) or state == "loading"
    metrics["asleep"] = bool(status.get("asleep")) or state == "asleep"
    if status.get("uptime_s") is not None:
        metrics["uptime_s"] = _num(status.get("uptime_s"), as_int=True)

    # ---- KV 缓存与抢占 ----
    kv_live = live.get("kv") or {}
    used = _num(kv_live.get("used_tokens"), as_int=True)
    if used is None:
        used = _num(pe.get("kv_used"), as_int=True)
    cap = _num(kv_live.get("capacity_tokens"), as_int=True)
    if cap is None:
        cap = _num(pe.get("kv_capacity"), as_int=True)
    fill = round(used * 100.0 / cap, 1) if used is not None and cap and cap > 0 else None
    refused = pe.get("refused") or {}
    admit = _num(refused.get("admit"), as_int=True)
    grow = _num(refused.get("grow"), as_int=True)
    refused_total = (admit or 0) + (grow or 0) if (admit is not None or grow is not None) else None
    preempted_now = _num(live.get("preempted"), as_int=True)
    if preempted_now is None:
        preempted_now = _num(pe.get("preempted_now"), as_int=True)
    if preempted_now is None:
        preempted_now = _num(conc.get("preempted"), as_int=True)
    preemptions_total = _num(pe.get("preemptions_total"), as_int=True)
    if preemptions_total is None:
        preemptions_total = _num(conc.get("preemptions"), as_int=True)
    preemption_seconds = _num(pe.get("preemption_seconds"))
    kv_bytes = None
    for g in hw.get("gpus") or []:
        if isinstance(g, dict) and isinstance(g.get("vram_parts"), dict):
            v = _num(g["vram_parts"].get("kv"), as_int=True)
            if v is not None:
                kv_bytes = (kv_bytes or 0) + v
    metrics["kv"] = {
        "used_tokens": used,
        "capacity_tokens": cap,
        "fill_pct": fill,
        "used_peak_tokens": _num(pe.get("kv_used_peak"), as_int=True),
        "refused_admit": admit,
        "refused_grow": grow,
        "refused_total": refused_total,
        "preempted_now": preempted_now,
        "preemptions_total": preemptions_total,
        "preemption_seconds": round(preemption_seconds, 2) if preemption_seconds is not None else None,
        "gpu_kv_bytes": kv_bytes,
    }

    # ---- 专家分层 / RAM·SSD / PCIe ----
    lookups_raw = pe.get("lookups") or {}
    lookups = {t: _num(lookups_raw.get(t), as_int=True) for t in ("vram", "peer", "ram", "ssd")}
    lookup_total = sum(v or 0 for v in lookups.values()) if any(v is not None for v in lookups.values()) else None
    lookup_pct = {
        k: (round((v or 0) * 100.0 / lookup_total, 1) if lookup_total else None)
        for k, v in lookups.items()
    } if lookup_total is not None else {k: None for k in lookups}

    emap = data.get("experts_map") if isinstance(data, dict) else None
    map_counts = None
    map_pct = None
    map_sampled = 0
    if isinstance(emap, dict) and isinstance(emap.get("tier"), list) and emap["tier"]:
        counts = [0, 0, 0, 0]
        for v in emap["tier"]:
            iv = _num(v, as_int=True)
            counts[min(3, max(0, iv if iv is not None else 0))] += 1
        map_counts = counts
        map_sampled = len(emap["tier"])
        map_pct = [round(c * 100.0 / map_sampled, 1) for c in counts]

    ram_bytes = _num(pe.get("ram_experts_bytes"), as_int=True)
    ram_mib = engine.get("ram_experts_mib")
    if ram_bytes is None and ram_mib is not None and not isinstance(ram_mib, bool):
        try:
            ram_bytes = int(ram_mib) * 1024 * 1024
        except (TypeError, ValueError):
            ram_bytes = None
    ram_parts = hw.get("ram_parts") if isinstance(hw.get("ram_parts"), dict) else None
    if ram_bytes is None and ram_parts:
        ram_bytes = _num(ram_parts.get("experts"), as_int=True)

    budget = _num(engine.get("resident_budget_requested_bytes"), as_int=True)
    if budget is None:
        budget = _num(pe.get("budget_bytes"), as_int=True)

    spill = engine.get("spill") if isinstance(engine.get("spill"), dict) else None
    spill_experts = _num(spill.get("experts"), as_int=True) if spill else None
    spill_bytes = _num(spill.get("bytes"), as_int=True) if spill else None
    if spill_experts is None:
        spill_experts = _num(pe.get("spill_experts"), as_int=True)
    if spill_bytes is None:
        spill_bytes = _num(pe.get("spill_bytes"), as_int=True)

    expert_total = _num(engine.get("expert_total"), as_int=True)
    if expert_total is None:
        expert_total = _num(pe.get("expert_total"), as_int=True)
    if expert_total is None and isinstance(emap, dict):
        expert_total = _num(emap.get("total"), as_int=True)
    expert_slots = _num(engine.get("expert_slots"), as_int=True)
    if expert_slots is None:
        expert_slots = _num(metrics.get("expert_slots"), as_int=True)
    if expert_slots is None:
        expert_slots = _num(pe.get("gpu_expert_slots"), as_int=True)
    metrics["expert_slots"] = expert_slots
    metrics["expert_total"] = expert_total

    hit = _num(last.get("hit_rate"))
    pcie_share = _num(last.get("pcie_share"))
    ssd_share = _num(last.get("ssd_share"))
    last_req = {
        "hit_pct": round(hit * 100.0, 1) if hit is not None else None,
        "pcie_pct": round(pcie_share * 100.0, 1) if pcie_share is not None else None,
        "ssd_pct": round(ssd_share * 100.0, 1) if ssd_share is not None else None,
    }

    pcie = []
    for idx, g in enumerate(hw.get("gpus") or []):
        if not isinstance(g, dict):
            continue
        pcie.append({
            "index": _num(g.get("index"), as_int=True) if g.get("index") is not None else idx,
            "name": str(g.get("name") or ""),
            "rx_mb_s": _num(g.get("pcie_rx_mb")),
            "tx_mb_s": _num(g.get("pcie_tx_mb")),
            "h2d_gbps": _num(g.get("h2d_gbps")),
            "expert_slots": _num(g.get("expert_slots"), as_int=True),
        })

    metrics["experts"] = {
        "lookups": lookups,
        "lookup_total": lookup_total,
        "lookup_pct": lookup_pct,
        "map_counts": map_counts,
        "map_pct": map_pct,
        "map_sampled": map_sampled,
        "map_total": _num(emap.get("total"), as_int=True) if isinstance(emap, dict) else None,
        "ram_experts_bytes": ram_bytes,
        "budget_bytes": budget,
        "spill_experts": spill_experts,
        "spill_bytes": spill_bytes,
        "expert_total": expert_total,
        "expert_slots": expert_slots,
        "last_request": last_req,
        "pcie": pcie,
        "gpu_expert_slots": _num(pe.get("gpu_expert_slots"), as_int=True),
    }

    # ---- 延迟与完成质量 ----
    recent_ttft = []
    for r in reqs:
        if isinstance(r, dict):
            v = _num(r.get("ttft_s"))
            if v is not None:
                recent_ttft.append(v)
    ttft_last = _num(last.get("ttft_s"))
    if ttft_last is None and recent_ttft:
        ttft_last = recent_ttft[0]
    ttft_hist = pe.get("ttft_hist")
    if ttft_hist:
        ttft_p50, ttft_p95 = _hist_quantile(ttft_hist, 0.5), _hist_quantile(ttft_hist, 0.95)
        ttft_avg = _hist_avg(ttft_hist)
        ttft_count = _num(ttft_hist.get("count"), as_int=True) or 0
        ttft_source = "histogram"
    else:
        ttft_p50, ttft_p95 = _pct_series(recent_ttft)
        ttft_avg = round(sum(recent_ttft) / len(recent_ttft), 2) if recent_ttft else None
        ttft_count = len(recent_ttft)
        ttft_source = "recent" if recent_ttft else ""

    queue_hist = pe.get("queue_hist")
    queue_p50 = _hist_quantile(queue_hist, 0.5) if queue_hist else None
    queue_p95 = _hist_quantile(queue_hist, 0.95) if queue_hist else None
    queue_avg = _hist_avg(queue_hist) if queue_hist else None
    queue_count = _num(queue_hist.get("count"), as_int=True) if queue_hist else 0
    queue_wait_now = None
    for item in live.get("queue") or []:
        if isinstance(item, dict):
            w = _num(item.get("waited_s"))
            if w is not None and (queue_wait_now is None or w > queue_wait_now):
                queue_wait_now = w

    duration_hist = pe.get("duration_hist")
    duration_avg = _hist_avg(duration_hist)
    if duration_avg is None:
        avg_from_base = _num(metrics.get("avg_latency_s"))
        if avg_from_base is not None and avg_from_base > 0:
            duration_avg = round(avg_from_base, 2)
    if duration_avg is not None and not metrics.get("avg_latency_s"):
        metrics["avg_latency_s"] = round(duration_avg, 2)

    if pe.get("has"):
        finished = dict(pe.get("finished") or {})
        finish_source = "cumulative"
    elif reqs:
        finished = {}
        for r in reqs:
            if isinstance(r, dict):
                reason = str(r.get("finish") or "unknown")
                finished[reason] = finished.get(reason, 0) + 1
        finish_source = "recent"
    else:
        finished, finish_source = {}, ""
    if finish_source:
        total_finished = sum(finished.values())
        errors = sum(v for k, v in finished.items() if k in ("error", "room"))
        length = finished.get("length", 0)
        error_rate = round(errors * 100.0 / total_finished, 1) if total_finished else None
        length_rate = round(length * 100.0 / total_finished, 1) if total_finished else None
    else:
        total_finished = None
        errors = None
        length = None
        error_rate = length_rate = None

    last_elapsed = _num(last.get("duration_s"))
    metrics["latency"] = {
        "ttft_last_s": round(ttft_last, 3) if ttft_last is not None else None,
        "ttft_p50_s": ttft_p50,
        "ttft_p95_s": ttft_p95,
        "ttft_avg_s": ttft_avg,
        "ttft_count": ttft_count,
        "ttft_source": ttft_source,
        "queue_p50_s": queue_p50,
        "queue_p95_s": queue_p95,
        "queue_avg_s": queue_avg,
        "queue_count": queue_count,
        "queue_wait_now_s": round(queue_wait_now, 1) if queue_wait_now is not None else None,
        "elapsed_last_s": last_elapsed,
        "duration_avg_s": duration_avg,
        "finish_counts": finished,
        "finish_source": finish_source,
        "finished_total": total_finished,
        "error_count": errors,
        "error_rate_pct": error_rate,
        "length_count": length,
        "length_rate_pct": length_rate,
    }
    return metrics


def engine_metrics(base_url: str, key: str = "") -> dict:
    """引擎自带的监测数据：/v1/status + /metrics 的 JSON 与 Prometheus 文本两种口径。

    - JSON 提供 experts_map、最近请求、hardware（含 PCIe 实测流量）等结构化数据；
    - Prometheus 文本补充带标签的拒绝原因、完成原因、抢占计数、专家分层累计查询与直方图分位数；
    - 老版本引擎只返回 Prometheus 时也能走通（保留旧版字段并补全新监测块）。
    """
    import json as _json
    import urllib.request

    from .engine import http_json

    result: dict = {"ok": False}
    try:
        status = http_json(f"{base_url}/v1/status", key, timeout=3)
    except Exception:      # noqa: BLE001
        return result
    result["ok"] = True
    result["status"] = status

    headers_json = {"Accept": "application/json"}
    headers_prom = {"Accept": "text/plain"}
    if key:
        for h in (headers_json, headers_prom):
            h["Authorization"] = f"Bearer {key}"
            h["x-api-key"] = key

    raw_text = ""
    try:
        req = urllib.request.Request(f"{base_url}/metrics", headers=headers_json)
        with urllib.request.urlopen(req, timeout=4) as resp:
            raw_text = resp.read().decode("utf-8", "replace")
    except Exception:      # noqa: BLE001
        raw_text = ""

    data: dict = {}
    if raw_text.lstrip().startswith("{"):
        try:
            data = _json.loads(raw_text)
        except Exception:      # noqa: BLE001
            data = {}

    prom_text = ""
    try:
        req = urllib.request.Request(f"{base_url}/metrics?format=prometheus", headers=headers_prom)
        with urllib.request.urlopen(req, timeout=4) as resp:
            got = resp.read().decode("utf-8", "replace")
        if not got.lstrip().startswith("{"):
            prom_text = got
    except Exception:      # noqa: BLE001
        prom_text = ""
    if not prom_text and raw_text and not raw_text.lstrip().startswith("{"):
        prom_text = raw_text

    series: list = []
    sums: dict = {}
    if prom_text:
        parsed = _parse_prometheus(prom_text)
        series, sums = parsed["series"], parsed["sums"]

    if data:
        live = data.get("live") or {}
        totals = data.get("totals") or {}
        engine = data.get("engine") or {}
        slots = live.get("slots") or {}
        reqs = data.get("requests") or []
        last = reqs[0] if reqs else {}
        prompt_tokens = last.get("prompt_tokens") or 0
        prompt_ms = last.get("prompt_ms") or 0
        prefill_tps = (prompt_tokens / (prompt_ms / 1000)) if prompt_ms else (live.get("prefill_tok_s_mean") or 0)
        result["raw"] = data
        result["experts_map"] = data.get("experts_map") or {}
        metrics = {
            "decode_tps": round(float(live.get("tok_s") or last.get("decode_tok_s") or 0), 1),
            "prefill_tps": round(float(prefill_tps or 0), 1),
            "running": int(slots.get("active") or 0),
            "waiting": int(slots.get("queue_depth") or live.get("queued") or 0),
            "requests_total": int(totals.get("requests") or 0),
            "gen_tokens_total": int(totals.get("written") or 0),
            "draft_ok": int(last.get("drafts_accepted") or 0),
            "draft_total": int(last.get("drafts_offered") or 0),
            "prefix_hit": round(float(last.get("hit_rate") or 0) * 100, 1),
            "expert_slots": engine.get("expert_slots"),
            "expert_total": engine.get("expert_total"),
            "max_context": engine.get("max_context"),
            "ttft_s": last.get("ttft_s"),
            "state": live.get("state") or "",
        }
        result["metrics"] = _apply_monitor_view(metrics, status, data, series)
        return result

    def g(name: str) -> float:
        return float(sums.get(f"basalt_{name}", 0.0) or 0.0)

    requests = g("request_duration_seconds_count")
    latency_sum = g("request_duration_seconds_sum")
    draft_total, draft_ok = g("draft_tokens_total"), g("draft_tokens_accepted_total")
    prefix_q, prefix_hit = g("prefix_cache_query_tokens_total"), g("prefix_cache_hit_tokens_total")
    last_t = status.get("last_timings") or {}
    decode_tps = g("decode_tokens_per_second") or float(last_t.get("predicted_per_second") or 0)
    prefill_tps = g("prefill_tokens_per_second") or float(last_t.get("prompt_per_second") or 0)
    avg_latency = round(latency_sum / requests, 2) if requests else 0
    metrics = {
        "decode_tps": round(decode_tps, 1),
        "prefill_tps": round(prefill_tps, 1),
        "idle": g("requests_running") < 1,
        "running": int(g("requests_running")),
        "waiting": int(g("requests_waiting")),
        "requests_total": int(requests),
        "avg_latency_s": avg_latency,
        "draft_total": int(draft_total),
        "draft_ok": int(draft_ok),
        "prefix_hit": round(100.0 * prefix_hit / prefix_q, 1) if prefix_q else 0,
        "gen_tokens_total": int(g("generation_tokens_total") or g("generated_tokens_total")),
        "expert_slots": int(g("expert_slots")) or None,
        "max_context": status.get("max_context") or status.get("cache_max_tokens")
        or (status.get("model") or {}).get("n_ctx"),
        "state": "",
    }
    result["metrics"] = _apply_monitor_view(metrics, status, {}, series)
    if not result.get("experts_map"):
        result["experts_map"] = {}
    return result
