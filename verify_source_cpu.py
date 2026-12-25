"""源码模式 HTTP 验证：/api/hw 返回 cpu_sensors + 指令集，页面含新元素。"""
import json
import sys
import tempfile
import threading
import time
import urllib.error
import urllib.parse
import urllib.request
from pathlib import Path

from _paths import SRC
sys.path.insert(0, str(SRC))
from launcher import api  # noqa: E402


def check(cond, msg):
    if not cond:
        raise AssertionError(msg)
    print("PASS:", msg)


port = 18997
threading.Thread(target=api.serve, args=("127.0.0.1", port), daemon=True).start()
base = f"http://127.0.0.1:{port}"
for _ in range(100):
    try:
        urllib.request.urlopen(base + "/api/session", timeout=1).close()
        break
    except Exception:
        time.sleep(0.15)


def get(path):
    with urllib.request.urlopen(base + path, timeout=10) as r:
        return r.read().decode("utf-8")


hw = None
for _ in range(40):
    hw = json.loads(get("/api/hw"))
    if (hw.get("cpu_sensors") or {}).get("pending") is False:
        break
    time.sleep(0.4)
cs = hw.get("cpu_sensors") or {}
check(all(k in cs for k in ("available", "temp_c", "temp_peak_c", "core_max_c", "power_w", "power_peak_w",
                            "elevated", "driver", "temp_source", "power_source", "pending")),
      "GET /api/hw 返回 cpu_sensors 完整字段")
check(cs.get("pending") is False, "CPU 传感器线程完成首次采样")
print("  cpu_sensors:", {k: cs.get(k) for k in ("available", "temp_c", "temp_source", "zone", "power_w", "elevated", "driver", "lhm")})
cpu = hw.get("cpu") or {}
check(cpu.get("name") and "Family" not in cpu.get("name", ""), f"CPU 型号为真实名称: {cpu.get('name')}")
feats = cpu.get("features") or []
check([f.get("name") for f in feats] == ["SSE4.2", "AVX", "AVX2", "AVX-512F"], "指令集检测字段完整")
print("  features:", feats)
pw = hw.get("power") or {}
check(all(k in pw for k in ("gpu_available", "cpu_available", "gpu_w", "cpu_w", "total_w", "kwh")), "power 含 CPU 分项字段")

html = get("/")
check(all(k in html for k in ("hw-power-cpu", "ov-cpu-flags", "hw-temp-card", "hw-temp-title",
                              "hw-temp-cpu", "hw-temp-gpu", "hw-temp-hotspot", "hw-temp-mem",
                              "hw-pcie-card", "hw-pcie-list", "hw-pcie-foot")),
      "页面含 CPU 功耗框、指令集标签、温度卡片（CPU/GPU/热点/显存）与 PCIe 卡片")
check(html.count('class="grid4"') == 2 and 'hw-cpu-temp' not in html,
      "监测页两组卡片均为一行四列，旧 CPU 温度框已移出")
ov_part = html[html.find('id="page-overview"'):html.find('id="page-engines"')]
_hero_end = ov_part.find('<div class="grid3">')
_hero_part = ov_part[:_hero_end]
check(ov_part.count('class="hero-col') == 3 and 'class="hero-col hero-res"' in _hero_part
      and '<span>指令集</span>' in _hero_part and '<span>显存</span>' in _hero_part
      and '<span>内存</span>' in _hero_part
      and _hero_part.find('<span>指令集</span>') < _hero_part.find('id="ov-cpu-flags"')
      and _hero_part.find('id="ov-cpu-flags"') < _hero_part.find('id="ov-vram-text"')
      and _hero_part.find('id="ov-vram-text"') < _hero_part.find('id="ov-ram-text"')
      and 'id="ov-gpus"' not in _hero_part,
      "指令集/显存/内存并入顶部卡片第三列（最右）；逐卡 GPU 行已移除（与显存卡片重复，详情见「监测」页）")
check(ov_part.find('id="ov-acc"') < ov_part.find('id="dt-machine"')
      and ov_part.find('id="dt-machine"') < ov_part.find('<span>引擎日志</span>'),
      "本机卡片位于解码/预填充/投机三张卡之下、引擎日志之上")
