"""以管理员身份重启启动器（Windows UAC 授权）与内置 PawnIO 驱动安装。

普通权限的进程无法在 Windows 上静默获得管理员权限（这是系统的安全边界）。
这里走标准做法：ShellExecuteW(..., "runas", ...) 触发 UAC 授权弹窗；用户点「是」后
以管理员令牌重新启动同一程序，新进程带 `--elevated-restart --takeover <旧PID>`
（见 main.py），等旧实例退出、释放单实例互斥体与端口后再接管界面服务。
用户点「否」时 ShellExecute 返回失败，旧实例继续正常运行。

PawnIO 驱动同理：官方安装程序原样内置在 launcher/vendor/pawnio/（许可证 GPL-2.0，
安装包声明可原样再分发），运行前校验 SHA-256，再以 `-install -silent` 提权运行。
"""
from __future__ import annotations

import ctypes
import hashlib
import os
import subprocess
import sys
import threading
import time
from pathlib import Path

from . import settings as cfg

PAWNIO_URL = "https://github.com/namazso/PawnIO.Setup/releases"
PAWNIO_VERSION = "2.2.0"
PAWNIO_FILE = "PawnIO_setup.exe"
PAWNIO_REL = "pawnio/" + PAWNIO_FILE
# 官方 2.2.0 安装包（GitHub Release asset digest 与本地实测一致）；换版本时同步改名/改哈希
PAWNIO_SHA256 = "1f519a22e47187f70a1379a48ca604981c4fcf694f4e65b734aaa74a9fba3032"
PAWNIO_INSTALL_ARGS = "-install -silent"
SW_SHOWNORMAL = 1
SW_HIDE = 0
SEE_MASK_NOCLOSEPROCESS = 0x00000040
SEE_MASK_NOASYNC = 0x00000100

# ShellExecuteW 返回值 <= 32 时的常见错误码（返回值本身）
_SHELL_ERRORS = {
    0: "系统资源不足",
    2: "找不到程序文件",
    3: "找不到程序路径",
    5: "系统拒绝了提权（账户可能不属于管理员组，或被组策略/安全软件拦截）",
    11: "程序文件无效",
    26: "共享冲突",
    27: "文件名不完整",
    28: "超时",
    29: "DDE 失败",
    30: "DDE 忙碌",
    31: "没有关联的程序",
}


def is_elevated() -> bool:
    """当前进程是否已带管理员令牌（也供测试与前端状态对照）。"""
    if sys.platform != "win32":
        return False
    try:
        return bool(ctypes.windll.shell32.IsUserAnAdmin())
    except Exception:      # noqa: BLE001
        return False


def _launch_target() -> tuple[str, list[str]]:
    """返回 (要启动的程序, 程序前的固定参数)。

    打包成 exe 后直接重启自己；源码模式重启 python + app.py。
    """
    if cfg.FROZEN:
        return sys.executable, []
    script = Path(sys.argv[0]).resolve() if sys.argv else cfg.APP_DIR / "app.py"
    if not script.is_file() or script.suffix.lower() != ".py":
        script = cfg.APP_DIR / "app.py"
    return sys.executable, [str(script)]


def build_command(port: int, takeover_pid: int | None = None) -> list[str]:
    """提权重启用的完整命令行（端口沿用旧实例，接管旧 PID；不传 --no-window 之类）。"""
    program, prefix = _launch_target()
    pid = os.getpid() if takeover_pid is None else int(takeover_pid)
    return [
        program,
        *prefix,
        "--port", str(int(port)),
        "--elevated-restart",
        "--takeover", str(pid),
    ]


