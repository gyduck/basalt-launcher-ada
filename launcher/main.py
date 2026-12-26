"""Basalt 启动器入口：起本地服务 + 打开应用窗口。"""
from __future__ import annotations

import argparse
import ctypes
import os
import socket
import sys
import time
import urllib.request
from pathlib import Path

from . import api
from . import engine as eng
from . import settings as cfg
from . import window as winmod

PORT_FILE = cfg.DATA_DIR / "ui_port"
_MUTEX = None


LOG_MAX_BYTES = 5 * 1024 * 1024
LOG_KEEP = 5


def rotate_launcher_log(path: "Path") -> None:
    """launcher.log 超阈值按大小轮转:.1… .N 顺移,最旧丢弃。修 bug 时留多份现场。"""
    try:
        if not path.exists() or path.stat().st_size < LOG_MAX_BYTES:
            return
        for i in range(LOG_KEEP - 1, 0, -1):
            src = path.with_name(path.name + "." + str(i))
            dst = path.with_name(path.name + "." + str(i + 1))
            if src.exists():
                if dst.exists():
                    dst.unlink()
                src.rename(dst)
        first = path.with_name(path.name + ".1")
        if first.exists():
            first.unlink()
        path.rename(first)
    except OSError:
        pass


def log(message: str) -> None:
    line = f"{time.strftime('%Y-%m-%d %H:%M:%S')} {message}\n"
    try:
        cfg.LOG_DIR.mkdir(parents=True, exist_ok=True)
        path = cfg.LOG_DIR / "launcher.log"
        rotate_launcher_log(path)
        fresh = not path.exists()
        with path.open("a", encoding="utf-8") as fh:
            if fresh:
                fh.write("\ufeff")      # 让记事本/PowerShell 正确识别 UTF-8
            fh.write(line)
    except OSError:
        pass


def install_exception_hooks() -> None:
    """未捕获异常(主线程与线程)落盘 launcher.log,不依赖控制台窗口。"""
    import threading
    import traceback

    def _main_hook(exc_type, exc_value, exc_tb):
        try:
            log("uncaught: " + "".join(traceback.format_exception(exc_type, exc_value, exc_tb)).strip())
        except Exception:      # noqa: BLE001
            pass
        sys.__excepthook__(exc_type, exc_value, exc_tb)

    def _thread_hook(args):
        try:
            log("uncaught in thread %s: %s" % (getattr(args.thread, "name", "?"),
                "".join(traceback.format_exception(args.except_type, args.except_value, args.except_tb)).strip()))
        except Exception:      # noqa: BLE001
            pass

    sys.excepthook = _main_hook
    threading.excepthook = _thread_hook


# ---------- 单实例 ----------
def _instance_key() -> str:
    """单实例按安装目录隔离：不同目录里的启动器互不阻塞。"""
    import hashlib
    raw = str(cfg.APP_DIR).lower().encode("utf-8", "replace")
    return hashlib.sha1(raw).hexdigest()[:12]


def acquire_single_instance() -> bool:
    """Windows 命名互斥体：同一安装目录、同一登录会话里只允许一个启动器进程。"""
    global _MUTEX
    if sys.platform != "win32":
        return True
    kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)
    kernel32.CreateMutexW.restype = ctypes.c_void_p
    kernel32.CreateMutexW.argtypes = [ctypes.c_void_p, ctypes.c_int, ctypes.c_wchar_p]
    kernel32.CloseHandle.argtypes = [ctypes.c_void_p]
    name = f"Local\\BasaltLauncher.SingleInstance.{_instance_key()}"
    handle = kernel32.CreateMutexW(None, False, name)
    already = ctypes.get_last_error() == 183      # ERROR_ALREADY_EXISTS
    if not handle or already:
        # 已存在的互斥体不归本进程持有：关掉这次拿到的句柄，
        # 别让「对象还在」误导提权重启后的接管重试（本进程若已持锁则保留 _MUTEX 不动）。
        if handle:
            kernel32.CloseHandle(handle)
        return False
    _MUTEX = handle
    return True