check('hot-list' not in ov_part and 'hot-source' not in ov_part, "概览页已移除热门模型卡片")
md_part = html[html.find('id="page-models"'):html.find('id="page-run"')]
check('id="hot-list"' in md_part and md_part.find('id="hot-list"') < md_part.find('id="md-table"')
      and md_part.find('id="hot-list"') < md_part.find('<span>已导入的模型</span>'),
      "热门模型卡片位于模型管理页、已导入的模型卡片之上")
check('dt-machine' not in html[html.find('id="page-monitor"'):html.find('id="page-settings"')],
      "监测页已移除本机卡片")
check('id="hw-cpu-flags"' not in html, "监测页 CPU 卡片已移除指令集标签")
_sec = html[html.find('id="page-monitor"'):html.find('id="page-settings"')]
check(0 <= _sec.find('id="hw-power-card"') < _sec.find('<span>Basalt 引擎</span>')
      and _sec.rfind('class="grid4"') < _sec.find('id="hw-power-card"'),
      "监测页功耗栏位于 Basalt 引擎栏正上方（两行四列之后）")
check(all(k in _sec for k in ("ens-load", "ens-load-bar", "ens-kv-card", "kv-fill", "kv-refused",
                              "ens-latency-card", "lat-ttft-p95", "lat-queue-p95", "lat-finish",
                              "ens-expert-card", "exp-tier-bar", "exp-tier-legend", "exp-ram", "exp-ssd",
                              "exp-pcie", "exp-last")),
      "监测页含加载进度条、KV/抢占卡、延迟/完成质量卡、专家分层/PCIe 卡")
check(0 <= _sec.find('id="ens-state"') < _sec.find('id="ens-kv-card"') < _sec.find('id="ens-latency-card"')
      < _sec.find('id="ens-expert-card"') < _sec.find('id="exp-map"'),
      "监测页四项新增内容位于引擎卡之后、专家图之前")
js = get("/app.js")
check("cpuTempHint" in js and "cpuPowerHint" in js and "isa-tag" in js,
      "app.js 含 CPU 提示与指令集标签渲染")
check(all(k in js for k in ("renderEngineKv", "renderEngineExperts", "renderEngineLatency",
                            "ensStateLabel", "fmtSeconds", "kv-fill", "exp-tier-bar", "lat-finish",
                            "load.percent", "queue_p95_s", "refused_admit", "spill_experts")),
      "app.js 含 KV/专家分层/PCIe/延迟/加载状态的渲染与字段读取")
check("pcieBW" in js and "pcieGTs" in js and "hw-temp-hotspot" in js and "hw-pcie-list" in js,
      "app.js 含 PCIe 带宽换算与热点/显存温度渲染")
css = get("/style.css")
check(".isa-tag.on" in css and ".isa-tag.off" in css and ".grid4{display:grid;grid-template-columns:repeat(4,minmax(0,1fr))" in css
      and ".temp-card .temp-grid" in css, "style.css 含四列网格、温度卡片与指令集标签样式")
check(all(k in css for k in (".grid2{", ".stats4{", ".ens-load{", ".tier-bar{", ".tier-legend{",
                              ".finish-chips{", ".finish-chip{")),
      "style.css 含新增监测卡片的双列网格/四列统计/进度/分层条/完成原因样式")
check(all(k in cs for k in ("gpu_temps", "gpu_temp_source")), "GET /api/hw 的 cpu_sensors 含 gpu_temps 字段")
check('tempTitle.textContent = "温度"' in js and "gpuTemp !== null" not in js.split('tempTitle')[1][:160],
      "温度卡片标题统一为「温度」")
check(all(k in js for k in ("ensureHwTips", "showHwTip", "hideHwTip")),
      "app.js 含悬停说明逻辑")
check(".hw-tip-pop" in css and "#page-monitor .card.meter.has-tip > .meter-foot{display:none}" in css,
      "style.css 默认收起监测页说明并含悬停浮层样式")
