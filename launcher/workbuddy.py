"""Basalt 启动器：WorkBuddy 一键接入与推荐参数预设。"""
from __future__ import annotations

import json
import os
import time
from pathlib import Path

from . import settings as cfg

# 面向 RTX 4070 Ti Super 16 GB / 64 GB DDR4 / Windows 11 的 Basalt-Ada
# 稳定性优先参数。仅在用户主动点击「套用推荐参数」时写入，且只覆盖 DEFAULTS 中已存在的键。
LOCAL_PRESET = {
    "engine_repo": "KurrynDev13/Basalt-Ada",
    "engine_auto_check": False,
    "engine_mirror": "",
    "kv": "k8v4",
    "kv_resident": 0,
    "max_context": 16384,
    "max_running": 1,
    "ple_io": "ram",
    "vram_reserve_mib": 1024,
    "ram_reserve_mib": 8192,
    "host": "127.0.0.1",
    "lan": False,
}

# 这套预设只面向目标机硬件（4070 Ti SUPER 16 GB / 64 GB 内存 / i5-12600KF 无 AVX-512）。
# 前端据此决定是否显示独立设置卡，后端据此拦截非目标机的直接调用。
PRESET_GPU_KEY = "4070 ti super"
PRESET_GPU_MIN_VRAM_MIB = 15360      # 16 GB 标称（16384 MiB），留少量余量
PRESET_MIN_RAM_GIB = 60              # 64 GB 标称（实际可用约 63.9 GiB）
PRESET_CPU_KEY = "12600kf"


def preset_eligibility(hw: dict | None) -> dict:
    """判断本机是否匹配 4070 Ti Super / 64 GB / 12600KF 这套推荐参数。

    hw 为 telemetry.snapshot() 的结果；缺项、检测失败或条件不符一律返回 eligible=False。
    返回 {eligible, reason, gpu, vram_gib, ram_gib, cpu}。
    """
    hw = hw or {}
    gpu_name = ""
    vram_mib = 0
    for g in (hw.get("gpus") or []):
        name = str(g.get("name") or "")
        if PRESET_GPU_KEY in name.lower():
            gpu_name = name
            try:
                vram_mib = int(g.get("vram_total_mib") or 0)
            except (TypeError, ValueError):
                vram_mib = 0
            break
    ram_total = (hw.get("memory") or {}).get("total") or 0
    try:
        ram_gib = round(float(ram_total) / 1024 ** 3, 1)
    except (TypeError, ValueError):
        ram_gib = 0.0
    cpu_name = str((hw.get("cpu") or {}).get("name") or "")
    features = {str(f.get("name")): bool(f.get("ok"))
                for f in ((hw.get("cpu") or {}).get("features") or [])}

    missing = []
    if not gpu_name or vram_mib < PRESET_GPU_MIN_VRAM_MIB:
        missing.append("RTX 4070 Ti SUPER 16 GB 显卡")
    if ram_gib < PRESET_MIN_RAM_GIB:
        missing.append("64 GB 内存")
    if PRESET_CPU_KEY not in cpu_name.lower():
        missing.append("i5-12600KF 处理器")
    elif not features.get("AVX2", False) or features.get("AVX-512F", True):
        missing.append("AVX2 / 无 AVX-512 指令集特征")

    eligible = not missing
    reason = (f"已匹配：{gpu_name} / {ram_gib} GB 内存 / {cpu_name}"
              if eligible else "未匹配：" + "、".join(missing))
    return {
        "eligible": eligible,
        "reason": reason,
        "gpu": gpu_name,
        "vram_gib": round(vram_mib / 1024, 1) if vram_mib else 0.0,
        "ram_gib": ram_gib,
        "cpu": cpu_name,
    }


def backup(path: Path, keep: int = 5) -> str:
    """写入前留一份带时间戳的备份，最多保留 keep 份。"""
    if not path.is_file():
        return ""
    stamp = time.strftime("%Y%m%d%H%M%S")
    dst = path.with_name(f"{path.name}.bak-{stamp}")
    dst.write_bytes(path.read_bytes())
    baks = sorted(path.parent.glob(f"{path.name}.bak-*"))
    for old in baks[:-keep]:
        try:
            old.unlink()
        except OSError:
            pass
    return str(dst)