def restart_as_admin(port: int) -> tuple[bool, str, dict]:
    """弹出 UAC 授权窗口并以管理员身份重启启动器。

    成功返回 (True, message, {"port": port})；调用方需在响应发出后退出当前实例。
    """
    if sys.platform != "win32":
        return False, "仅 Windows 支持以管理员身份重启", {}
    if is_elevated():
        return False, "当前已是管理员权限，无需提权", {"elevated": True}
    port = int(port or 0)
    if not 0 < port < 65536:
        return False, "找不到当前界面端口，无法提权重启", {}

    command = build_command(port)
    params = subprocess.list2cmdline(command[1:])
    try:
        shell32 = ctypes.WinDLL("shell32", use_last_error=True)
        shell32.ShellExecuteW.restype = ctypes.c_void_p
        shell32.ShellExecuteW.argtypes = [
            ctypes.c_void_p, ctypes.c_wchar_p, ctypes.c_wchar_p,
            ctypes.c_wchar_p, ctypes.c_wchar_p, ctypes.c_int,
        ]
        ctypes.set_last_error(0)
        raw = shell32.ShellExecuteW(None, "runas", command[0], params,
                                    str(cfg.APP_DIR), SW_SHOWNORMAL)
        value = int(raw or 0)
        last_error = ctypes.get_last_error()
    except Exception as exc:      # noqa: BLE001
        return False, f"请求管理员权限失败：{exc}", {}

    if value > 32:
        return True, "已请求管理员权限；请在系统弹窗中点击「是」，启动器将以管理员身份自动重启", {
            "port": port,
            "command": command,
        }

    code = last_error or value
    if code == 1223:
        return False, "已取消管理员授权（未同意 UAC 弹窗）", {"code": code}
    why = _SHELL_ERRORS.get(value) or _SHELL_ERRORS.get(last_error) or f"ShellExecute 返回 {value}"
    return False, f"请求管理员权限失败：{why}", {"code": code, "return": value}


def open_pawnio() -> tuple[bool, str, str]:
    """在默认浏览器打开 PawnIO 官方发布页（LHM 0.9.6 读 MSR 的驱动前置条件）。"""
    try:
        if sys.platform == "win32":
            os.startfile(PAWNIO_URL)      # noqa: S606
        else:
            import webbrowser
            if not webbrowser.open(PAWNIO_URL):
                return False, PAWNIO_URL, "无法打开浏览器"
        return True, PAWNIO_URL, ""
    except Exception as exc:      # noqa: BLE001
        return False, PAWNIO_URL, f"打开浏览器失败：{exc}"


# ---------- PawnIO 驱动：内置官方安装程序的校验与提权静默安装 ----------
def _vendor_file(rel: str) -> Path | None:
    """按打包/源码两种布局找 launcher/vendor 下的文件。"""
    base = getattr(sys, "_MEIPASS", "")
    roots: list[Path] = []
    if base:
        roots += [Path(base) / "launcher" / "vendor", Path(base) / "vendor"]
    roots.append(Path(__file__).resolve().parent / "vendor")
    for root in roots:
        cand = root / rel
        if cand.is_file():
            return cand
    return None


def _sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as fh:
        for chunk in iter(lambda: fh.read(1 << 20), b""):
            digest.update(chunk)
    return digest.hexdigest()


def pawnio_installer() -> tuple[Path | None, str]:
    """内置 PawnIO 安装程序路径；缺失或被改动时返回 (None, 原因)。"""
    path = _vendor_file(PAWNIO_REL)
    if path is None:
        return None, "内置 PawnIO 安装程序缺失"
    try:
        digest = _sha256_file(path)
    except OSError as exc:
        return None, f"读取内置 PawnIO 安装程序失败：{exc}"
    if digest.lower() != PAWNIO_SHA256.lower():
        return None, "内置 PawnIO 安装程序校验不通过（文件被修改）"
    return path, ""


def _pawnio_detected() -> bool:
    """驱动是否已安装（与监测页显示用的同一判定）。"""
    try:
        from . import telemetry
        return bool(telemetry.pawnio_installed())
    except Exception:      # noqa: BLE001
        return False


_pawnio_lock = threading.Lock()
_pawnio_state: dict = {
    "state": "idle",          # idle / installing / installed / reboot / cancelled / error
    "message": "",
    "code": None,             # 安装程序退出码（或 1223=取消 UAC）
    "running": False,
    "at": 0.0,                # 最近一次状态变化时间
}


