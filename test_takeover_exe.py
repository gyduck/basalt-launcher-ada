"""提权重启的「接管」路径 E2E（不弹 UAC，用两个普通进程模拟）：

1) 旧实例 A 在跑（--no-window --port P）
2) 新实例 B 带着 `--elevated-restart --takeover <A_pid>` 启动 -> 应先等 A 退出，而不是把 A 当已有实例复用
3) 结束 A -> B 接管单实例并监听同一个端口
4) 检查 B 日志确认走了「等待旧实例 -> 已接管单实例」分支
"""
import json
import os
import shutil
import subprocess
import sys
import tempfile
import time
import urllib.request
from pathlib import Path

from _paths import SRC
EXE_SRC = SRC / "dist" / "BasaltLauncher.exe"
PORT = 18995
PASS = 0


def check(cond, msg):
    global PASS
    if not cond:
        raise AssertionError(msg)
    PASS += 1
    print("PASS:", msg)


def state_ok(port, timeout=1.5):
    try:
        with urllib.request.urlopen(f"http://127.0.0.1:{port}/api/state", timeout=timeout) as r:
            return r.status == 200 and json.loads(r.read().decode("utf-8")).get("ok") is True
    except Exception:
        return False


def wait_state(port, secs):
    end = time.time() + secs
    while time.time() < end:
        if state_ok(port):
            return True
        time.sleep(0.3)
    return False


def kill_tree(pid):
    subprocess.run(["taskkill", "/PID", str(pid), "/T", "/F"],
                   stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, timeout=20)


with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as td:
    app = Path(td) / "BasaltLauncher.exe"
    shutil.copy2(EXE_SRC, app)
    proc_a = proc_b = None
    try:
        # 1. 旧实例 A
        proc_a = subprocess.Popen([str(app), "--no-window", "--port", str(PORT)], cwd=td)
        check(wait_state(PORT, 25), "旧实例 A 启动并提供 /api/state")
        log_a = Path(td) / "data" / "logs" / "launcher.log"
        check(log_a.is_file(), "旧实例写好 data/logs/launcher.log")

        # 2. 新实例 B（模拟 UAC 同意后带参数重启）：先等 A 退出
        proc_b = subprocess.Popen(
            [str(app), "--no-window", "--port", str(PORT),
             "--elevated-restart", "--takeover", str(proc_a.pid)], cwd=td)
        time.sleep(1.5)
        check(proc_b.poll() is None, "B 在旧实例 A 还活着时保持等待，没有提前退出")

        # 3. 旧实例退出（模拟 /api/elevate 成功后旧实例 os._exit）
        kill_tree(proc_a.pid)
        proc_a.wait(timeout=15)
        took = wait_state(PORT, 20)
        check(took, "旧实例退出后，B 接管同一端口并提供 /api/state")
        check(proc_b.poll() is None, "B 仍在运行（没有被 A 的旧端口/互斥体误判为已有实例）")

        # 4. 日志确认走的是接管分支
        log_text = (Path(td) / "data" / "logs" / "launcher.log").read_text(encoding="utf-8-sig")
        check("提权重启：等待旧实例" in log_text and "（已结束）" in log_text,
              "B 等到旧实例进程真正结束")
        check("提权重启：已接管单实例" in log_text, "B 取得单实例并继续起服务（未复用旧实例）")
        check("界面就绪" in log_text, "B 的界面服务已就绪")
    finally:
        for p in (proc_b, proc_a):
            if p is not None and p.poll() is None:
                kill_tree(p.pid)
        time.sleep(0.5)
    # 清理确认
    out = subprocess.run(
        ["powershell", "-NoProfile", "-Command",
         "Get-CimInstance Win32_Process -Filter \"Name LIKE 'BasaltLauncher%'\" | "
         "Where-Object { $_.CommandLine -like '*--port 18995*' } | Select-Object -ExpandProperty ProcessId"],
        capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=20)
    left = [x for x in out.stdout.split() if x.strip().isdigit()]
    check(not left, f"测试端口 18995 无残留进程：{left}")

print(f"TAKEOVER E2E PASSED ({PASS} checks)")
