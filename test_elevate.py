"""UAC 提权重启（launcher/elevate.py）与接管等待（launcher/main.py）的单元测试。

不会真的弹 UAC 弹窗：ShellExecuteW 用假对象替换；只用临时目录/临时进程验证互斥体与等待逻辑。
"""
import ctypes
import json
import os
import subprocess
import sys
import tempfile
import time
from pathlib import Path

from _paths import SRC
sys.path.insert(0, str(SRC))

from launcher import elevate as e  # noqa: E402
from launcher import main as m  # noqa: E402
from launcher import settings as cfg  # noqa: E402

PASS = 0


def check(cond, msg):
    global PASS
    if not cond:
        raise AssertionError(msg)
    PASS += 1
    print("PASS:", msg)


# ---------- 1. 命令行构造 ----------
orig_argv = sys.argv
try:
    sys.argv = ["-c"]            # sys.argv[0] 不是 .py 文件 -> 应回落到 app.py
    cmd = e.build_command(8799, 321)
finally:
    sys.argv = orig_argv
check(cmd[0] == sys.executable and cmd[1].endswith("app.py"), "源码模式：重启 python + app.py")
check(cmd[cmd.index("--port") + 1] == "8799"
      and cmd[cmd.index("--takeover") + 1] == "321"
      and "--elevated-restart" in cmd, "命令行带 --port / --elevated-restart / --takeover")
check("--no-window" not in cmd and "--autostart" not in cmd and "--open-only" not in cmd,
      "提权重启不带无窗口 / 开机自启 / 仅开窗参数")

orig_frozen = cfg.FROZEN
try:
    cfg.FROZEN = True
    fcmd = e.build_command(9000, 42)
    check(fcmd == [sys.executable, "--port", "9000", "--elevated-restart", "--takeover", "42"],
          "打包模式：直接重启 exe，不带脚本路径")
finally:
    cfg.FROZEN = orig_frozen

dcmd = e.build_command(8799)
check(dcmd[dcmd.index("--takeover") + 1] == str(os.getpid()), "默认 takeover 为当前进程 PID")


# ---------- 2. restart_as_admin（假 ShellExecuteW，不弹 UAC） ----------
class FakeShell:
    def __init__(self, ret, last_error=0):
        self.ret = ret
        self.last_error = last_error
        self.calls = []

        def shell_execute_w(hwnd, verb, file, params, cwd, show):
            self.calls.append((hwnd, verb, file, params, cwd, show))
            ctypes.set_last_error(self.last_error)
            return self.ret

        self.ShellExecuteW = shell_execute_w


orig_windll = ctypes.WinDLL
orig_is_elevated = e.is_elevated
orig_startfile = getattr(os, "startfile", None)
try:
    # 2a 用户同意 -> 返回 > 32
    e.is_elevated = lambda: False
    fake = FakeShell(42)
    ctypes.WinDLL = lambda name, use_last_error=False, _f=fake: _f
    ok, msg, info = e.restart_as_admin(8799)
    check(ok and info.get("port") == 8799 and "管理员" in msg, "ShellExecuteW 返回 42 -> 认为已请求提权")
    hwnd, verb, file, params, cwd, show = fake.calls[0]
    check(verb == "runas" and file == cmd[0], "以 runas 谓词启动当前程序")
    check("--elevated-restart" in params and "--takeover" in params and str(os.getpid()) in params
          and "--port 8799" in params, "启动参数含 --elevated-restart / --takeover <当前 PID> / --port")
    check(cwd == str(cfg.APP_DIR) and show == 1, "工作目录为安装目录，窗口正常显示")

    # 2b 用户取消 UAC（返回 5，GetLastError 1223）
    fake = FakeShell(5, 1223)
    ctypes.WinDLL = lambda name, use_last_error=False, _f=fake: _f
    ok, msg, info = e.restart_as_admin(8799)
    check(not ok and "取消" in msg and info.get("code") == 1223, "UAC 点了「否」-> 明确返回已取消")

    # 2c 系统拒绝（返回 5，无 last error）
    fake = FakeShell(5, 0)
    ctypes.WinDLL = lambda name, use_last_error=False, _f=fake: _f
    ok, msg, info = e.restart_as_admin(8799)
    check(not ok and "失败" in msg and "拒绝" in msg, "ShellExecute 返回 5 -> 返回提权失败原因")

    # 2d 找不到程序
    fake = FakeShell(2, 0)
    ctypes.WinDLL = lambda name, use_last_error=False, _f=fake: _f
    ok, msg, info = e.restart_as_admin(8799)
    check(not ok and "找不到" in msg, "ShellExecute 返回 2 -> 找不到程序")

    # 2e 已经是管理员
    e.is_elevated = lambda: True
    fake = FakeShell(42)
    ctypes.WinDLL = lambda name, use_last_error=False, _f=fake: _f
    ok, msg, info = e.restart_as_admin(8799)
    check(not ok and "无需提权" in msg and not fake.calls, "已是管理员：直接拒绝，不再弹 UAC")

    # 2f 端口非法
    e.is_elevated = lambda: False
    ok, msg, info = e.restart_as_admin(0)
    check(not ok and "端口" in msg, "端口非法时拒绝提权")

    # 2g PawnIO 下载页（内置安装不可用时的回退）
    opened = []
    os.startfile = lambda url: opened.append(url)      # type: ignore[attr-defined]
    ok, url, err = e.open_pawnio()
    check(ok and url == e.PAWNIO_URL and opened == [e.PAWNIO_URL] and err == "",
          "open_pawnio 用默认浏览器打开 PawnIO 官方发布页")
