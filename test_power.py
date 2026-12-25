"""功耗遥测自测：积分、上限、空闲/不可用分支与 snapshot 结构。"""
import sys
import time
from pathlib import Path

from _paths import SRC
sys.path.insert(0, str(SRC))
from launcher import telemetry as tm  # noqa: E402

def check(cond, msg):
    if not cond:
        raise AssertionError(msg)
    print("PASS:", msg)

# 1. 可用分支与积分（手工把上次采样时间拨到 10 秒前）
with tm._lock:
    tm._state["power_at"] = time.time() - 10
    tm._state["power_since"] = time.time() - 10
    tm._state["power_wsum"] = 0.0
    tm._state["power_peak"] = 0.0

gpus = [{"index": 0, "name": "RTX 4070 Ti SUPER", "power_w": 120.5, "power_limit_w": 285.0},
        {"index": 1, "name": "RTX 4060", "power_w": 30.0, "power_limit_w": 115.0}]
info = tm._power(gpus)
check(info["available"] is True, "检测到功耗传感器时 available=True")
check(info["total_w"] == 150.5, f"总功耗汇总正确: {info['total_w']}")
check(info["limit_w"] == 400.0, f"总上限汇总正确: {info['limit_w']}")
check(len(info["cards"]) == 2 and info["cards"][0]["power_w"] == 120.5, "每卡功耗明细正确")
check(info["peak_w"] == 150.5, f"峰值记录正确: {info['peak_w']}")
# 10 秒 × 150.5 W = 1505 W·s = 0.4179 Wh = 0.0004179 kWh
check(abs(info["wh"] - 150.5 * 10 / 3600) < 0.01, f"Wh 积分正确: {info['wh']}")
check(abs(info["kwh"] - info["wh"] / 1000) < 1e-6, f"kWh 换算正确: {info['kwh']}")
check(info["elapsed_s"] >= 10, "已运行秒数正确")

# 2. 采样间隔过长（休眠/无轮询 > 15 秒）不积分
with tm._lock:
    tm._state["power_at"] = time.time() - 3600
    before = tm._state["power_wsum"]
info2 = tm._power(gpus)
check(tm._state["power_wsum"] == before, "超长间隔不累加，避免虚增电量")

# 3. 功耗不可用（无 NVIDIA / 读不到 power.draw）
info3 = tm._power([{"index": 0, "name": "GPU", "power_w": 0.0, "power_limit_w": 0.0}])
check(info3["available"] is False and info3["total_w"] == 0.0, "无传感器时 available=False 且功耗为 0")
info4 = tm._power([])
check(info4["available"] is False and info4["cards"] == [], "无显卡时安全返回")
# 异常数值字符串不应崩溃
info5 = tm._power([{"index": 0, "power_w": "N/A", "power_limit_w": None}])
check(info5["available"] is False, "非数值功耗字段安全降级")

# 4. snapshot() 包含 power 字段且结构完整（本机无 nvidia-smi 时也不报错）
snap = tm.snapshot()
check("power" in snap and "cards" in snap["power"] and "kwh" in snap["power"], "snapshot 返回 power 字段")
print("snapshot.power =", snap["power"].get("available"), snap["power"].get("total_w"))

print("POWER SELFTEST PASSED")
import os
sys.stdout.flush()
sys.stderr.flush()
os._exit(0)