def _wait_process_exit(pid: int, timeout: float = 18.0) -> bool:
    """等旧实例进程真正退出（提权重启时靠它释放单实例互斥体与界面端口）。"""
    if not pid or pid == os.getpid() or sys.platform != "win32":
        return True
    kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)
    kernel32.OpenProcess.restype = ctypes.c_void_p
    kernel32.OpenProcess.argtypes = [ctypes.c_uint, ctypes.c_int, ctypes.c_uint]
    kernel32.WaitForSingleObject.restype = ctypes.c_uint
    kernel32.WaitForSingleObject.argtypes = [ctypes.c_void_p, ctypes.c_uint]
    kernel32.CloseHandle.argtypes = [ctypes.c_void_p]
    SYNCHRONIZE = 0x00100000
    handle = kernel32.OpenProcess(SYNCHRONIZE, False, int(pid))
    if not handle:
        return True      # 进程已经不在了
    try:
        return kernel32.WaitForSingleObject(handle, int(max(0.0, timeout) * 1000)) == 0
    finally:
        kernel32.CloseHandle(handle)


# ---------- 端口 ----------
def port_busy(port: int) -> bool:
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as s:
        s.settimeout(0.4)
        return s.connect_ex(("127.0.0.1", port)) == 0


def http_ok(port: int) -> bool:
    try:
        with urllib.request.urlopen(f"http://127.0.0.1:{port}/api/state", timeout=2.0) as resp:
            return resp.status == 200
    except Exception:      # noqa: BLE001
        return False


def running_port(settings: dict) -> int:
    """已有实例的端口：只返回真正能连上的那个；找不到可达实例返回 0。"""
    preferred = int(settings.get("ui_port") or 8799)
    candidates: list[int] = []
    try:
        candidates.append(int(PORT_FILE.read_text(encoding="utf-8").strip()))
    except (OSError, ValueError):
        pass
    for port in range(preferred, preferred + 12):
        if port not in candidates:
            candidates.append(port)
    for port in candidates:
        if 0 < port < 65536 and http_ok(port):
            return port
    return 0


def show_existing_window(port: int, settings: dict) -> None:
    """已有实例在跑、但还没有窗口（例如 --autostart）：按配置把界面打开。"""
    windows = winmod.app_windows(include_hidden=True)
    if windows:
        winmod.focus_window(windows[0])
        return
    mode = str((settings or {}).get("window_mode") or "webview").strip().lower()
    if mode == "none":
        return
    url = f"http://127.0.0.1:{port}/"
    if mode == "edge":
        winmod.open_edge(url, settings)
        return
    try:
        winmod.open_window(url, settings)
    except Exception as exc:      # noqa: BLE001
        log(f"窗口打开失败：{exc}，改用默认浏览器")
        winmod.open_browser(url)


def pick_ui_port(preferred: int) -> int:
    for port in range(preferred, preferred + 12):
        if not port_busy(port):
            return port
    raise SystemExit("找不到空闲端口给启动器界面")