finally:
    ctypes.WinDLL = orig_windll
    e.is_elevated = orig_is_elevated
    if orig_startfile is not None:
        os.startfile = orig_startfile      # type: ignore[attr-defined]


# ---------- 2h 内置 PawnIO 安装程序与安装状态机 ----------
exe_path, exe_err = e.pawnio_installer()
check(exe_path is not None and exe_err == "" and exe_path.is_file(),
      f"内置 PawnIO 安装程序存在且 SHA-256 校验通过: {exe_path}")
check(e.PAWNIO_VERSION == "2.2.0" and e.PAWNIO_SHA256 == "1f519a22e47187f70a1379a48ca604981c4fcf694f4e65b734aaa74a9fba3032"
      and exe_path.stat().st_size == 3410960,
      "内置 PawnIO 版本 2.2.0 / SHA-256 / 字节数记录正确")
_exe_raw = exe_path.read_bytes()
check("This installer can be redistributed unmodified.".encode("utf-16le") in _exe_raw
      and "-silent".encode("utf-16le") in _exe_raw,
      "官方安装程序自身声明可原样再分发，并带 -silent 静默参数")
check(ctypes.sizeof(e._SHELLEXECUTEINFOW) == (112 if sys.maxsize > 2**32 else 60),
      f"SHELLEXECUTEINFOW 结构体大小与本机位数一致: {ctypes.sizeof(e._SHELLEXECUTEINFOW)}")
check(e._describe_pawnio_code(0) == "PawnIO 驱动已安装"
      and "重启" in e._describe_pawnio_code(3010) and "重启" in e._describe_pawnio_code(1641)
      and "取消" in e._describe_pawnio_code(1223) and "拒绝" in e._describe_pawnio_code(5)
      and "退出码 87" in e._describe_pawnio_code(87),
      "PawnIO 安装退出码映射正确（0/3010/1641/1223/5/其他）")
for _marker in ("-install", "-silent"):
    check(_marker in e.PAWNIO_INSTALL_ARGS, f"静默安装参数含 {_marker}")

orig_run = e._run_pawnio_installer
orig_detected = e._pawnio_detected
orig_refresh = e._refresh_cpu_sensors
orig_vendor_file = e._vendor_file
orig_sha = e.PAWNIO_SHA256
refreshed = []


def reset_pawnio_state():
    e._pawnio_state.update({"state": "idle", "message": "", "code": None, "running": False, "at": 0.0})


def wait_pawnio(timeout=3.0):
    t0 = time.time()
    while time.time() - t0 < timeout:
        with e._pawnio_lock:
            if not e._pawnio_state["running"]:
                return dict(e._pawnio_state)
        time.sleep(0.02)
    raise AssertionError("PawnIO 安装线程超时未结束")


