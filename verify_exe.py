"""打包可移植 zip 并对 exe 做端到端验证（在临时目录运行，不污染用户配置）。"""
import hashlib
import json
import shutil
import subprocess
import sys
import tempfile
import time
import urllib.error
import urllib.parse
import urllib.request
import zipfile
from pathlib import Path

from _paths import OUT_DIR, SRC

EXE = SRC / "dist" / "BasaltLauncher.exe"
OUT = OUT_DIR
OUT.mkdir(parents=True, exist_ok=True)
ZIP = OUT / "BasaltLauncher-v0.3.11-ada-windows-x64.zip"

def check(cond, msg):
    if not cond:
        raise AssertionError(msg)
    print("PASS:", msg)


def kill_tree(pid):
    """PyInstaller --onefile 会起父子两个进程，必须整棵进程树结束，否则残留进程占着单实例锁。"""
    if sys.platform == "win32":
        subprocess.run(["taskkill", "/PID", str(pid), "/T", "/F"],
                       stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    else:
        try:
            proc.kill()
        except Exception:
            pass


def leftover_processes(marker):
    """列出命令行里带指定临时目录标记的残留启动器进程。"""
    if sys.platform != "win32":
        return []
    out = subprocess.run(
        ["powershell", "-NoProfile", "-Command",
         "Get-CimInstance Win32_Process -Filter \"Name='BasaltLauncher.exe'\" | "
         "Select-Object -ExpandProperty CommandLine"],
        capture_output=True, text=True, timeout=30).stdout
    return [ln for ln in out.splitlines() if marker.lower() in ln.lower()]

check(EXE.is_file(), "exe 存在")
check("md-wb-config" in (SRC / "web" / "index.html").read_text(encoding="utf-8"), "前端含 WorkBuddy 一键配置卡片")
check("eng-repo" in (SRC / "web" / "app.js").read_text(encoding="utf-8"), "前端含更新源切换逻辑")
check("hw-power-card" in (SRC / "web" / "index.html").read_text(encoding="utf-8"), "前端含功耗独立显示框")
check("hw-power-kwh" in (SRC / "web" / "app.js").read_text(encoding="utf-8"), "前端含累计电量渲染逻辑")
check(all(k in (SRC / "web" / "index.html").read_text(encoding="utf-8")
          for k in ("hw-power-cpu", "ov-cpu-flags", "hw-temp-card", "hw-temp-title", "hw-temp-cpu",
                    "hw-temp-gpu", "hw-temp-hotspot", "hw-temp-mem", "hw-temp-foot",
                    "hw-pcie-card", "hw-pcie-list", "hw-pcie-foot")),
      "前端含 CPU 功耗框、指令集标签、温度卡片（CPU/GPU/热点/显存）与 PCIe 卡片")
check((SRC / "web" / "index.html").read_text(encoding="utf-8").count('class="grid4"') == 2,
      "监测页两组卡片均为一行四列")
_ov_html = (SRC / "web" / "index.html").read_text(encoding="utf-8")
_ov_part = _ov_html[_ov_html.find('id="page-overview"'):_ov_html.find('id="page-engines"')]
_ov_hero_end = _ov_part.find('<div class="grid3">')
_ov_hero = _ov_part[:_ov_hero_end]
check(_ov_part.count('class="hero-col') == 3 and 'class="hero-col hero-res"' in _ov_hero
      and '<span>指令集</span>' in _ov_hero and '<span>显存</span>' in _ov_hero
      and '<span>内存</span>' in _ov_hero
      and _ov_hero.find('<span>指令集</span>') < _ov_hero.find('id="ov-cpu-flags"')
      and _ov_hero.find('id="ov-cpu-flags"') < _ov_hero.find('id="ov-vram-text"')
      and _ov_hero.find('id="ov-vram-text"') < _ov_hero.find('id="ov-ram-text"'),
      "指令集/显存/内存并入概览顶部卡片第三列（最右）")
check(_ov_part.find('id="ov-acc"') < _ov_part.find('id="dt-machine"')
      and _ov_part.find('id="dt-machine"') < _ov_part.find('<span>引擎日志</span>'),
      "本机卡片位于概览三张性能卡之下")
check(".hero-res .card-head" in (SRC / "web" / "style.css").read_text(encoding="utf-8"),
      "样式含顶部卡片第三列紧凑间距")
_md_part = _ov_html[_ov_html.find('id="page-models"'):_ov_html.find('id="page-run"')]
check('hot-list' not in _ov_part and 'id="hot-list"' in _md_part
      and _md_part.find('id="hot-list"') < _md_part.find('<span>已导入的模型</span>'),
      "热门模型卡片位于模型管理页、已导入模型卡片之上")
check('id="hw-cpu-flags"' not in _ov_html, "监测页 CPU 卡片已移除指令集标签")
_sec = _ov_html[_ov_html.find('id="page-monitor"'):_ov_html.find('id="page-settings"')]
check(0 <= _sec.find('id="hw-power-card"') < _sec.find('<span>Basalt 引擎</span>')
      and _sec.rfind('class="grid4"') < _sec.find('id="hw-power-card"'),
      "监测页功耗栏位于 Basalt 引擎栏正上方（两行四列之后）")
check("cpuTempHint" in (SRC / "web" / "app.js").read_text(encoding="utf-8"), "前端含 CPU 传感器提示逻辑")
check(all(k in (SRC / "web" / "app.js").read_text(encoding="utf-8")
          for k in ("pcieBW", "pcieGTs", "#hw-temp-hotspot", "#hw-pcie-list")),
      "前端含 PCIe 带宽换算与热点/显存渲染逻辑")
_appj = (SRC / "web" / "app.js").read_text(encoding="utf-8")
check('tempTitle.textContent = "温度"' in _appj, "温度卡片标题统一为「温度」")
check(all(k in _appj for k in ("ensureHwTips", "showHwTip", "hideHwTip")),
      "前端含监测页悬停说明逻辑")
_appc = (SRC / "web" / "style.css").read_text(encoding="utf-8")
check("#page-monitor .card.meter.has-tip > .meter-foot{display:none}" in _appc and ".hw-tip-pop" in _appc,
      "样式默认收起监测页说明并含悬停浮层样式")
check("hw-tip-btn" not in _appj and "hw-tip-btn" not in _appc, "说明浮层不再显示 ? 标记")
check("renderIsaTags" in _appj and "ov-cpu-flags" in _appj, "前端在概览页渲染指令集标签")
_appjh = (SRC / "web" / "app.js").read_text(encoding="utf-8")
_appidx = (SRC / "web" / "index.html").read_text(encoding="utf-8")
check(all(k in _appidx for k in ("md-dsh-config", "md-dsh-copy", "md-dsh-detect", "md-dsh-state")),
      "前端模型页含 DeepSeek Harness 配置入口")
check('<h3 class="sub-head"><span>WorkBuddy</span></h3>' in _appidx
      and '<h3 class="sub-head"><span>DeepSeek Harness</span>' in _appidx
      and ".sub-head{" in _appc,
      "「一键配置」内 WorkBuddy 与 DeepSeek Harness 均为统一的二级标题")
check('id="preset-4070-card" hidden' in _appidx and "loadPresetEligibility" in _appjh
      and '"/api/preset/eligible"' in _appjh
      and "def preset_eligibility" in (SRC / "launcher" / "workbuddy.py").read_text(encoding="utf-8"),
      "推荐参数为独立隐藏卡片，前后端按硬件自动检测")
check("loadHarnessStatus" in _appjh and "/api/harness/configure" in _appjh
      and "/api/harness/preview" in _appjh, "前端含 DeepSeek Harness 检测/配置/复制逻辑")
_harn_src = SRC / "launcher" / "harness.py"
check(_harn_src.is_file() and "llm-pi-ai" in _harn_src.read_text(encoding="utf-8")
      and "basalt-local" in _harn_src.read_text(encoding="utf-8"),
      "后端含 DeepSeek Harness 配置模块（llm-pi-ai / basalt-local）")
vendor = SRC / "launcher" / "vendor"
check((vendor / "LibreHardwareMonitorLib.dll").is_file() and (vendor / "System.Management.dll").is_file(),
      "源码含内置传感器库（LibreHardwareMonitor 0.9.6 + System.Management）")
check(len(list(vendor.glob("*.dll"))) == 14, f"vendor 目录 DLL 数量正确: {len(list(vendor.glob('*.dll')))}")
_pawnio_exe = vendor / "pawnio" / "PawnIO_setup.exe"
check(_pawnio_exe.is_file()
      and hashlib.sha256(_pawnio_exe.read_bytes()).hexdigest()
      == "1f519a22e47187f70a1379a48ca604981c4fcf694f4e65b734aaa74a9fba3032"
      and _pawnio_exe.stat().st_size == 3410960,
      "源码含官方 PawnIO 2.2.0 安装程序（SHA-256 与字节数一致）")
check((vendor / "pawnio" / "LICENSE-PawnIO-GPL-2.0.txt").is_file()
      and (vendor / "pawnio" / "README.txt").is_file(),
      "vendor/pawnio 含 GPL-2.0 许可证与来源说明")
check(all(k in _appjh for k in ("installPawnio", "pollPawnioInstall", "/api/elevate/pawnio/install",
                                "/api/elevate/pawnio/status", "安装 PawnIO 驱动"))
      and "下载 PawnIO 驱动" not in _appjh,
      "前端含内置 PawnIO 安装/轮询逻辑，不再以「下载 PawnIO 驱动」为主按钮")

# 打包：BasaltLauncher/ 下 exe + 空 data/ + 空 engines/
with zipfile.ZipFile(ZIP, "w", zipfile.ZIP_DEFLATED, compresslevel=9) as zf:
    zf.write(EXE, "BasaltLauncher/BasaltLauncher.exe")
    zf.writestr("BasaltLauncher/data/", "")
    zf.writestr("BasaltLauncher/engines/", "")
with zipfile.ZipFile(ZIP) as zf:
    names = zf.namelist()
check("BasaltLauncher/BasaltLauncher.exe" in names and "BasaltLauncher/data/" in names
      and "BasaltLauncher/engines/" in names, "zip 目录结构完整")
print("ZIP:", ZIP, f"{ZIP.stat().st_size / 2**20:.1f} MB")

# 端到端：解压并启动 exe
port = 18998
with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as td:
    with zipfile.ZipFile(ZIP) as zf:
        zf.extractall(td)
    app = Path(td) / "BasaltLauncher" / "BasaltLauncher.exe"
    proc = subprocess.Popen([str(app), "--no-window", "--port", str(port)], cwd=str(app.parent))
    try:
        base = f"http://127.0.0.1:{port}"
        ok = False
        for _ in range(100):
            try:
                with urllib.request.urlopen(base + "/api/engines", timeout=1) as r:
                    d = json.loads(r.read().decode("utf-8"))
                ok = True
                break
            except Exception:
                if proc.poll() is not None:
                    raise AssertionError(f"exe 提前退出，code={proc.returncode}")
                time.sleep(0.2)
        check(ok, "打包版 exe 成功启动 HTTP 服务")
        check(d["ok"] and any(x["repo"] == "KurrynDev13/Basalt-Ada" for x in d["repos"]),
              "打包版 /api/engines 返回 Basalt-Ada 预设")
        check(d["repo"] == "jesdga95/basalt", "打包版默认更新源为上游，未绑定目标机配置")

        model = Path(td) / "Qwen4-35B-A3B-NVFP4.basalt"
        model.write_bytes(b"dummy")
        with urllib.request.urlopen(base + "/api/workbuddy/preview?model=" + urllib.parse.quote(str(model)),
                                    timeout=5) as r:
            prev = json.loads(r.read().decode("utf-8"))
        check(prev["ok"] and prev["entry"]["id"] == "Qwen4-35B-A3B-NVFP4",
              "打包版 /api/workbuddy/preview 正常")
        with urllib.request.urlopen(base + "/api/harness/status", timeout=5) as r:
            hst = json.loads(r.read().decode("utf-8"))
        check(hst.get("ok") and all(k in hst for k in ("installed", "home", "profile", "profiles",
                                                       "config_path", "provider_id", "configured")),
              "打包版 /api/harness/status 正常")
        with urllib.request.urlopen(base + "/api/harness/preview?model=" + urllib.parse.quote(str(model)),
                                    timeout=5) as r:
            hpv = json.loads(r.read().decode("utf-8"))
        check(hpv.get("ok") and "- id: llm-pi-ai" in hpv.get("yaml", "")
              and "basalt-local:" in hpv.get("yaml", "")
              and "api: openai-completions" in hpv.get("yaml", "")
              and "- id: Qwen4-35B-A3B-NVFP4" in hpv.get("yaml", ""),
              "打包版 /api/harness/preview 生成 llm-pi-ai 配置")
        with urllib.request.urlopen(base + "/api/elevate/pawnio/status", timeout=5) as r:
            pstat = json.loads(r.read().decode("utf-8"))
        check(pstat.get("ok") is True and pstat.get("bundled") is True
              and pstat.get("version") == "2.2.0"
              and pstat.get("sha256") == "1f519a22e47187f70a1379a48ca604981c4fcf694f4e65b734aaa74a9fba3032"
              and pstat.get("bundle_error") == "" and isinstance(pstat.get("installed"), bool)
              and isinstance(pstat.get("elevated"), bool) and "state" in pstat,
              "打包版 /api/elevate/pawnio/status 正常：内嵌的 PawnIO 安装程序解包后 SHA-256 校验通过")

        with urllib.request.urlopen(base + "/", timeout=5) as r:
            html = r.read().decode("utf-8")
        check("md-wb-config" in html and "eng-repo" in html, "打包版内嵌前端资源为改造后版本")
        check(all(k in html for k in ("md-dsh-config", "md-dsh-copy", "md-dsh-detect", "md-dsh-state")),
              "打包版含 DeepSeek Harness 配置入口 HTML")
        check("hw-power-card" in html and "hw-power-kwh" in html, "打包版含功耗独立显示框 HTML")
        check(all(k in html for k in ("hw-power-cpu", "ov-cpu-flags", "hw-temp-card", "hw-temp-cpu",
                                      "hw-temp-gpu", "hw-temp-hotspot", "hw-temp-mem",
                                      "hw-pcie-card", "hw-pcie-list")),
              "打包版含温度卡片（CPU/GPU/热点/显存）与 PCIe 卡片 HTML")
        check(html.count('class="grid4"') == 2, "打包版监测页为一行四列布局")
        _sec = html[html.find('id="page-monitor"'):html.find('id="page-settings"')]
        check(0 <= _sec.find('id="hw-power-card"') < _sec.find('id="ens-state"')
              and _sec.rfind('class="grid4"') < _sec.find('id="hw-power-card"'),
              "打包版监测页功耗栏位于 Basalt 引擎栏正上方")
        _ovp = html[html.find('id="page-overview"'):html.find('id="page-engines"')]
        _ovp_hero = _ovp[:_ovp.find('<div class="grid3">')]
        check(_ovp.count('class="hero-col') == 3 and 'class="hero-col hero-res"' in _ovp_hero
              and '<span>指令集</span>' in _ovp_hero and '<span>显存</span>' in _ovp_hero
              and '<span>内存</span>' in _ovp_hero
              and _ovp_hero.find('id="ov-cpu-flags"') < _ovp_hero.find('id="ov-vram-text"')
              and _ovp_hero.find('id="ov-vram-text"') < _ovp_hero.find('id="ov-ram-text"'),
              "打包版指令集/显存/内存并入概览顶部卡片第三列")
        check(_ovp.find('id="ov-acc"') < _ovp.find('id="dt-machine"')
              and _ovp.find('id="dt-machine"') < _ovp.find('<span>引擎日志</span>'),
              "打包版本机卡片位于概览三张性能卡之下")
        _mdp = html[html.find('id="page-models"'):html.find('id="page-run"')]
        check('hot-list' not in _ovp and 'id="hot-list"' in _mdp
              and _mdp.find('id="hot-list"') < _mdp.find('<span>已导入的模型</span>'),
              "打包版热门模型位于模型管理页、已导入模型卡片之上")

        with urllib.request.urlopen(base + "/app.js", timeout=5) as r:
            js = r.read().decode("utf-8")
        check("md-preset-apply" in js and "#eng-repo-custom" in js, "打包版内嵌 app.js 为改造后版本")
        check("hw-power-kwh" in js and "power-chart" in js, "打包版含功耗渲染与曲线逻辑")
        check("cpuTempHint" in js and "hw-temp-cpu" in js and "hw-temp-hotspot" in js
              and "hw-power-cpu" in js, "打包版 app.js 含温度/热点/CPU 功耗渲染")
        check("pcieBW" in js and "#hw-pcie-list" in js and "pcie_gen" in js,
              "打包版 app.js 含 PCIe 链路渲染与带宽换算")
        css = urllib.request.urlopen(base + "/style.css", timeout=5).read().decode("utf-8")
        check(".grid4{display:grid;grid-template-columns:repeat(4,minmax(0,1fr))" in css
              and ".temp-card .temp-grid" in css, "打包版 style.css 含四列网格与温度卡片样式")
        check(".hw-tip-pop" in css and "#page-monitor .card.meter.has-tip > .meter-foot{display:none}" in css,
              "打包版 style.css 含悬停说明浮层与收起规则")
        check(".ov-cpu-flags" in css, "打包版 style.css 含概览指令集样式")
        check("renderIsaTags" in js, "打包版 app.js 含概览指令集渲染函数")
        check("hw-temp-fix" in html and "hw-power-fix" in html,
              "打包版温度/功耗卡片含传感器条件操作区")
        check(all(k in js for k in ("requestElevate", "installPawnio", "pollPawnioInstall",
                                    "openPawnioDownload", "renderHwFix",
                                    "hw-fix-elevate", "/api/elevate", "/api/elevate/pawnio",
                                    "/api/elevate/pawnio/install", "/api/elevate/pawnio/status",
                                    "安装 PawnIO 驱动")),
              "打包版 app.js 含 UAC 提权重启与内置 PawnIO 静默安装/轮询逻辑")
        check(".hw-fix" in css and ".hw-fix .hw-fix-tip" in css,
              "打包版 style.css 含传感器操作条样式")
        check("loadHarnessStatus" in js and "#md-dsh-config" in js and "/api/harness/configure" in js,
              "打包版 app.js 含 DeepSeek Harness 配置逻辑")
        check("ensureHwTips" in js and "showHwTip" in js and 'tempTitle.textContent = "温度"' in js,
              "打包版 app.js 含悬停说明逻辑且温度标题固定为「温度」")
        check("hw-tip-btn" not in js and "hw-tip-btn" not in css, "打包版不含 ? 标记")
        check('id="preset-4070-card" hidden' in html and "loadPresetEligibility" in js
              and '"/api/preset/eligible"' in js,
              "打包版推荐参数为默认隐藏的独立卡片，按 /api/preset/eligible 显隐")
        check(all(k in html for k in ("ens-load", "ens-kv-card", "ens-latency-card", "ens-expert-card",
                                      "exp-tier-bar", "lat-finish", "kv-refused")),
              "打包版监测页含加载进度、KV/抢占、延迟/完成质量与专家分层/PCIe 卡片 HTML")
        check(all(k in js for k in ("renderEngineKv", "renderEngineExperts", "renderEngineLatency",
                                    "ensStateLabel", "queue_p95_s", "refused_admit")) and
              all(k in css for k in (".grid2{", ".stats4{", ".tier-bar{", ".finish-chips{")),
              "打包版 app.js/style.css 含四项新增监测渲染与样式")
        with urllib.request.urlopen(base + "/i18n/en.json", timeout=5) as r:
            _en = json.loads(r.read().decode("utf-8"))
        check(len(_en) >= 840 and "KV 缓存与抢占" in _en and "专家分层与 PCIe" in _en,
              "打包版三语字典含监测页新增文案（>=840 条）")

        # CPU 传感器线程首次启动要加载内置 LHM，轮询等它出结果
        hw = None
        for _ in range(40):
            with urllib.request.urlopen(base + "/api/hw", timeout=8) as r:
                hw = json.loads(r.read().decode("utf-8"))
            if (hw.get("cpu_sensors") or {}).get("pending") is False:
                break
            time.sleep(0.4)
        check(hw["ok"] and "power" in hw, "打包版 /api/hw 返回 power 字段")
        pw = hw["power"]
        check(all(k in pw for k in ("available", "gpu_available", "cpu_available", "gpu_w", "cpu_w",
                                    "total_w", "limit_w", "kwh", "wh", "peak_w", "cards", "elapsed_s")),
              "power 结构完整（GPU/CPU 分项 + 合计 + 累计电量 + 峰值）")
        cs = hw.get("cpu_sensors") or {}
        check(all(k in cs for k in ("available", "temp_c", "temp_peak_c", "power_w", "elevated",
                                    "driver", "temp_source", "pending", "gpu_temps", "gpu_temp_source")),
              "打包版 /api/hw 返回 cpu_sensors 完整字段（含 gpu_temps）")
        check(isinstance(cs.get("gpu_temps"), list) and isinstance(cs.get("gpu_temp_source"), str),
              "打包版 /api/hw 返回 GPU 温度传感器列表与来源")
        for _g in hw.get("gpus") or []:
            check(all(k in _g for k in ("pcie_gen", "pcie_gen_max", "pcie_width", "pcie_width_max",
                                        "hotspot_c", "mem_temp_c")),
                  "打包版 /api/hw 每张显卡带 PCIe 链路与热点/显存温度字段")
        check(cs.get("pending") is False, "打包版内置 LibreHardwareMonitor 正常加载（非管理员下安全降级）")
        print("  [exe] cpu_sensors:", {k: cs.get(k) for k in
              ("available", "temp_c", "temp_source", "zone", "power_w", "elevated", "driver", "lhm")})
        cpu = hw.get("cpu") or {}
        feats = cpu.get("features") or []
        check([f.get("name") for f in feats] == ["SSE4.2", "AVX", "AVX2", "AVX-512F"],
              "打包版 /api/hw 返回指令集检测结果")
        check(isinstance(cpu.get("name"), str) and "GenuineIntel" not in cpu.get("name", "")
              and "AuthenticAMD" not in cpu.get("name", ""), f"CPU 型号为真实型号名: {cpu.get('name')}")
        print("  [exe] cpu.features:", feats)
        with urllib.request.urlopen(base + "/api/preset/eligible", timeout=5) as r:
            elig = json.loads(r.read().decode("utf-8"))
        check(elig.get("ok") and isinstance(elig.get("eligible"), bool) and "reason" in elig,
              f"打包版 /api/preset/eligible 返回判定字段（本机 eligible={elig.get('eligible')}）")
        if not elig["eligible"]:
            _req = urllib.request.Request(base + "/api/preset/apply", data=b"{}",
                                          headers={"Content-Type": "application/json"}, method="POST")
            try:
                urllib.request.urlopen(_req, timeout=5)
                raise AssertionError("非目标机不应允许套用推荐参数")
            except urllib.error.HTTPError as _e:
                check(_e.code == 403, "打包版非目标机 POST /api/preset/apply 返回 403")

        # 单实例（安装目录内）：同目录第二个 exe 应探测到可达实例并快速退出，不重复起服务
        t0 = time.time()
        second = subprocess.run([str(app), "--no-window", "--port", str(port)],
                                cwd=str(app.parent), timeout=20,
                                stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        dt = time.time() - t0
        check(second.returncode == 0 and dt < 10.0,
              f"同目录第二个实例快速复用已有实例（返回码 {second.returncode}，{dt:.1f}s）")
        with urllib.request.urlopen(base + "/api/state", timeout=5) as r:
            check(json.loads(r.read().decode("utf-8")).get("ok") is True, "首个实例仍正常服务")
        logp = app.parent / "data" / "logs" / "launcher.log"
        check(logp.exists() and logp.stat().st_size > 0, f"launcher.log 已落盘且非空（{logp.name}）")

        # 单实例（跨目录隔离）：另一套安装目录里的启动器不应被本目录实例阻塞
        app2_dir = Path(td) / "other"
        app2_dir.mkdir()
        app2 = app2_dir / "BasaltLauncher.exe"
        shutil.copy2(app, app2)
        port2 = 18999
        proc2 = subprocess.Popen([str(app2), "--no-window", "--port", str(port2)],
                                 cwd=str(app2_dir),
                                 stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        try:
            base2 = f"http://127.0.0.1:{port2}"
            ok2 = False
            for _ in range(100):
                try:
                    with urllib.request.urlopen(base2 + "/api/state", timeout=1) as r:
                        ok2 = json.loads(r.read().decode("utf-8")).get("ok") is True
                    if ok2:
                        break
                except Exception:
                    if proc2.poll() is not None:
                        raise AssertionError(f"另一目录实例提前退出，code={proc2.returncode}")
                    time.sleep(0.2)
            check(ok2, "另一安装目录的启动器独立启动成功（单实例互斥体按目录隔离）")
        finally:
            kill_tree(proc2.pid)
            try:
                proc2.wait(timeout=8)
            except subprocess.TimeoutExpired:
                pass
    finally:
        kill_tree(proc.pid)
        try:
            proc.wait(timeout=8)
        except subprocess.TimeoutExpired:
            proc.kill()
        time.sleep(0.6)
        left = leftover_processes(td)
        check(not left, f"临时目录无残留启动器进程：{left}")

print("EXE E2E VERIFICATION PASSED")
