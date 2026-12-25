"""单实例修复验证：
1) 不同安装目录 -> 互斥体名不同（互不阻塞）
2) 互斥体被占但没有服务（残留锁/旧测试进程）-> 新实例等待约 5 秒后自行启动服务，而不是去开一个连不上的地址
3) 已有实例服务可达 -> 第二个实例快速退出(0)，不重复起服务
"""
import ctypes
import json
import os
import subprocess
import sys
import threading
import time
import urllib.request
from pathlib import Path

from _paths import SRC
sys.path.insert(0, str(SRC))
from launcher import main as m  # noqa: E402
from launcher import settings as cfg  # noqa: E402

PASS = 0


def check(cond, msg):
    global PASS
    if not cond:
        raise AssertionError(msg)
    PASS += 1
    print("PASS:", msg)


def http_state(port, timeout=1.5):
    try:
        with urllib.request.urlopen(f"http://127.0.0.1:{port}/api/state", timeout=timeout) as r:
            return r.status == 200 and json.loads(r.read().decode("utf-8")).get("ok") is True
    except Exception:
        return False


def wait_port(port, secs=15.0):
    end = time.time() + secs
    while time.time() < end:
        if http_state(port):
            return True
        time.sleep(0.3)
    return False


# ---------- 1. 互斥体按安装目录隔离 ----------
old_dir = cfg.APP_DIR
try:
    key_a = m._instance_key()
    cfg.APP_DIR = Path(r"D:\Some\Other\Install")
    key_b = m._instance_key()
finally:
    cfg.APP_DIR = old_dir
check(len(key_a) == 12 and key_a != key_b, f"互斥体名按安装目录隔离（{key_a} vs {key_b}）")
name = f"Local\\BasaltLauncher.SingleInstance.{key_a}"
h = ctypes.windll.kernel32.CreateMutexW(None, False, name)
check(bool(h) and ctypes.windll.kernel32.GetLastError() != 183, "当前无同名互斥体残留")
ctypes.windll.kernel32.CloseHandle(h)

MUTEX_NAME = name

# ---------- 2. 互斥体被占但无服务 -> 仍能自行启动 ----------
holder_code = (
    "import sys, time, ctypes\n"
    f"sys.path.insert(0, r'{SRC}')\n"
    "from launcher import main as m\n"
    "n = f'Local\\\\BasaltLauncher.SingleInstance.{m._instance_key()}'\n"
    "h = ctypes.windll.kernel32.CreateMutexW(None, False, n)\n"
    "print('HOLDING', flush=True)\n"
    "time.sleep(120)\n"
)
holder = subprocess.Popen([sys.executable, "-c", holder_code], stdout=subprocess.PIPE, text=True,
                          creationflags=subprocess.CREATE_NO_WINDOW if os.name == "nt" else 0)
try:
    line = holder.stdout.readline().strip()
    check(line == "HOLDING", "模拟残留进程已占住单实例互斥体（无 HTTP 服务）")

    port1 = 18996
    t0 = time.time()
    p = subprocess.Popen([sys.executable, str(SRC / "app.py"), "--no-window", "--port", str(port1)],
                         cwd=str(SRC), stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
                         creationflags=subprocess.CREATE_NO_WINDOW if os.name == "nt" else 0)
    try:
        ok = wait_port(port1, 20.0)
        elapsed = time.time() - t0
        check(ok, f"互斥体被占但无服务时，新实例在 {elapsed:.1f}s 后成功提供界面服务")
        log_txt = (SRC / "data" / "logs" / "launcher.log").read_text(encoding="utf-8", errors="replace")
        check("单实例标记存在但界面服务不可达" in log_txt, "日志明确记录：旧标记不可达，继续启动本实例")
    finally:
        p.terminate()
        try:
            p.wait(timeout=8)
        except subprocess.TimeoutExpired:
            p.kill()
finally:
    holder.kill()
    holder.wait(timeout=5)

# ---------- 3. 已有可达实例 -> 第二个实例快速退出，不重复起服务 ----------
port2 = 18995
first = subprocess.Popen([sys.executable, str(SRC / "app.py"), "--no-window", "--port", str(port2)],
                         cwd=str(SRC), stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
                         creationflags=subprocess.CREATE_NO_WINDOW if os.name == "nt" else 0)
try:
    check(wait_port(port2, 20.0), "首个实例正常提供界面服务")
    t0 = time.time()
    second = subprocess.run([sys.executable, str(SRC / "app.py"), "--no-window", "--port", str(port2)],
                            cwd=str(SRC), stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
                            timeout=15,
                            creationflags=subprocess.CREATE_NO_WINDOW if os.name == "nt" else 0)
    dt = time.time() - t0
    check(second.returncode == 0, f"已有可达实例时，第二个实例退出码 0（耗时 {dt:.1f}s）")
    check(dt < 6.0, "第二个实例未做 5 秒无谓等待（直接探测到可达实例）")
    check(http_state(port2), "首个实例仍在正常服务")
    log_txt = (SRC / "data" / "logs" / "launcher.log").read_text(encoding="utf-8", errors="replace")
    check(f"已有实例在运行（端口 {port2}），打开窗口" in log_txt, "日志记录复用可达实例的端口")
finally:
    first.terminate()
    try:
        first.wait(timeout=8)
    except subprocess.TimeoutExpired:
        first.kill()

# 清理测试产生的运行态文件（不含用户配置）
for f in (SRC / "data" / "ui_port",):
    try:
        f.unlink()
    except OSError:
        pass

print(f"ALL {PASS} CHECKS PASSED")
