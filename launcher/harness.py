"""Basalt 启动器：DeepSeek Harness（dsh）自定义模型提供商一键导入。

DeepSeek Harness 把「哪些模型可用」写在 profile 的补丁文件
`$DSH_HOME/profiles/<profile>/cordis.patch.yml`（默认 `~/.dsh`，桌面端 profile 为
`desktop`，`dsh web` 为 `web`）。模型页里「添加自定义模型 API」写入的就是同一种
条目：

    - id: llm-pi-ai
      config:
        providers:
          <provider-id>:
            displayName: ...
            api: openai-completions
            baseURL: http://127.0.0.1:8080/v1
            models:
              - id: <模型名>

这里只改前端文件，不依赖 PyYAML：按行定位顶层条目、`providers` 段和
`basalt-local` 子块后做整块替换，保留文件里的其它条目、注释和 `!!js` 表达式。
"""
from __future__ import annotations

import os
import re
from pathlib import Path

from .workbuddy import backup

PROVIDER_ID = "basalt-local"
PROVIDER_NAME = "Basalt 本地"
PROFILE_DEFAULT = "desktop"


def dsh_home() -> Path:
    """DeepSeek Harness 的 home 目录：尊重 DSH_HOME，默认 ~/.dsh。"""
    env = os.environ.get("DSH_HOME", "").strip()
    if env:
        return Path(env).expanduser()
    return Path.home() / ".dsh"


def app_exe() -> Path:
    """Windows 桌面端默认安装位置（仅用于判断是否安装）。"""
    local = os.environ.get("LOCALAPPDATA", "").strip()
    base = Path(local) if local else Path.home() / "AppData" / "Local"
    return base / "Programs" / "DeepSeek Harness" / "DeepSeek Harness.exe"


def profiles() -> list[str]:
    pd = dsh_home() / "profiles"
    if not pd.is_dir():
        return []
    try:
        return sorted(p.name for p in pd.iterdir() if p.is_dir())
    except OSError:
        return []


def pick_profile() -> str:
    """桌面端用 desktop，命令行 `dsh web` 用 web，否则取第一个带补丁文件的 profile。"""
    names = profiles()
    if PROFILE_DEFAULT in names:
        return PROFILE_DEFAULT
    if "web" in names:
        return "web"
    for name in names:
        if (dsh_home() / "profiles" / name / "cordis.patch.yml").is_file():
            return name
    return names[0] if names else PROFILE_DEFAULT


def config_path(profile: str | None = None) -> Path:
    return dsh_home() / "profiles" / (profile or pick_profile()) / "cordis.patch.yml"


def detect() -> dict:
    home = dsh_home()
    names = profiles()
    profile = pick_profile()
    return {
        "installed": bool(home.is_dir() or app_exe().is_file() or names),
        "home": str(home),
        "profile": profile,
        "profiles": names,
        "config_path": str(config_path(profile)),
        "provider_id": PROVIDER_ID,
        "provider_name": PROVIDER_NAME,
    }


# ---------------------------------------------------------------------------
# YAML 片段生成
# ---------------------------------------------------------------------------

_SAFE_SCALAR = re.compile(r"^[A-Za-z0-9_./+@-]+$")
_NUMBER_LIKE = re.compile(r"^[+-]?(?:\d+(?:\.\d*)?|\.\d+)$")
_YAML_WORDS = {"true", "false", "null", "yes", "no", "on", "off", "y", "n", "~"}


def _yaml_scalar(value: str) -> str:
    """能裸写就裸写，否则用双引号（中文、空格、冒号等都会被引起来）。"""
    s = str(value)
    if s and _SAFE_SCALAR.match(s) and s.lower() not in _YAML_WORDS and not _NUMBER_LIKE.match(s):
        return s
    return '"' + s.replace("\\", "\\\\").replace('"', '\\"') + '"'


def _context_window(settings: dict) -> int:
    try:
        ctx = int(settings.get("max_context") or 32768)
    except (TypeError, ValueError):
        ctx = 32768
    return max(2048, ctx)


def _auth_token(settings: dict) -> str:
    """本机免鉴权时给 pi-ai 一个占位 Bearer（OpenAI SDK 要求非空 key）；
    开启局域网访问且设了 API Key 时用真实 Key。"""
    key = str(settings.get("api_key") or "").strip() if settings.get("lan") else ""
    return key or PROVIDER_ID