try:
    e._refresh_cpu_sensors = lambda: refreshed.append(1)

    # 成功（退出码 0）-> installed + 刷新 LHM
    reset_pawnio_state()
    refreshed.clear()
    e._pawnio_detected = lambda: False
    e._run_pawnio_installer = lambda path: (True, 0, "")
    ok, msg, info = e.install_pawnio()
    check(ok and info.get("state") == "installing" and "管理员" in msg, "install_pawnio 立即返回 installing 并带提示")
    st = wait_pawnio()
    check(st["state"] == "installed" and st["code"] == 0 and refreshed == [1],
          "退出码 0 -> installed 且触发 reset_cpu_sensors")
    check(e.pawnio_status()["installed"] is False and e.pawnio_status()["bundled"] is True,
          "pawnio_status 返回 bundled/installed 等字段")

    # 已安装时直接拒绝重复安装
    reset_pawnio_state()
    e._pawnio_detected = lambda: True
    ok, msg, info = e.install_pawnio()
    check(ok and info.get("state") == "installed" and "无需" in msg,
          "已安装 PawnIO 时 install_pawnio 直接返回无需安装")
    e._pawnio_detected = lambda: False

    # 取消 UAC
    reset_pawnio_state()
    e._run_pawnio_installer = lambda path: (False, 1223, "cancelled")
    e.install_pawnio()
    st = wait_pawnio()
    check(st["state"] == "cancelled" and st["code"] == 1223 and "取消" in st["message"],
          "UAC 取消 -> cancelled")

    # 安装程序返回错误码
    reset_pawnio_state()
    e._run_pawnio_installer = lambda path: (True, 5, "")
    e.install_pawnio()
    st = wait_pawnio()
    check(st["state"] == "error" and st["code"] == 5 and "拒绝" in st["message"],
          "退出码 5 -> error 且消息说明被拒绝")

    # 启动失败 / 超时等
    reset_pawnio_state()
    e._run_pawnio_installer = lambda path: (False, -1, "请求管理员权限失败（错误码 5）")
    e.install_pawnio()
    st = wait_pawnio()
    check(st["state"] == "error" and "错误码 5" in st["message"], "启动失败 -> error 带原因")

    # 需重启
    reset_pawnio_state()
    refreshed.clear()
    e._run_pawnio_installer = lambda path: (True, 3010, "")
    e.install_pawnio()
    st = wait_pawnio()
    check(st["state"] == "reboot" and st["code"] == 3010 and "重启" in st["message"] and refreshed == [1],
          "退出码 3010 -> reboot 且触发刷新")

    # 并发点击：安装进行中再点不会重复起线程/覆盖状态
    reset_pawnio_state()
    gate = []
    e._run_pawnio_installer = lambda path: (gate.append(1) or (True, 0, ""))
    ok1, msg1, _ = e.install_pawnio()
    time.sleep(0.15)
    # 手动模拟 running 状态检查返回值
    with e._pawnio_lock:
        e._pawnio_state.update({"state": "installing", "running": True, "message": "正在请求管理员授权并安装 PawnIO 驱动…"})
    ok2, msg2, info2 = e.install_pawnio()
    check(ok1 and ok2 and info2.get("state") == "installing" and "管理员" in msg2,
          "安装进行中重复请求返回当前 installing 状态，不重复安装")

    # 内置文件被篡改 -> 拒绝执行并回退下载页
    reset_pawnio_state()
    e._pawnio_detected = lambda: False
    e.PAWNIO_SHA256 = "0" * 64
    ok, msg, info = e.install_pawnio()
    check(not ok and info.get("fallback") is True and "校验不通过" in msg,
          "内置安装程序哈希不符时拒绝执行并标记 fallback")
    e.PAWNIO_SHA256 = orig_sha

    # 内置文件缺失 -> 回退下载页
    e._vendor_file = lambda rel: None
    ok, msg, info = e.install_pawnio()
    check(not ok and info.get("fallback") is True and "缺失" in msg,
          "内置安装程序缺失时标记 fallback")
finally:
    e._run_pawnio_installer = orig_run
    e._pawnio_detected = orig_detected
    e._refresh_cpu_sensors = orig_refresh
    e._vendor_file = orig_vendor_file
    e.PAWNIO_SHA256 = orig_sha
    reset_pawnio_state()

# 2i telemetry.reset_cpu_sensors：标记重载并刷新 driver
from launcher import telemetry as tel  # noqa: E402
orig_reload = tel._cpu_sensor.get("reload", False)
try:
    tel._cpu_sensor["reload"] = False
    tel.reset_cpu_sensors()
    check(tel._cpu_sensor["reload"] is True and "driver" in tel._cpu_sensor,
          "telemetry.reset_cpu_sensors 置 reload 标记并刷新 driver")
finally:
    tel._cpu_sensor["reload"] = orig_reload

# ---------- 3. main._wait_process_exit：真实等待子进程退出 ----------
child = subprocess.Popen([sys.executable, "-c", "import time; time.sleep(0.8)"])
t0 = time.time()
waited = m._wait_process_exit(child.pid, 5.0)
dt = time.time() - t0
child.wait(timeout=5)
check(waited is True and dt >= 0.4, f"_wait_process_exit 等到子进程退出（{dt:.2f}s）")
check(m._wait_process_exit(child.pid, 1.0) is True, "已退出的 PID 立即返回")
check(m._wait_process_exit(os.getpid(), 0.2) is True, "自身 PID 不等待（防呆）")
check(m._wait_process_exit(0, 0.1) is True, "PID 0 视为无旧实例")