def main(argv=None) -> int:
    global _MUTEX
    parser = argparse.ArgumentParser(description="Basalt 启动器")
    parser.add_argument("--port", type=int, default=0, help="界面服务端口（默认取设置）")
    parser.add_argument("--no-window", action="store_true", help="只起服务，不打开窗口（调试/远程用）")
    parser.add_argument("--autostart", action="store_true",
                        help="开机自启模式：窗口隐藏到系统托盘，不因缺少界面心跳而退出")
    parser.add_argument("--keep-alive", action="store_true", help="没有窗口心跳也不退出")
    parser.add_argument("--open-only", action="store_true", help="只打开已有实例的窗口")
    parser.add_argument("--elevated-restart", action="store_true",
                        help="提权重启触发：等旧实例退出后接管服务（不打开第二个界面）")
    parser.add_argument("--takeover", type=int, default=0,
                        help="提权重启时要等待退出的旧实例 PID")
    args = parser.parse_args(argv)

    if args.autostart:
        args.keep_alive = True

    winmod.enable_dpi_awareness()
    cfg.ensure_dirs()
    install_exception_hooks()
    settings = cfg.load()

    # 提权重启：旧（普通权限）实例收到 UAC 同意后会主动退出释放互斥体与端口，
    # 这里先等它真正退出；否则会误判「已有实例在跑」而把窗口开回旧实例然后自己退出。
    if args.takeover:
        waited = _wait_process_exit(args.takeover, 18.0)
        log(f"提权重启：等待旧实例 {args.takeover} 退出" + ("（已结束）" if waited else "（等待超时）"))
    first = acquire_single_instance()
    if args.elevated_restart:
        if not first:
            deadline = time.time() + 8.0
            while not first and time.time() < deadline:
                time.sleep(0.25)
                first = acquire_single_instance()
        log("提权重启：已接管单实例" if first else "提权重启：旧实例仍在运行，按已有实例处理")
    if args.open_only:
        port = args.port or running_port(settings) or int(settings.get("ui_port") or 8799)
        if not args.no_window:
            show_existing_window(port, settings)
        return 0

    if not first:
        # 互斥体存在不等于界面能用：必须探测到 HTTP 服务才复用，否则继续自己起服务。
        # （否则残留锁 / 启动中的旧实例会让新窗口打开一个连不上的地址）
        port = 0
        deadline = time.time() + 5.0
        while True:
            cand = args.port or running_port(settings)
            if cand and (not args.port or http_ok(cand)):
                port = cand
                break
            if time.time() >= deadline:
                break
            time.sleep(0.3)
        if port:
            log(f"已有实例在运行（端口 {port}），打开窗口")
            if not args.no_window:
                show_existing_window(port, settings)
            return 0
        log("单实例标记存在但界面服务不可达（残留锁或旧实例启动中），继续启动本实例")

    preferred = args.port or int(settings.get("ui_port") or 8799)
    port = pick_ui_port(preferred)
    if port != preferred:
        log(f"端口 {preferred} 被别的程序占用，界面改用 {port}")
    bind_host = "0.0.0.0" if settings.get("web_lan") else "127.0.0.1"
    api.serve(bind_host, port)
    log(f"界面监听 {bind_host}:{port}" + ("（局域网可访问，需要访问码）" if settings.get("web_lan") else ""))
    try:
        PORT_FILE.write_text(str(port), encoding="utf-8")
    except OSError:
        pass
    url = f"http://127.0.0.1:{port}/"
    log(f"启动器界面就绪：{url}")

    # 自启项跟着当前路径走一边：换目录/换 Python 后仍然有效
    if settings.get("autostart"):
        try:
            from . import autostart as _autostart
            _ok, _msg = _autostart.apply(settings)
            log(_msg)
        except Exception as exc:      # noqa: BLE001
            log(f"自启项同步失败：{exc}")

    # 启动后自动运行指定模型
    auto_model = (settings.get("auto_model") or "").strip()
    if auto_model and not eng.manager.running():
        if Path(auto_model).exists():
            ok, message = eng.manager.start(settings, auto_model)
            log(f"自动运行模型 {Path(auto_model).name}：{message}")
        else:
            log(f"自动运行模型失败：文件不存在 {auto_model}")

    window_kind = "none"
    try:
        if args.autostart:
            window_kind = winmod.open_tray(url, settings)
            if window_kind == "webview":
                log("窗口已关闭")
        elif not args.no_window:
            try:
                window_kind = winmod.open_window(url, settings)
            except Exception as exc:      # noqa: BLE001
                log(f"窗口打开失败：{exc}，改用默认浏览器")
                window_kind = winmod.open_browser(url)
            if window_kind == "webview":
                log("窗口已关闭")
            else:
                log(f"窗口已打开（{window_kind}）")

        keep_alive_mode = args.keep_alive or args.no_window or window_kind == "none"
        if window_kind != "webview":
            # Edge / 浏览器模式下只能靠页面心跳判断窗口是否关闭
            watchdog = int(settings.get("watchdog_seconds") or 0)
            if window_kind == "browser" and watchdog > 0:
                # 后台标签页的定时器会被浏览器降频到约 1 分钟一次，阈值太小会误判为关窗
                watchdog = max(watchdog, 120)
            started = time.time()
            while True:
                if api.QUIT.is_set():
                    log("收到退出请求，关闭启动器")
                    break
                time.sleep(1.0)
                if keep_alive_mode or watchdog <= 0:
                    continue
                now = time.time()
                if api.HEARTBEAT["seen"]:
                    if now - api.HEARTBEAT["t"] > watchdog:
                        # 浏览器会把隐藏页面的定时器降到每分钟甚至更慢，光看心跳会误判「窗口关了」。
                        # 只要窗口还在，就说明人没关它：刷新时间戳继续跑。
                        if winmod.app_windows():
                            api.HEARTBEAT["t"] = now
                            continue
                        log(f"窗口已关闭（心跳停了 {watchdog} 秒以上），启动器退出")
                        break
                elif now - started > max(watchdog * 3, 120):
                    if winmod.app_windows():
                        started = now
                        continue
                    log("界面一直没有连上，启动器退出")
                    break
    except KeyboardInterrupt:
        log("收到 Ctrl+C")
    finally:
        # 退出路径（关闭窗口、托盘菜单退出、Ctrl+C、窗口看门狗）都释放启动器打开的引擎。
        try:
            current = cfg.load()
        except Exception:      # noqa: BLE001
            current = settings
        if eng.manager.running():
            log("退出：停止引擎并释放大模型资源")
            eng.manager.stop(current)
    log("已退出")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