def provider_block(settings: dict, model_path: str, indent: int = 6) -> list[str]:
    """`basalt-local:` 这一段（含子键）；indent 为 provider 键的缩进。"""
    alias = Path(model_path).stem
    port = int(settings.get("port") or 8080)
    ctx = _context_window(settings)
    max_tokens = min(8192, ctx)
    pad = " " * indent
    return [
        f"{pad}{PROVIDER_ID}:",
        f"{pad}  displayName: {_yaml_scalar(PROVIDER_NAME)}",
        f"{pad}  api: openai-completions",
        f"{pad}  baseURL: http://127.0.0.1:{port}/v1",
        f"{pad}  headers:",
        f"{pad}    Authorization: {_yaml_scalar('Bearer ' + _auth_token(settings))}",
        f"{pad}  compat:",
        f"{pad}    supportsDeveloperRole: false",
        f"{pad}    maxTokensField: max_tokens",
        f"{pad}  models:",
        f"{pad}    - id: {_yaml_scalar(alias)}",
        f"{pad}      name: {_yaml_scalar(alias)}",
        f"{pad}      contextWindow: {ctx}",
        f"{pad}      maxTokens: {max_tokens}",
    ]


def entry_lines(settings: dict, model_path: str) -> list[str]:
    """可直接追加到 cordis.patch.yml 顶层的完整 `- id: llm-pi-ai` 条目。"""
    return [
        "- id: llm-pi-ai",
        "  config:",
        "    providers:",
        *provider_block(settings, model_path, 6),
    ]


def render_entry(settings: dict, model_path: str) -> str:
    return "\n".join(entry_lines(settings, model_path)) + "\n"


# ---------------------------------------------------------------------------
# 按行合并 cordis.patch.yml
# ---------------------------------------------------------------------------

_TARGET_ID = re.compile(r"""^\s*(?:-\s+)?id:\s*(['"]?)llm-pi-ai\1\s*(?:#.*)?$""")
_TARGET_NAME = re.compile(r"""^\s*(?:-\s+)?name:\s*(['"]?)@deepseek-ai/dsh-llm-pi-ai\1\s*(?:#.*)?$""")
_PROVIDERS = re.compile(r"^(\s+)providers:\s*(\{\s*\})?\s*(?:#.*)?$")
_KEY = lambda name: re.compile(rf"""^(\s*)(['"]?){re.escape(name)}\2\s*:(\s*#.*)?$""")  # noqa: E731
_PROVIDER_KEY = _KEY(PROVIDER_ID)
_CONFIG_LINE = re.compile(r"^(\s+)config:\s*(\{\s*\})?\s*(?:#.*)?$")


def _indent(line: str) -> int:
    return len(line) - len(line.lstrip(" "))


def _blank_or_comment(line: str) -> bool:
    s = line.strip()
    return not s or s.startswith("#")


def has_provider(text: str) -> bool:
    """补丁文本里是否已有 basalt-local 提供商。"""
    return bool(re.search(rf"(?m)^\s+{re.escape(PROVIDER_ID)}\s*:(?:\s*#.*)?$", text or ""))


def merge_patch(text: str, settings: dict, model_path: str) -> str:
    """把 basalt-local 合并进 cordis.patch.yml 的文本，返回新文本（不写盘）。"""
    lines = text.splitlines()
    # 顶层条目起点：行首的 "- "（块内序列都缩进）
    starts = [i for i, line in enumerate(lines) if re.match(r"^-(?:\s|$)", line)]

    target = None
    for idx, start in enumerate(starts):
        end = starts[idx + 1] if idx + 1 < len(starts) else len(lines)
        for line in lines[start:end]:
            if _TARGET_ID.match(line) or _TARGET_NAME.match(line):
                target = (start, end)
                break
        if target:
            break

    if target is None:
        # 文件里还没有 llm-pi-ai 条目：追加到顶层列表末尾
        while lines and not lines[-1].strip():
            lines.pop()
        if lines:
            lines.append("")
        lines.extend(entry_lines(settings, model_path))
        return "\n".join(lines) + "\n"

    start, end = target

    # 找 config: 段
    cfg_idx = None
    cfg_indent = 0
    for k in range(start + 1, end):
        m = _CONFIG_LINE.match(lines[k])
        if m:
            cfg_idx = k
            cfg_indent = len(m.group(1))
            break

    if cfg_idx is None:
        # 条目还在但没写 config：整段补在条目末尾
        ins_at = end
        while ins_at > start + 1 and not lines[ins_at - 1].strip():
            ins_at -= 1
        lines[ins_at:ins_at] = ["  config:", "    providers:", *provider_block(settings, model_path, 6)]
        return "\n".join(lines) + "\n"

    if _CONFIG_LINE.match(lines[cfg_idx]).group(2):
        # config: {} 这种空映射，改成块写法
        lines[cfg_idx] = " " * cfg_indent + "config:"

    # config 段范围：下一个缩进 <= config 的行之前
    cfg_end = end
    for k in range(cfg_idx + 1, end):
        if not _blank_or_comment(lines[k]) and _indent(lines[k]) <= cfg_indent:
            cfg_end = k
            break

    p_idx = None
    p_indent = cfg_indent + 2
    for k in range(cfg_idx + 1, cfg_end):
        m = _PROVIDERS.match(lines[k])
        if m and len(m.group(1)) > cfg_indent:
            p_idx = k
            p_indent = len(m.group(1))
            break

    if p_idx is None:
        # config 里还没有 providers：插在 config 段末尾（空行之前）
        ins_at = cfg_end
        while ins_at > cfg_idx + 1 and not lines[ins_at - 1].strip():
            ins_at -= 1
        lines[ins_at:ins_at] = [
            " " * (cfg_indent + 2) + "providers:",
            *provider_block(settings, model_path, cfg_indent + 4),
        ]
        return "\n".join(lines) + "\n"

    if _PROVIDERS.match(lines[p_idx]).group(2):
        lines[p_idx] = " " * p_indent + "providers:"

    # providers 段范围：下一个缩进 <= providers 的非空行
    p_end = cfg_end
    for k in range(p_idx + 1, cfg_end):
        if not _blank_or_comment(lines[k]) and _indent(lines[k]) <= p_indent:
            p_end = k
            break

    child_indent = p_indent + 2
    for k in range(p_idx + 1, p_end):
        if not _blank_or_comment(lines[k]):
            child_indent = _indent(lines[k])
            break

    found = None
    for k in range(p_idx + 1, p_end):
        m = _PROVIDER_KEY.match(lines[k])
        if m and len(m.group(1)) == child_indent:
            found = k
            break

    new_block = provider_block(settings, model_path, child_indent)
    if found is not None:
        extent = p_end
        for k in range(found + 1, p_end):
            if not _blank_or_comment(lines[k]) and _indent(lines[k]) <= child_indent:
                extent = k
                break
        lines[found:extent] = new_block
    else:
        ins_at = p_end
        while ins_at > p_idx + 1 and not lines[ins_at - 1].strip():
            ins_at -= 1
        lines[ins_at:ins_at] = new_block
    return "\n".join(lines) + "\n"


