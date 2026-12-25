"""4070 Ti Super 推荐参数自动检测：硬件匹配条件与后端拦截测试。"""
import json
import sys
import threading
import time
import urllib.error
import urllib.request
from pathlib import Path

from _paths import SRC
sys.path.insert(0, str(SRC))
from launcher import api, settings as cfg, workbuddy as wb  # noqa: E402

GIB = 1024 ** 3


def check(cond, msg):
    if not cond:
        raise AssertionError(msg)
    print("PASS:", msg)


def hw(gpu="NVIDIA GeForce RTX 4070 Ti SUPER", vram=16384, ram_gib=64,
       cpu="Intel(R) Core(TM) i5-12600KF CPU @ 3.70GHz",
       avx2=True, avx512=False, features=True):
    return {
        "gpus": [{"name": gpu, "vram_total_mib": vram}] if gpu else [],
        "memory": {"total": int(ram_gib * GIB)},
        "cpu": {
            "name": cpu,
            "features": ([{"name": "AVX2", "ok": avx2}, {"name": "AVX-512F", "ok": avx512}]
                         if features else []),
        },
    }


r = wb.preset_eligibility(hw())
check(r["eligible"] and "已匹配" in r["reason"] and r["vram_gib"] == 16.0 and r["ram_gib"] == 64.0,
      "目标机（4070 Ti SUPER 16 GB / 64 GB / 12600KF 无 AVX-512）匹配")
check(wb.preset_eligibility(hw(gpu="NVIDIA GeForce RTX 4070 Ti Super"))["eligible"],
      "GPU 名称大小写不敏感")
check(wb.preset_eligibility(hw(ram_gib=128))["eligible"],
      "更大内存仍匹配该配置")
check(not wb.preset_eligibility(hw(gpu=""))["eligible"], "无显卡不匹配")
check(not wb.preset_eligibility(hw(gpu="NVIDIA GeForce RTX 4070 Ti"))["eligible"], "非 Super 不匹配")
check(not wb.preset_eligibility(hw(vram=8192))["eligible"], "显存不足不匹配")
check(not wb.preset_eligibility(hw(ram_gib=32))["eligible"], "内存不足不匹配")
check(not wb.preset_eligibility(hw(cpu="Intel(R) Core(TM) i7-12700K CPU @ 3.60GHz"))["eligible"],
      "CPU 型号不符不匹配")
check(not wb.preset_eligibility(hw(avx512=True))["eligible"], "带 AVX-512F 不匹配")
check(not wb.preset_eligibility(hw(avx2=False))["eligible"], "不支持 AVX2 不匹配")
check(not wb.preset_eligibility(hw(features=False))["eligible"], "指令集检测数据缺失不匹配")
check(not wb.preset_eligibility({})["eligible"], "空硬件快照不匹配")
check("64 GB 内存" in wb.preset_eligibility(hw(ram_gib=32))["reason"], "不匹配原因列出缺失项")

port = 18999
threading.Thread(target=api.serve, args=("127.0.0.1", port), daemon=True).start()
base = f"http://127.0.0.1:{port}"
for _ in range(100):
    try:
        urllib.request.urlopen(base + "/api/session", timeout=1).close()
        break
    except Exception:
        time.sleep(0.15)

with urllib.request.urlopen(base + "/api/preset/eligible", timeout=10) as resp:
    elig = json.loads(resp.read().decode("utf-8"))
check(elig.get("ok") and isinstance(elig.get("eligible"), bool) and "reason" in elig,
      f"GET /api/preset/eligible 返回判定字段（本机 eligible={elig.get('eligible')}）")

if not elig["eligible"]:
    before = cfg.SETTINGS_FILE.read_bytes() if cfg.SETTINGS_FILE.is_file() else None
    req = urllib.request.Request(base + "/api/preset/apply", data=b"{}",
                                 headers={"Content-Type": "application/json"}, method="POST")
    try:
        urllib.request.urlopen(req, timeout=10)
        raise AssertionError("非目标机调用 /api/preset/apply 应被拒绝")
    except urllib.error.HTTPError as exc:
        body = json.loads(exc.read().decode("utf-8"))
        check(exc.code == 403 and body.get("ok") is False and "未检测到" in body.get("error", ""),
              "非目标机 POST /api/preset/apply 返回 403 拒绝")
    after = cfg.SETTINGS_FILE.read_bytes() if cfg.SETTINGS_FILE.is_file() else None
    check(before == after, "被拒绝时未改动 settings.json")

index = (SRC / "web" / "index.html").read_text(encoding="utf-8")
check('id="preset-4070-card" hidden' in index and 'id="md-preset-apply"' in index
      and index.find('id="preset-4070-card"') > index.find('<span>一键配置</span>'),
      "推荐参数为「一键配置」之后的独立卡片且默认隐藏")
check("套用面向 RTX 4070 Ti Super" not in index,
      "WorkBuddy 说明已不再混入推荐参数描述")

print("PRESET ELIGIBILITY TESTS PASSED")
import os
sys.stdout.flush()
sys.stderr.flush()
os._exit(0)