def _set_pawnio_state(state: str, message: str, code: int | None = None,
                      running: bool = False) -> None:
    with _pawnio_lock:
        _pawnio_state.update({"state": state, "message": message, "code": code,
                              "running": running, "at": time.time()})


def pawnio_status() -> dict:
    """给前端轮询的安装状态。"""
    with _pawnio_lock:
        out = dict(_pawnio_state)
    path, err = pawnio_installer()
    out.update({
        "ok": True,
        "version": PAWNIO_VERSION,
        "sha256": PAWNIO_SHA256,
        "bundled": path is not None,
        "bundle_error": err,
        "installed": _pawnio_detected(),
        "elevated": is_elevated(),
    })
    return out


class _SHELLEXECUTEINFOW(ctypes.Structure):
    """shellapi.h 的 SHELLEXECUTEINFOW（64 位布局，ctypes 按自然对齐）。"""
    _fields_ = [
        ("cbSize", ctypes.c_ulong),
        ("fMask", ctypes.c_ulong),
        ("hwnd", ctypes.c_void_p),
        ("lpVerb", ctypes.c_wchar_p),
        ("lpFile", ctypes.c_wchar_p),
        ("lpParameters", ctypes.c_wchar_p),
        ("lpDirectory", ctypes.c_wchar_p),
        ("nShow", ctypes.c_int),
        ("hInstApp", ctypes.c_void_p),
        ("lpIDList", ctypes.c_void_p),
        ("lpClass", ctypes.c_wchar_p),
        ("hkeyClass", ctypes.c_void_p),
        ("dwHotKey", ctypes.c_ulong),
        ("hIcon", ctypes.c_void_p),
        ("hProcess", ctypes.c_void_p),
    ]


def _shell_execute_ex_runas(exe: str, params: str, cwd: str) -> tuple[bool, int, str]:
    """以 runas 启动 exe 并等它退出；返回 (已启动, 退出码, 错误)。

    UAC 弹窗由 ShellExecuteExW 触发并阻塞到用户选择；用户点「否」时
    GetLastError()==1223，返回 (False, -1, "cancelled")。
    """
    if sys.platform != "win32":
        return False, -1, "仅 Windows 支持安装 PawnIO 驱动"
    from ctypes import wintypes
    try:
        shell32 = ctypes.WinDLL("shell32", use_last_error=True)
        kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)
        shell32.ShellExecuteExW.argtypes = [ctypes.POINTER(_SHELLEXECUTEINFOW)]
        shell32.ShellExecuteExW.restype = wintypes.BOOL
        kernel32.WaitForSingleObject.argtypes = [ctypes.c_void_p, wintypes.DWORD]
        kernel32.WaitForSingleObject.restype = wintypes.DWORD
        kernel32.GetExitCodeProcess.argtypes = [ctypes.c_void_p, ctypes.POINTER(wintypes.DWORD)]
        kernel32.GetExitCodeProcess.restype = wintypes.BOOL
        kernel32.CloseHandle.argtypes = [ctypes.c_void_p]
        kernel32.CloseHandle.restype = wintypes.BOOL

        info = _SHELLEXECUTEINFOW()
        info.cbSize = ctypes.sizeof(_SHELLEXECUTEINFOW)
        info.fMask = SEE_MASK_NOCLOSEPROCESS | SEE_MASK_NOASYNC
        info.lpVerb = "runas"
        info.lpFile = exe
        info.lpParameters = params
        info.lpDirectory = cwd
        info.nShow = SW_HIDE
        ctypes.set_last_error(0)
        if not shell32.ShellExecuteExW(ctypes.byref(info)):
            err = ctypes.get_last_error()
            if err == 1223:
                return False, 1223, "cancelled"
            return False, -1, f"请求管理员权限失败（错误码 {err}）"
        if not info.hProcess:
            return False, -1, "安装程序已启动但拿不到进程句柄，无法确认安装结果"
        try:
            wait_ms = 300000
            res = kernel32.WaitForSingleObject(info.hProcess, wait_ms)
            if res == 0x102:          # WAIT_TIMEOUT
                return False, -1, "等待 PawnIO 安装完成超时"
            code = wintypes.DWORD()
            if not kernel32.GetExitCodeProcess(info.hProcess, ctypes.byref(code)):
                return False, -1, "无法读取 PawnIO 安装程序的退出码"
            return True, int(code.value), ""
        finally:
            kernel32.CloseHandle(info.hProcess)
    except Exception as exc:      # noqa: BLE001
        return False, -1, f"启动 PawnIO 安装程序失败：{exc}"