# ---------------------------------------------------------------------------
# 对外接口
# ---------------------------------------------------------------------------

def _read_patch(path: Path) -> str:
    """读补丁文本并保留原换行符（CRLF/LF），避免写回时整文件换行风格被改掉。"""
    with open(path, "r", encoding="utf-8-sig", newline="") as fh:
        return fh.read()


def preview(settings: dict, model_path: str) -> tuple[bool, str, dict]:
    path = Path(str(model_path or "").strip())
    if not path.is_file() or path.suffix.lower() != ".basalt":
        return False, "请先选择一个有效的 .basalt 模型文件", {}
    info = detect()
    target = Path(info["config_path"])
    text = ""
    if target.is_file():
        try:
            text = _read_patch(target)
        except OSError as exc:
            return False, f"读取 {target} 失败：{exc}", {}
    info.update({
        "configured": has_provider(text),
        "model": path.stem,
        "yaml": render_entry(settings, str(path)),
        "provider_yaml": "\n".join(provider_block(settings, str(path), 6)) + "\n",
    })
    return True, "", info


def configure(settings: dict, model_path: str) -> tuple[bool, str, dict]:
    ok, err, info = preview(settings, model_path)
    if not ok:
        return False, err, {}
    if not info.get("installed"):
        return False, "未检测到 DeepSeek Harness（~/.dsh 或默认安装目录不存在）", {}
    target = Path(info["config_path"])
    old = ""
    if target.is_file():
        try:
            old = _read_patch(target)
        except OSError as exc:
            return False, f"读取 {target} 失败：{exc}", {}
    merged = merge_patch(old, settings, model_path)
    if "\r\n" in old:
        merged = merged.replace("\n", "\r\n")
    bak = ""
    try:
        target.parent.mkdir(parents=True, exist_ok=True)
        if target.is_file():
            bak = backup(target)
        tmp = target.with_name(target.name + ".tmp")
        tmp.write_text(merged, encoding="utf-8", newline="")
        os.replace(tmp, target)
    except OSError as exc:
        return False, f"写入失败：{exc}", {}
    msg = (f"已写入 DeepSeek Harness 配置（profile: {info['profile']}，提供商 {PROVIDER_ID}）；"
           "下一次请求生效，无需重启")
    return True, msg, {
        "path": str(target),
        "profile": info["profile"],
        "backup": bak,
        "provider_id": PROVIDER_ID,
        "yaml": info["yaml"],
    }


def status() -> dict:
    info = detect()
    target = Path(info["config_path"])
    configured = False
    error = ""
    if target.is_file():
        try:
            configured = has_provider(_read_patch(target))
        except OSError as exc:
            error = str(exc)
    return {"ok": True, **info, "configured": configured, "error": error}
