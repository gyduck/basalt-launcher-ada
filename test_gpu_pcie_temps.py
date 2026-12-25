"""GPU PCIe 链路 / GPU 温度（热点、显存结温）解析自测 + 四列布局元素检查。"""
import sys
import time
from pathlib import Path

from _paths import SRC
sys.path.insert(0, str(SRC))
from launcher import telemetry as tm  # noqa: E402

PASS = 0


def check(cond, msg):
    global PASS
    if not cond:
        raise AssertionError(msg)
    PASS += 1
    print("PASS:", msg)


# ---------- 1. nvidia-smi 扩展查询：PCIe 当前/最大 代际与宽度 ----------
real_run = tm._run
ext_csv = (
    "0, NVIDIA GeForce RTX 4070 Ti SUPER, 16376, 1280, 7, 46, 38.50, 285.00, 2610, 30, 4, 4, 16, 16\n"
)
calls = []


def fake_run_ext(args, timeout=8.0):
    calls.append(args)
    return 0, ext_csv


tm._run = fake_run_ext
try:
    gpus = tm._gpu()
finally:
    tm._run = real_run
check(len(gpus) == 1, "扩展查询解析出 1 张卡")
g = gpus[0]
check("RTX 4070 Ti SUPER" in g["name"] and g["vram_total_mib"] == 16376, "基础字段解析正常")
check(g["temp_c"] == 46 and g["power_w"] == 38.5 and g["power_limit_w"] == 285.0, "温度/功耗字段解析正常")
check(g["pcie_gen"] == 4 and g["pcie_gen_max"] == 4 and g["pcie_width"] == 16 and g["pcie_width_max"] == 16,
      "PCIe 字段：当前 Gen4 ×16，最大 Gen4 ×16")
check("pcie.link.gen.current" in calls[0][1] and "pcie.link.width.max" in calls[0][1],
      "查询包含 pcie.link.gen/width 的 current 与 max")

# 空闲降速：当前 Gen1 ×16，最大 Gen4 ×16
idle_csv = "0, NVIDIA GeForce RTX 4070 Ti SUPER, 16376, 1280, 0, 38, 12.0, 285.0, 210, 30, 1, 4, 16, 16\n"
tm._run = lambda args, timeout=8.0: (0, idle_csv)
try:
    g2 = tm._gpu()[0]
finally:
    tm._run = real_run
check(g2["pcie_gen"] == 1 and g2["pcie_gen_max"] == 4 and g2["pcie_width"] == 16,
      "空闲降速场景：当前 Gen1 ×16 / 最大 Gen4 ×16 正确区分")

# 字段含 N/A（不支持）时不崩
na_csv = "0, NVIDIA GPU, 8192, 0, 0, 40, N/A, 150.0, N/A, N/A, N/A, 3, N/A, 16\n"
tm._run = lambda args, timeout=8.0: (0, na_csv)
try:
    g3 = tm._gpu()[0]
finally:
    tm._run = real_run
check(g3["pcie_gen"] == 0 and g3["pcie_width"] == 0 and g3["pcie_gen_max"] == 3 and g3["pcie_width_max"] == 16,
      "N/A 字段降级为 0，其余字段仍可解析")

# ---------- 2. 老驱动不认 PCIe 字段：自动退回基础查询 ----------
def fake_run_fallback(args, timeout=8.0):
    q = args[1] if len(args) > 1 else ""
    if "pcie.link" in q:
        return 1, "Field \"pcie.link.gen.current\" is not a valid field to query."
    return 0, "0, NVIDIA GeForce RTX 3060, 12288, 512, 3, 42, 22.0, 170.0, 1770, 25\n"


tm._run = fake_run_fallback
try:
    g4 = tm._gpu()[0]
finally:
    tm._run = real_run
check("RTX 3060" in g4["name"] and g4["pcie_gen"] == 0 and g4["pcie_width"] == 0,
      "老驱动不支持 PCIe 字段时自动退回基础查询，基础数据不丢")

# 没有任何 GPU 时返回空列表
tm._run = lambda args, timeout=8.0: (1, "NVIDIA-SMI has failed")
try:
    assert tm._gpu() == []
finally:
    tm._run = real_run
check(True, "nvidia-smi 不可用时返回空列表")