def workbuddy_config_path() -> Path:
    """定位 WorkBuddy 自定义模型清单；兼容旧版 ~/.codebuddy/models.json。"""
    home = Path.home()
    new = home / ".workbuddy" / "models.json"
    old = home / ".codebuddy" / "models.json"
    if new.exists() or not old.exists():
        return new
    return old


def _entry_for(settings: dict, model_path: str) -> dict:
    alias = Path(model_path).stem      # 与 engine.build_config() 的 alias 保持一致
    port = int(settings.get("port") or 8080)
    key = str(settings.get("api_key") or "") if settings.get("lan") else ""
    return {
        "id": alias,
        "name": alias,
        "vendor": "Custom",
        "url": f"http://127.0.0.1:{port}/v1",
        "apiKey": key,
        "supportsToolCall": True,
        "supportsImages": True,
        "useCustomProtocol": False,
    }


def preview(settings: dict, model_path: str) -> tuple[bool, str, dict]:
    """只预览将要写入的条目，不碰任何文件。"""
    path = Path(str(model_path or "").strip())
    if not path.is_file() or path.suffix.lower() != ".basalt":
        return False, "请先选择一个有效的 .basalt 模型文件", {}
    return True, "", {
        "path": str(workbuddy_config_path()),
        "entry": _entry_for(settings, str(path)),
        "preset": {k: v for k, v in LOCAL_PRESET.items() if k in cfg.DEFAULTS},
    }


def configure(settings: dict, model_path: str) -> tuple[bool, str, dict]:
    """把当前模型注册为 WorkBuddy 自定义模型（保留原有条目，写入前备份）。"""
    ok, err, info = preview(settings, model_path)
    if not ok:
        return False, err, {}
    target = workbuddy_config_path()
    entry = info["entry"]
    raw = None
    if target.is_file():
        try:
            raw = json.loads(target.read_text(encoding="utf-8-sig"))
        except (OSError, ValueError):
            bak = backup(target)
            return False, f"已有的 models.json 无法解析，已备份到 {bak}，请手工检查", {}

    if isinstance(raw, dict) and isinstance(raw.get("models"), list):
        payload = raw
        models = payload["models"]
    elif isinstance(raw, list):
        payload = None
        models = raw
    elif raw is None:
        payload = {"models": []}
        models = payload["models"]
    else:
        bak = backup(target)
        return False, f"models.json 结构不认识，已备份到 {bak}，未做修改", {}

    replaced = False
    for i, item in enumerate(models):
        if isinstance(item, dict) and (item.get("id") == entry["id"] or item.get("name") == entry["name"]):
            models[i] = entry
            replaced = True
            break
    if not replaced:
        models.append(entry)
    if isinstance(payload, dict) and isinstance(payload.get("availableModels"), list):
        if entry["id"] not in payload["availableModels"]:
            payload["availableModels"].append(entry["id"])

    bak = backup(target)
    try:
        target.parent.mkdir(parents=True, exist_ok=True)
        tmp = target.with_name(target.name + ".tmp")
        data = payload if payload is not None else models
        tmp.write_text(json.dumps(data, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
        os.replace(tmp, target)
    except OSError as exc:
        return False, f"写入失败：{exc}", {}
    msg = ("已更新" if replaced else "已添加") + f" WorkBuddy 自定义模型 {entry['id']}；完全退出并重启 WorkBuddy 后生效"
    return True, msg, {"path": str(target), "entry": entry, "backup": bak}


def apply_preset(settings: dict) -> tuple[bool, str, dict]:
    """一键套用 4070 Ti Super / 64 GB 推荐参数（先备份 data/settings.json）。"""
    merged = dict(settings or {})
    merged.update(LOCAL_PRESET)
    bak = backup(cfg.SETTINGS_FILE)
    saved = cfg.save(merged)
    return True, "已套用 4070 Ti Super / 64 GB 推荐参数；若引擎正在运行，请重启引擎后生效", {
        "settings": saved, "backup": bak,
    }