def _run_pawnio_installer(exe: Path) -> tuple[bool, int, str]:
    """运行内置安装程序：已是管理员直接起子进程；否则走 ShellExecuteExW runas。"""
    if is_elevated():
        try:
            proc = subprocess.run(
                [str(exe), "-install", "-silent"],
                cwd=str(exe.parent), capture_output=True, timeout=300,
                creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
            return True, int(proc.returncode), ""
        except Exception as exc:      # noqa: BLE001
            return False, -1, f"运行 PawnIO 安装程序失败：{exc}"
    return _shell_execute_ex_runas(str(exe), PAWNIO_INSTALL_ARGS, str(exe.parent))


def _describe_pawnio_code(code: int) -> str:
    if code == 0:
        return "PawnIO 驱动已安装"
    if code == 3010:
        return "PawnIO 已安装，需重启 Windows 后生效"
    if code == 1641:
        return "PawnIO 已安装，系统将重启后生效"
    if code == 1223:
        return "已取消 PawnIO 驱动安装（未同意 UAC 弹窗）"
    if code == 5:
        return "PawnIO 安装被拒绝（权限不足或被安全软件拦截）"
    return f"PawnIO 安装失败（退出码 {code} / 0x{code & 0xFFFFFFFF:08X}）"


def _refresh_cpu_sensors() -> None:
    """安装成功后让遥测线程重新加载 LHM（测试可替换）。"""
    try:
        from . import telemetry
        telemetry.reset_cpu_sensors()
    except Exception:      # noqa: BLE001
        pass


def _pawnio_worker(exe: Path) -> None:
    ok, code, err = _run_pawnio_installer(exe)
    if err == "cancelled" or code == 1223:
        _set_pawnio_state("cancelled", _describe_pawnio_code(1223), 1223)
        return
    if not ok:
        _set_pawnio_state("error", err or "PawnIO 驱动安装失败", code if code >= 0 else None)
        return
    if code == 0:
        _set_pawnio_state("installed", _describe_pawnio_code(0), 0)
        _refresh_cpu_sensors()
        return
    if code in (3010, 1641):
        _set_pawnio_state("reboot", _describe_pawnio_code(code), code)
        _refresh_cpu_sensors()
        return
    _set_pawnio_state("error", _describe_pawnio_code(code), code)


def install_pawnio() -> tuple[bool, str, dict]:
    """开始安装内置 PawnIO 驱动（后台线程执行，前端轮询 pawnio_status）。

    返回 (ok, message, info)。ok 表示请求已被接受（或无需安装）；
    安装结果看 info["state"] 或后续 pawnio_status()。
    """
    if sys.platform != "win32":
        return False, "仅 Windows 支持安装 PawnIO 驱动", {}
    exe, err = pawnio_installer()
    if exe is None:
        return False, err, {"fallback": True, "state": "idle"}
    if _pawnio_detected():
        _set_pawnio_state("installed", "已检测到 PawnIO 驱动，无需重复安装", 0)
        return True, "已检测到 PawnIO 驱动，无需重复安装", {"state": "installed"}
    with _pawnio_lock:
        if _pawnio_state["running"]:
            return True, _pawnio_state["message"] or "正在安装 PawnIO 驱动…", dict(_pawnio_state)
        _pawnio_state.update({
            "state": "installing",
            "message": "正在请求管理员授权并安装 PawnIO 驱动…",
            "code": None, "running": True, "at": time.time(),
        })
        state = dict(_pawnio_state)
    threading.Thread(target=_pawnio_worker, args=(exe,), daemon=True,
                     name="pawnio-install").start()
    return True, state["message"], state