check("hw-tip-btn" not in js and "hw-tip-btn" not in css, "说明浮层不再显示 ? 标记")
check("renderIsaTags" in js and "ov-cpu-flags" in js, "app.js 在概览页渲染指令集标签")
check("ov-isa-text" in js and js.count("renderMachine();") >= 1
      and js.find("renderMachine();") > js.find("function renderOverview"),
      "app.js 在概览页渲染指令集标题提示与本机卡片")
check(".ov-cpu-flags" in css and ".hero-res .card-head" in css, "style.css 含概览页指令集标签与第三列样式")

# UAC 提权重启 + PawnIO 驱动引导
check('id="hw-temp-fix"' in _sec and 'id="hw-power-fix"' in _sec
      and _sec.find('id="hw-temp-fix"') > _sec.find('id="hw-temp-foot"')
      and _sec.find('id="hw-power-fix"') > _sec.find('id="hw-power-foot"'),
      "温度与功耗卡片在脚注后带传感器条件操作区")
check(all(k in js for k in ("requestElevate", "installPawnio", "pollPawnioInstall",
                            "openPawnioDownload", "renderHwFix",
                            "hw-fix-elevate", "hw-fix-pawnio", "/api/elevate",
                            "/api/elevate/pawnio", "/api/elevate/pawnio/install",
                            "/api/elevate/pawnio/status", "以管理员身份重启", "安装 PawnIO 驱动")),
      "app.js 含以管理员身份重启、内置 PawnIO 安装/轮询与下载页回退逻辑")
check("下载 PawnIO 驱动" not in js and "else installPawnio();" in js,
      "PawnIO 按钮已改为内置安装（下载页仅作 fallback）")
check(".hw-fix" in css and ".hw-fix .hw-fix-tip" in css, "style.css 含传感器操作条样式")
for _loc in ("en", "ja", "zh-TW"):
    _d = json.loads(get(f"/i18n/{_loc}.json"))
    check(all(k in _d for k in ("以管理员身份重启", "安装 PawnIO 驱动", "正在安装 PawnIO 驱动…",
                                "PawnIO 驱动已安装", "已取消 PawnIO 驱动安装（未同意 UAC 弹窗）",
                                "PawnIO 驱动安装失败", "内置安装程序不可用，已改为打开下载页",
                                "CPU 核心温度与封装功耗需要管理员权限 + PawnIO 驱动"))
          and "下载 PawnIO 驱动" not in _d,
          f"{_loc} 字典含提权按钮、内置 PawnIO 安装与提示文案")

# 内置 PawnIO 安装程序与状态接口
_pstat = json.loads(get("/api/elevate/pawnio/status"))
check(_pstat.get("ok") is True and _pstat.get("bundled") is True
      and _pstat.get("version") == "2.2.0"
      and _pstat.get("sha256") == "1f519a22e47187f70a1379a48ca604981c4fcf694f4e65b734aaa74a9fba3032"
      and isinstance(_pstat.get("installed"), bool) and isinstance(_pstat.get("elevated"), bool)
      and "state" in _pstat and "bundle_error" in _pstat and _pstat.get("bundle_error") == "",
      "GET /api/elevate/pawnio/status 正常：内置安装程序通过 SHA-256 校验")
_api_src = (SRC / "launcher" / "api.py").read_text(encoding="utf-8")
_elev_src = (SRC / "launcher" / "elevate.py").read_text(encoding="utf-8")
_tel_src = (SRC / "launcher" / "telemetry.py").read_text(encoding="utf-8")
check('"/api/elevate/pawnio/install"' in _api_src and "仅本机界面可安装 PawnIO 驱动" in _api_src
      and "def install_pawnio" in _elev_src and "telemetry.reset_cpu_sensors" in _elev_src
      and "def reset_cpu_sensors" in _tel_src and "def pawnio_installed" in _tel_src,
      "安装接口仅限本机，安装成功后重置 CPU 传感器（重载 LHM）")

