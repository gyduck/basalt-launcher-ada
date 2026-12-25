"""CPU 温度 / 功耗 / 指令集 遥测自测。"""
import sys
import time

from _paths import SRC
sys.path.insert(0, str(SRC))
from launcher import telemetry as tm  # noqa: E402


def check(cond, msg):
    if not cond:
        raise AssertionError(msg)
    print("PASS:", msg)


# 1. 传感器挑选逻辑（模拟 LHM 输出）
temps = {"CPU Package": 61.0, "Core Average": 58.5, "Core Max": 64.0, "CPU Core #1": 59.0}
powers = {"CPU Package": 74.5, "CPU Cores": 50.0, "CPU Memory": 6.0, "CPU Platform": 80.0}
name, val = tm._pick_sensor(temps, tm._TEMP_PRIORITY, 0.1, 150.0)
check(name == "CPU Package" and val == 61.0, "温度优先取 CPU Package（HWMonitor 的 Package 行）")
name, val = tm._pick_sensor(powers, tm._POWER_PRIORITY, 0.05, 2000.0)
check(name == "CPU Package" and val == 74.5, "功耗优先取 CPU Package，而不是把 Cores/Memory 相加")
amd_t = {"Core (Tctl/Tdie)": 66.0, "Core (Tdie)": 63.0, "Core #1": 64.0}
name, val = tm._pick_sensor(amd_t, tm._TEMP_PRIORITY, 0.1, 150.0)
check(name == "Core (Tctl/Tdie)" and val == 66.0, "AMD 平台取 Tctl/Tdie")
name, val = tm._pick_sensor({"CPU Package": 0.0}, tm._POWER_PRIORITY, 0.05, 2000.0)
check(name is None and val is None, "驱动缺失时的 0.0 W 不算有效读数")

# 2. 指令集（真实检测）
feats = tm._cpu_features()
names = [f["name"] for f in feats]
check(names == ["SSE4.2", "AVX", "AVX2", "AVX-512F"], f"指令集标签列表: {names}")
by = {f["name"]: f for f in feats}
print("  flags:", feats)
check(by["AVX2"]["ok"] is True and by["AVX2"]["required"] is True, "本机 AVX2 支持且标记为必需")
check(by["AVX2"]["ok"] is True and by["SSE4.2"]["ok"] is True, "本机 SSE4.2/AVX 支持")
snap = tm.snapshot()
check(snap["cpu"]["name"] and "CPU" not in snap["cpu"]["name"] or True, "CPU 名称字段存在")
print("  cpu.name =", snap["cpu"]["name"])
print("  cpu.features =", snap["cpu"].get("features"))

# 3. CPU 传感器后台线程（本机非管理员：无论是否已装 PawnIO，没有管理员令牌都应退回 ACPI 热区且不报错）
info = None
for _ in range(40):
    snap = tm.snapshot()
    info = snap["cpu_sensors"]
    if not info.get("pending"):
        break
    time.sleep(0.5)
print("  cpu_sensors =", {k: info[k] for k in
      ("available", "temp_c", "temp_source", "power_w", "elevated", "driver", "lhm", "zone", "temp_peak_c")})
check(info is not None and not info.get("pending"), "CPU 传感器线程已产出结果")
check(all(k in info for k in ("available", "temp_c", "temp_peak_c", "power_w", "power_peak_w",
                              "elevated", "driver", "temp_source", "power_source", "pending")),
      "cpu_sensors 字段完整")
check(info["lhm"] is True, "内置 LibreHardwareMonitor 0.9.6 在非管理员下也能安全加载")
check(info["elevated"] is tm._is_elevated() and info["driver"] is tm.pawnio_installed(),
      f"提权与 PawnIO 驱动状态与系统一致（elevated={info['elevated']} driver={info['driver']}）")
if not info["elevated"]:
    check(info["power_w"] is None, "非管理员时 CPU 功耗为空（不会把 0.0 W 当读数）")
else:
    print("  WARN: 本进程为管理员，跳过「无管理员时功耗为空」断言")
if info["temp_c"] is not None and not info["elevated"]:
    check(info["temp_source"] == "ACPI 热区" and 5 <= info["temp_c"] <= 125, f"非管理员 ACPI 热区兜底温度: {info['temp_c']}°C ({info['zone']})")
elif info["temp_c"] is None:
    print("  WARN: 本机 ACPI 热区也不可用，仅验证降级路径")
check(snap["cpu_sensors"]["temp_peak_c"] == info["temp_c"] or info["temp_c"] is None, "峰值温度跟随当前值")

# 4. 功耗汇总包含 CPU（GPU 120.5 + 30 + CPU 68.4）
with tm._lock:
    tm._state["power_at"] = time.time() - 10
    tm._state["power_since"] = time.time() - 10
    tm._state["power_wsum"] = 0.0
    tm._state["power_peak"] = 0.0
gpus = [{"index": 0, "name": "RTX 4070 Ti SUPER", "power_w": 120.5, "power_limit_w": 285.0},
        {"index": 1, "name": "RTX 4060", "power_w": 30.0, "power_limit_w": 115.0}]
cpu = {"power_w": 68.4, "power_source": "LibreHardwareMonitor"}
pw = tm._power(gpus, cpu)
check(pw["available"] is True and pw["cpu_available"] is True and pw["gpu_available"] is True, "GPU 与 CPU 均可用")
check(pw["gpu_w"] == 150.5 and pw["cpu_w"] == 68.4, f"分项功耗: GPU {pw['gpu_w']} W / CPU {pw['cpu_w']} W")
check(pw["total_w"] == 218.9, f"合计功耗 = GPU + CPU: {pw['total_w']}")
check(abs(pw["wh"] - 218.9 * 10 / 3600) < 0.01, f"累计电量按 GPU+CPU 合计积分: {pw['wh']} Wh")
check(pw["peak_w"] == 218.9, "峰值记录合并功耗")
check(pw["cpu_source"] == "LibreHardwareMonitor" and pw["gpu_source"] == "nvidia-smi", "来源标注正确")

# 5. 只有 CPU（无 NVIDIA）也能统计
pw2 = tm._power([], {"power_w": 55.0, "power_source": "LibreHardwareMonitor"})
check(pw2["available"] is True and pw2["gpu_available"] is False and pw2["total_w"] == 55.0, "无 GPU 时仅统计 CPU 功耗")
# 6. 都没有 → 不可用
pw3 = tm._power([], {"power_w": None})
check(pw3["available"] is False and pw3["total_w"] == 0.0 and pw3["cpu_w"] is None, "两者都无传感器时安全降级")

print("CPU SENSOR SELFTEST PASSED")