# ---------- 4. 单实例互斥体：失败分支不持有句柄，释放后可重新获取 ----------
k32 = ctypes.WinDLL("kernel32", use_last_error=True)
k32.CloseHandle.argtypes = [ctypes.c_void_p]
orig_dir = cfg.APP_DIR
orig_mutex = m._MUTEX
try:
    with tempfile.TemporaryDirectory() as td:
        cfg.APP_DIR = Path(td)
        m._MUTEX = None
        first = m.acquire_single_instance()
        check(first is True and bool(m._MUTEX), "临时目录下首次获取单实例互斥体成功")
        second = m.acquire_single_instance()
        check(second is False and bool(m._MUTEX), "同进程重复获取返回 False，原句柄仍保留")
        # 模拟旧实例退出：关闭持有的句柄 -> 对象销毁 -> 可重新获取
        k32.CloseHandle(ctypes.c_void_p(m._MUTEX))
        m._MUTEX = None
        third = m.acquire_single_instance()
        check(third is True, "释放互斥体后可重新获取（提权重启接管路径）")
        if m._MUTEX:
            k32.CloseHandle(ctypes.c_void_p(m._MUTEX))
finally:
    m._MUTEX = orig_mutex
    cfg.APP_DIR = orig_dir

# ---------- 5. 源码接线：API 路由与前端入口 ----------
api_src = (SRC / "launcher" / "api.py").read_text(encoding="utf-8")
check(all(k in api_src for k in ('"/api/elevate"', '"/api/elevate/pawnio"',
                                 '"/api/elevate/pawnio/install"', '"/api/elevate/pawnio/status"',
                                 "elevate.install_pawnio()", "elevate.pawnio_status()")),
      "api.py 注册提权、PawnIO 内置安装与状态查询路由")
check("仅本机界面可安装 PawnIO 驱动" in api_src and "self._remote()" in api_src,
      "PawnIO 安装接口拒绝局域网远端调用")
check("os._exit(0)" in api_src and "elevate.restart_as_admin" in api_src,
      "提权成功后旧实例延迟退出让新实例接管")
html = (SRC / "web" / "index.html").read_text(encoding="utf-8")
check('id="hw-temp-fix"' in html and 'id="hw-power-fix"' in html,
      "温度与功耗卡片含就地操作容器")
js = (SRC / "web" / "app.js").read_text(encoding="utf-8")
check(all(k in js for k in ("requestElevate", "installPawnio", "pollPawnioInstall",
                            "openPawnioDownload", "hw-fix-elevate", "/api/elevate",
                            "/api/elevate/pawnio/install", "/api/elevate/pawnio/status",
                            "安装 PawnIO 驱动")),
      "app.js 含提权重启、内置 PawnIO 静默安装与轮询逻辑")
check("else installPawnio();" in js and 't("安装 PawnIO 驱动")' in js,
      "PawnIO 按钮点击走 installPawnio，文案为「安装 PawnIO 驱动」")
check("下载 PawnIO 驱动" not in js and "下载 PawnIO 驱动" not in html,
      "界面不再以「下载 PawnIO 驱动」为主按钮（仅在缺失回退时打开下载页）")
for _loc in ("en", "ja", "zh-TW"):
    _d = json.loads((SRC / "web" / "i18n" / f"{_loc}.json").read_text(encoding="utf-8"))
    check(all(k in _d for k in ("安装 PawnIO 驱动", "正在安装 PawnIO 驱动…", "PawnIO 驱动已安装",
                                "已取消 PawnIO 驱动安装（未同意 UAC 弹窗）", "PawnIO 驱动安装失败",
                                "内置安装程序不可用，已改为打开下载页"))
          and "下载 PawnIO 驱动" not in _d,
          f"{_loc} 字典含内置 PawnIO 安装文案且移除旧下载按钮词条")
css = (SRC / "web" / "style.css").read_text(encoding="utf-8")
check(".hw-fix" in css, "style.css 含传感器操作条样式")
check((SRC / "launcher" / "vendor" / "pawnio" / "PawnIO_setup.exe").is_file()
      and (SRC / "launcher" / "vendor" / "pawnio" / "LICENSE-PawnIO-GPL-2.0.txt").is_file(),
      "vendor/pawnio 含官方安装程序与 GPL-2.0 许可证文本")

print(f"ELEVATE TESTS PASSED ({PASS} checks)")