# DeepSeek Harness 配置导入
check(all(k in md_part for k in ("md-dsh-config", "md-dsh-copy", "md-dsh-detect", "md-dsh-state",
                                 "配置到 DeepSeek Harness", "复制配置 YAML")),
      "模型管理页「一键配置」含 DeepSeek Harness 区块")
check('<h3 class="sub-head"><span>WorkBuddy</span></h3>' in md_part
      and '<h3 class="sub-head"><span>DeepSeek Harness</span>' in md_part
      and ".sub-head{" in css,
      "「一键配置」内 WorkBuddy 与 DeepSeek Harness 均为统一的二级标题")
check("loadHarnessStatus" in js and "/api/harness/configure" in js and "/api/harness/preview" in js
      and "/api/harness/status" in js, "app.js 含 DeepSeek Harness 检测/配置/复制逻辑")
hst = json.loads(get("/api/harness/status"))
check(hst.get("ok") and all(k in hst for k in ("installed", "home", "profile", "profiles",
                                               "config_path", "provider_id", "configured")),
      "GET /api/harness/status 返回检测字段")
with tempfile.TemporaryDirectory() as _td:
    _model = Path(_td) / "Qwen4-35B-A3B-NVFP4.basalt"
    _model.write_bytes(b"dummy")
    _prev = json.loads(get("/api/harness/preview?model=" + urllib.parse.quote(str(_model))))
    _y = _prev.get("yaml", "")
    check(_prev.get("ok") and "- id: llm-pi-ai" in _y and "basalt-local:" in _y
          and "api: openai-completions" in _y and "baseURL: http://127.0.0.1:" in _y
          and "- id: Qwen4-35B-A3B-NVFP4" in _y,
          "GET /api/harness/preview 生成 llm-pi-ai 自定义提供商 YAML")
    _prov = json.loads(get("/api/harness/preview?model=" + urllib.parse.quote(str(_model))))
    check("provider_yaml" in _prev and "displayName:" in _prov["provider_yaml"],
          "preview 同时返回 provider 片段")
for _g in hw.get("gpus") or []:
    check(all(k in _g for k in ("pcie_gen", "pcie_gen_max", "pcie_width", "pcie_width_max",
                                "hotspot_c", "mem_temp_c")), "显卡条目带 PCIe 链路与热点/显存温度字段")

# 4070 Ti Super 推荐参数：独立卡片 + 自动检测 + 后端守护
check('id="preset-4070-card" hidden' in html and "loadPresetEligibility" in js
      and '"/api/preset/eligible"' in js,
      "前端推荐参数为独立卡片（默认隐藏）并按 /api/preset/eligible 显隐")
check("套用面向 RTX 4070 Ti Super" not in html, "WorkBuddy 说明已不含推荐参数描述")
_elig = json.loads(get("/api/preset/eligible"))
check(_elig.get("ok") and isinstance(_elig.get("eligible"), bool) and "reason" in _elig,
      f"GET /api/preset/eligible 返回判定字段（本机 eligible={_elig.get('eligible')}）")
if not _elig["eligible"]:
    _req = urllib.request.Request(base + "/api/preset/apply", data=b"{}",
                                  headers={"Content-Type": "application/json"}, method="POST")
    try:
        urllib.request.urlopen(_req, timeout=10)
        raise AssertionError("非目标机不应允许套用推荐参数")
    except urllib.error.HTTPError as _e:
        check(_e.code == 403, "非目标机 POST /api/preset/apply 返回 403")
for _loc in ("en", "ja", "zh-TW"):
    _d = json.loads((SRC / "web" / "i18n" / f"{_loc}.json").read_text(encoding="utf-8"))
    check("4070 Ti Super 推荐参数" in _d and len(_d) == 840
          and all(k in _d for k in ("KV 缓存与抢占", "专家分层与 PCIe", "延迟与完成质量",
                                      "累计 {n} 次专家查询", "KV 拒绝为引擎因 KV 池无空间拒绝请求的次数；抢占表示运行中请求的 KV 暂存到内存。")),
          f"i18n/{_loc}.json 含推荐参数与监测页新增文案（840 条）")
print("SOURCE HTTP VERIFY PASSED")