# ---------- 3. GPU 温度传感器名解析（LHM NVAPI 命名） ----------
parsed = tm._gpu_extra_from_temps({
    "GPU Core": 58.0,
    "GPU Hot Spot": 71.5,
    "GPU Memory Junction": 82.0,
    "GPU Max Operating": 95.0,
    "GPU Shutdown": 110.0,
    "GPU Slowdown": 100.0,
    "GPU Target Temperature": 84.0,
})
check(parsed["core_c"] == 58.0, "识别 GPU Core")
check(parsed["hotspot_c"] == 71.5, "识别 GPU Hot Spot（热点）")
check(parsed["mem_c"] == 82.0, "识别 GPU Memory Junction（显存结温），不会误取 Max Operating")
check(parsed["hotspot_c"] != parsed["mem_c"], "热点与显存是两个不同读数")

parsed2 = tm._gpu_extra_from_temps({"GPU Core": 45.0, "GPU Hot Spot": 0.0, "GPU Memory Junction": 0.0})
check(parsed2["core_c"] == 45.0 and parsed2["hotspot_c"] is None and parsed2["mem_c"] is None,
      "读数为 0 的传感器视为不可用；缺失项返回 None")

parsed3 = tm._gpu_extra_from_temps({"GPU Core": 45.0})
check(parsed3["core_c"] == 45.0 and parsed3["hotspot_c"] is None and parsed3["mem_c"] is None,
      "只有核心温度时其余为 None")

parsed4 = tm._gpu_extra_from_temps({})
check(parsed4 == {"core_c": None, "hotspot_c": None, "mem_c": None}, "空传感器表安全降级")

# ---------- 4. 合并到 gpus（前端直接取 g.temp_c / g.hotspot_c / g.mem_temp_c） ----------
merged = tm._merge_gpu_temps(
    [{"index": 0, "name": "RTX 4070 Ti SUPER", "temp_c": 46, "pcie_gen": 4, "pcie_width": 16}],
    [{"name": "RTX 4070 Ti SUPER", "core_c": 48.0, "hotspot_c": 63.0, "mem_c": 74.0}],
)
check(merged[0]["hotspot_c"] == 63.0 and merged[0]["mem_temp_c"] == 74.0, "热点/显存温度并入显卡数据")
check(merged[0]["temp_c"] == 46, "GPU 核心温度以 nvidia-smi 为准（非 0 时不覆盖）")

merged0 = tm._merge_gpu_temps(
    [{"index": 0, "name": "RTX 4070 Ti SUPER", "temp_c": 0}],
    [{"name": "x", "core_c": 33.0, "hotspot_c": None, "mem_c": None}],
)
check(merged0[0]["temp_c"] == 33.0 and merged0[0]["hotspot_c"] is None and merged0[0]["mem_temp_c"] is None,
      "nvidia-smi 无温度时用 LHM 核心温度兜底；缺失的热点/显存为 None")

merged_none = tm._merge_gpu_temps([{"index": 0, "temp_c": 46}], [])
check(merged_none[0]["hotspot_c"] is None and merged_none[0]["mem_temp_c"] is None,
      "没有 GPU 传感器数据时字段仍存在（None）")

# 原始缓存不被污染
cache = [{"index": 0, "temp_c": 46}]
tm._merge_gpu_temps(cache, [{"hotspot_c": 60.0}])
check("hotspot_c" not in cache[0], "合并返回副本，不改动传入对象")

# ---------- 5. snapshot 结构：包含合并后的 GPU 字段 ----------
called = {}
real_latest_gpus = tm._latest_gpus
real_latest_cpu = tm._latest_cpu_sensors
real_latest_power = tm._latest_power
tm._latest_gpus = lambda: [{"index": 0, "name": "RTX 4070 Ti SUPER", "temp_c": 46, "pcie_gen": 4,
                            "pcie_gen_max": 4, "pcie_width": 16, "pcie_width_max": 16}]
tm._latest_cpu_sensors = lambda: {"temp_c": 55.0, "temp_peak_c": 62.0, "temp_source": "LibreHardwareMonitor",
                                  "power_w": 80.0, "gpu_temps": [{"name": "x", "core_c": 48.0,
                                                                   "hotspot_c": 63.0, "mem_c": 74.0}],
                                  "gpu_temp_source": "LibreHardwareMonitor", "pending": False}
tm._latest_power = lambda gpus: {"available": True, "total_w": 130.0}
try:
    snap = tm.snapshot()
finally:
    tm._latest_gpus = real_latest_gpus
    tm._latest_cpu_sensors = real_latest_cpu
    tm._latest_power = real_latest_power
sg = snap["gpus"][0]
check(all(k in sg for k in ("pcie_gen", "pcie_gen_max", "pcie_width", "pcie_width_max",
                            "hotspot_c", "mem_temp_c", "temp_c")),
      "snapshot 的 gpus[0] 带 PCIe 与热点/显存温度字段")
check(sg["hotspot_c"] == 63.0 and sg["mem_temp_c"] == 74.0, "snapshot 已合并 GPU 热点/显存结温")
check(snap["cpu_sensors"]["gpu_temps"][0]["mem_c"] == 74.0, "cpu_sensors 携带 gpu_temps")
check(snap["cpu_sensors"]["temp_peak_c"] == 62.0, "CPU 峰值温度仍保留")

# ---------- 6. 真实加载内置 LHM（含 IsGpuEnabled）：无 NVIDIA 也不能影响 CPU 温度 ----------
t0 = time.time()
lhm = tm._load_lhm()
print(f"  [lhm] loaded in {time.time() - t0:.1f}s:", "None" if lhm is None else
      {"cpu": [str(h.HardwareType) + ":" + str(h.Name) for h in lhm["hardware"]],
       "gpu": [str(h.HardwareType) + ":" + str(h.Name) for h in lhm.get("gpu_hardware", [])]})
check(lhm is not None and isinstance(lhm.get("gpu_hardware"), list),
      "内置 LHM 开启 GPU 枚举后仍正常加载（本机无 NVIDIA，gpu_hardware 可为空）")
cpu_info = tm._read_cpu_sensors(lhm)
check(isinstance(cpu_info.get("gpu_temps"), list) and "gpu_temp_source" in cpu_info,
      "_read_cpu_sensors 返回 gpu_temps 列表与 gpu_temp_source")
check(cpu_info["temp_c"] is not None or cpu_info["temp_c"] is None, "CPU 温度读取不抛异常")
print("  [cpu_sensors] temp:", cpu_info["temp_c"], "source:", cpu_info["temp_source"],
      "| gpu_temps:", cpu_info["gpu_temps"])

# ---------- 7. 前端资源：四列布局、温度卡、PCIe 卡 ----------
html = (SRC / "web" / "index.html").read_text(encoding="utf-8")
js = (SRC / "web" / "app.js").read_text(encoding="utf-8")
css = (SRC / "web" / "style.css").read_text(encoding="utf-8")
check(html.count('class="grid4"') == 2 and 'class="grid3"' not in html.split('id="page-monitor"')[1].split("</section>")[0],
      "监测页两组卡片均为 grid4（一行四列）")
check(all(k in html for k in ("hw-temp-card", "hw-temp-title", "hw-temp-cpu", "hw-temp-gpu",
                              "hw-temp-hotspot", "hw-temp-mem", "hw-temp-foot")),
      "温度卡片含 CPU / GPU / 热点 / 显存四个独立读数框")
check("hw-cpu-temp" not in html and "hw-cpu-temp" not in js, "旧 CPU 卡片内的温度框已移除")
check(all(k in html for k in ("hw-pcie-card", "hw-pcie-list", "hw-pcie-meta", "hw-pcie-foot")),
      "PCIe 链路卡片存在")
sec = html.split('id="page-monitor"')[1].split("</section>")[0]
order_r1 = [sec.find('class="card meter cpu-card"'), sec.find('id="hw-temp-card"'),
            sec.find("内存 · DDR"), sec.find("磁盘 · SSD")]
check(all(v >= 0 for v in order_r1) and order_r1[0] < order_r1[1] < order_r1[2] < order_r1[3],
      "第一行顺序：CPU → 温度（第 2 列）→ 内存 → 磁盘")
idx_load, idx_vram, idx_pcie, idx_net = (sec.find("GPU 负载"), sec.find("GPU 显存"),
                                         sec.find("hw-pcie-card"), sec.find(">网络<"))
check(0 <= idx_load < idx_vram < idx_pcie < idx_net, "第二行顺序：GPU 负载 → GPU 显存 → PCIe → 网络（第 4 列）")
check(".grid4{display:grid;grid-template-columns:repeat(4,minmax(0,1fr))" in css, "样式定义四列网格")
check("pcieBW" in js and "pcieGTs" in js and "热点温度" in html and "显存温度" in html, "前端含 PCIe 带宽换算与热点/显存标签")

print(f"ALL {PASS} CHECKS PASSED")
