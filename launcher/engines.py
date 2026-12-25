"""引擎管理：发现、探测、切换、检查更新、下载安装。"""
from __future__ import annotations

import hashlib
import json
import os
import platform
import re
import shutil
import subprocess
import threading
import time
import urllib.error
import urllib.request
import zipfile
from pathlib import Path

from . import settings as cfg

ENGINE_REPO = "jesdga95/basalt"
API_BASE = f"https://api.github.com/repos/{ENGINE_REPO}"
REPOS = [
    {"id": "upstream", "repo": "jesdga95/basalt", "label": "Basalt 官方（Blackwell）"},
    {"id": "ada", "repo": "KurrynDev13/Basalt-Ada", "label": "Basalt-Ada（RTX 40 系 / sm_89）"},
]
_REPO_RE = re.compile(r"^[A-Za-z0-9_.-]+/[A-Za-z0-9_.-]+$")
REGISTRY = cfg.DATA_DIR / "engines.json"
UPDATE_FILE = cfg.DATA_DIR / "engine_update.json"
DOWNLOAD_DIR = cfg.DATA_DIR / "downloads"


def repo_of(settings: dict) -> str:
    """更新源仓库：默认上游；可在 settings.json 或界面里改成任意 owner/repo。"""
    raw = str((settings or {}).get("engine_repo") or ENGINE_REPO).strip()
    return raw if _REPO_RE.fullmatch(raw) else ENGINE_REPO


def valid_repo(text: str) -> bool:
    return bool(_REPO_RE.fullmatch(str(text or "").strip()))

# 国内可用的 GitHub 加速前缀；下载时拼在完整 URL 前面
MIRRORS = [
    {"id": "direct", "label": "GitHub 直连", "prefix": ""},
    {"id": "ghproxy", "label": "ghproxy.net", "prefix": "https://ghproxy.net/"},
    {"id": "ghfast", "label": "ghfast.top", "prefix": "https://ghfast.top/"},
    {"id": "gitmirror", "label": "hub.gitmirror.com", "prefix": "https://hub.gitmirror.com/"},
    {"id": "ghproxy-com", "label": "gh-proxy.com", "prefix": "https://gh-proxy.com/"},
]

_VERSION_RE = re.compile(r"v?(\d+)\.(\d+)\.(\d+)")
# 完整版本号（可带发布后缀，如 0.10.0-ada.2）：用于显示与文件夹名解析
_FULL_VERSION_RE = re.compile(r"v?(\d+\.\d+\.\d+(?:-(?!windows\b|linux\b|macos\b|win\b|mac\b|x64\b|arm64\b)[0-9A-Za-z][0-9A-Za-z.]*)?)")
_CACHE: dict[str, dict] = {}
STATE: dict = {
    "running": False, "phase": "", "version": "", "done": 0, "total": 0,
    "speed": 0.0, "error": "", "message": "", "path": "", "cancel": False,
}
_LOCK = threading.Lock()
_ACTIVE: dict = {"resp": None}


def version_tuple(text: str) -> tuple[int, ...]:
    """排序键：取完整版本号（含发布后缀，如 -ada.2）里的全部数字。

    _VERSION_RE 只取 X.Y.Z，同核心的后缀（ada.1 / ada.2）会并列，
    排序退化成文件系统顺序，界面显示就会和实际启动的引擎不一致；
    改用完整版本号让后缀参与比较。
    """
    match = _FULL_VERSION_RE.search(str(text or ""))
    if not match:
        return (0, 0, 0)
    return tuple(int(n) for n in re.findall(r"\d+", match.group(1)))


def arch() -> str:
    machine = platform.machine().lower()
    return "arm64" if machine in ("arm64", "aarch64") else "x64"


def repo_root(settings: dict) -> Path:
    """引擎仓库位置：留空 = 启动器工作区的 engines（运行时拼装，不写死绝对路径）。

    配置里也可以写相对路径（如 `engines`、`..\\basalt-engines`），按启动器目录解析。
    """
    raw = str((settings or {}).get("engine_root") or "").strip()
    if not raw:
        return cfg.APP_DIR / "engines"
    path = Path(raw).expanduser()
    if not path.is_absolute():
        path = cfg.APP_DIR / path
    try:
        return path.resolve()
    except OSError:
        return path


def _read_json(path: Path, default):
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except Exception:      # noqa: BLE001
        return default


def _write_json(path: Path, data) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(data, ensure_ascii=False, indent=1), encoding="utf-8")


def _dir_size(path: Path) -> int:
    total = 0
    for base, _dirs, files in os.walk(path):
        for name in files:
            try:
                total += (Path(base) / name).stat().st_size
            except OSError:
                pass
    return total


def _run_version(exe: Path) -> str:
    try:
        flags = 0
        if os.name == "nt":
            flags = getattr(subprocess, "CREATE_NO_WINDOW", 0)
        out = subprocess.run([str(exe), "--version"], capture_output=True, text=True,
                             timeout=12, creationflags=flags)
        text = (out.stdout or "") + (out.stderr or "")
        match = _VERSION_RE.search(text)
        return match.group(0).lstrip("v") if match else ""
    except Exception:      # noqa: BLE001
        return ""


def probe(path: str | Path, use_cache: bool = True) -> dict:
    p = Path(path)
    if not (p / "bin" / "basalt.exe").is_file():
        # 允许传仓库根：自动解析到里面版本号最大的引擎
        try:
            children = [c for c in p.glob("basalt*")
                        if (c / "bin" / "basalt.exe").is_file()]
            if children:
                children.sort(key=lambda c: version_tuple(c.name), reverse=True)
                p = children[0]
        except OSError:
            pass
    try:
        stamp = f"{p.resolve()}:{p.stat().st_mtime_ns}" if p.exists() else ""
    except OSError:
        stamp = ""
    if use_cache and stamp and stamp in _CACHE:
        return dict(_CACHE[stamp])

    info = {"path": str(p), "name": p.name, "valid": False, "version": "",
            "size_mb": 0, "error": "", "has_venv": False}
    if not p.is_dir():
        info["error"] = "目录不存在"
        return info
    exe = p / "bin" / ("basalt.exe" if os.name == "nt" else "basalt")
    if not exe.exists():
        info["error"] = "缺少 bin\\basalt.exe"
        return info
    info["size_mb"] = round(_dir_size(p) / 2 ** 20)
    venv_py = os.path.join(str(p), ".venv", "Scripts" if os.name == "nt" else "bin",
                           "python.exe" if os.name == "nt" else "python")
    info["has_venv"] = os.path.isfile(venv_py)
    exe_version = _run_version(exe)
    folder_version = ""
    fm = _FULL_VERSION_RE.search(p.name)
    if fm:
        folder_version = fm.group(1)
    # exe 内部版本通常只有 X.Y.Z；文件夹名来自官方 release 资产名，可能带发布后缀（如 -ada.2）。
    # 两者都存在且互为前缀扩展时取更具体的一个，让界面显示完整发布版本号。
    version = exe_version
    if folder_version and folder_version != exe_version:
        if folder_version.startswith(exe_version) or exe_version.startswith(folder_version):
            version = folder_version if len(folder_version) > len(exe_version) else exe_version
    if not version:
        match = _VERSION_RE.search(p.name)
        version = match.group(1) + "." + match.group(2) + "." + match.group(3) if match else ""
    if version:
        info["version"] = version
        info["valid"] = True
    else:
        info["error"] = "读不到版本号"
    if stamp:
        _CACHE[stamp] = dict(info)
    return info


def _load_registry() -> dict:
    data = _read_json(REGISTRY, {})
    if isinstance(data, list):
        data = {"items": data, "hidden": []}
    if not isinstance(data, dict):
        data = {}
    data.setdefault("items", [])
    data.setdefault("hidden", [])
    return data


def _save_registry(data: dict) -> None:
    _write_json(REGISTRY, data)


def register(path: str | Path, source: str = "download") -> None:
    data = _load_registry()
    target = str(Path(path))
    for item in data["items"]:
        if item.get("path") == target:
            item["source"] = item.get("source") or source
            _save_registry(data)
            return
    data["items"].append({"path": target, "source": source,
                          "added_at": time.strftime("%Y-%m-%d %H:%M")})
    _save_registry(data)


def unregister(path: str | Path) -> None:
    data = _load_registry()
    target = str(Path(path))
    data["items"] = [i for i in data["items"] if i.get("path") != target]
    _save_registry(data)


def hide(path: str | Path) -> None:
    """从列表移除后别让扫描再把它捡回来。"""
    data = _load_registry()
    target = str(Path(path)).lower()
    if target not in [h.lower() for h in data["hidden"]]:
        data["hidden"].append(target)
        _save_registry(data)


def clear_hidden() -> int:
    data = _load_registry()
    count = len(data["hidden"])
    data["hidden"] = []
    _save_registry(data)
    return count


def is_hidden(path: str | Path) -> bool:
    target = str(Path(path)).lower()
    return target in [h.lower() for h in _load_registry()["hidden"]]


def scan(settings: dict) -> list[dict]:
    """仓库目录 + 旧布局（启动器同级）+ 手工登记，全部列出来。"""
    root = repo_root(settings)
    try:
        root.mkdir(parents=True, exist_ok=True)
    except OSError:
        pass
    # 隐藏列表里已经不存在的目录顺手清掉
    registry = _load_registry()
    alive = [h for h in registry["hidden"] if Path(h).exists()]
    if alive != registry["hidden"]:
        registry["hidden"] = alive
        _save_registry(registry)
    # 列表来源：引擎仓库 + 当前引擎所在目录。
    # 换了引擎目录后，旧目录里的引擎就不该再出现；没设引擎目录时才回退到启动器同级。
    active_dir = str((settings or {}).get("engine_dir") or "").strip()
    if active_dir:
        try:
            active_parent = Path(active_dir).expanduser().resolve().parent
        except OSError:
            active_parent = cfg.APP_DIR.parent
    else:
        active_parent = cfg.APP_DIR.parent
    roots = [root, active_parent]
    found: dict[str, Path] = {}
    for base in roots:
        try:
            if not base.is_dir():
                continue
            for child in base.iterdir():
                if not (child.is_dir() and child.name.lower().startswith("basalt")):
                    continue
                if not (child / "bin").is_dir():
                    continue          # basalt_model 之类的数据目录
                if is_hidden(child):
                    continue
                found[str(child.resolve())] = child
        except OSError:
            continue
    for item in _load_registry()["items"]:
        p = Path(item.get("path") or "")
        if p.is_dir() and not is_hidden(p):
            found.setdefault(str(p.resolve()), p)

    active = str((settings or {}).get("engine_dir") or "")
    if active:
        try:
            active = str(cfg.resolve_engine_dir(settings))
        except OSError:
            pass

    out = []
    for path, folder in found.items():
        info = probe(folder)
        try:
            in_repo = folder.resolve().is_relative_to(root.resolve())
        except (OSError, ValueError):
            in_repo = False
        info["in_repo"] = in_repo
        info["active"] = str(Path(info["path"]).resolve()) == active
        info["newest"] = False
        out.append(info)
    out.sort(key=lambda x: (version_tuple(x.get("version")), x.get("name", "")), reverse=True)
    if out:
        out[0]["newest"] = True
    return out


def active_engine(settings: dict) -> dict:
    path = str((settings or {}).get("engine_dir") or "")
    if not path:
        return {}
    return probe(path)


def activate(settings: dict, path: str) -> tuple[bool, str]:
    info = probe(path, use_cache=False)
    if not info["valid"]:
        return False, f"这个目录不是可用的引擎：{info.get('error') or '校验失败'}"
    _ensure_ffmpeg(settings, Path(path))
    return True, info["version"]


def remove(settings: dict, path: str, delete_files: bool) -> tuple[bool, str]:
    p = Path(path)
    root = repo_root(settings)
    target = p.resolve()
    allowed = False
    for base in (root, cfg.APP_DIR.parent):
        try:
            allowed = allowed or target.is_relative_to(base.resolve())
        except (OSError, ValueError):
            pass
    if not allowed or not (target / "bin").is_dir() or not target.name.lower().startswith("basalt"):
        return False, "拒绝删除：不是一个引擎目录"
    unregister(p)
    hide(p)
    if delete_files:
        try:
            shutil.rmtree(p)
        except OSError as exc:
            return False, f"删除失败：{exc}"
        return True, "已删除引擎文件"
    return True, "已从列表移除（文件保留）"


def _asset_platform(name: str) -> str:
    low = name.lower()
    if "windows" in low:
        bit = "arm64" if "arm64" in low else "x64"
        return f"windows-{bit}"
    if "linux" in low:
        bit = "arm64" if "arm64" in low else "x64"
        return f"linux-{bit}"
    return "other"


def _mirror_prefix(settings: dict) -> str:
    wanted = str((settings or {}).get("engine_mirror") or "").strip()
    for item in MIRRORS:
        if item["id"] == wanted:
            return item["prefix"]
    return ""


def _fetch_json(url: str, etag: str = "") -> tuple[int, dict, str]:
    headers = {"User-Agent": "basalt-launcher", "Accept": "application/vnd.github+json"}
    if etag:
        headers["If-None-Match"] = etag
    req = urllib.request.Request(url, headers=headers)
    last: Exception | None = None
    for attempt in range(3):      # 瞬时网络/SSL 抖动(如证书链临时缺失)自动重试,最多 3 次
        try:
            with urllib.request.urlopen(req, timeout=25) as resp:
                return resp.status, json.loads(resp.read().decode("utf-8")), resp.headers.get("ETag", "")
        except urllib.error.HTTPError as exc:
            if exc.code == 304:
                return 304, {}, etag
            return exc.code, {}, etag
        except Exception as exc:  # noqa: BLE001 -- 网络不可用 / 超时
            last = exc
            if attempt < 2:
                time.sleep(1.5 * (attempt + 1))
    try:      # 诊断:3 次都失败才写日志,记录真实异常便于排查"网络不可用"
        import traceback
        dbg = cfg.LOG_DIR / "fetch_debug.log"
        dbg.parent.mkdir(parents=True, exist_ok=True)
        with dbg.open("a", encoding="utf-8") as fh:
            fh.write(time.strftime("%Y-%m-%d %H:%M:%S") + " " + url + "\n")
            fh.write("proxies=" + repr(urllib.request.getproxies()) + "\n")
            fh.write("attempts=3 last_exception=" + repr(last) + "\n")
            if last is not None:
                fh.write(traceback.format_exception(type(last), last, last.__traceback__))
            fh.write("---\n")
    except Exception:      # noqa: BLE001
        pass
    return 0, {}, etag


def cached_update() -> dict:
    data = _read_json(UPDATE_FILE, {})
    return data if isinstance(data, dict) else {}


def check_update(settings: dict, force: bool = False) -> dict:
    repo = repo_of(settings)
    api_base = f"https://api.github.com/repos/{repo}"
    cache = _read_json(UPDATE_FILE, {})
    # 换源后旧缓存（含 ETag 与 latest）必须失效，否则会串到上一个仓库
    if cache.get("repo") != repo:
        cache = {}
    hours = float((settings or {}).get("engine_check_hours") or 6)
    fresh = time.time() - float(cache.get("checked_ts") or 0) < hours * 3600
    if not force and cache.get("latest") and fresh:
        return cache

    include_pre = bool((settings or {}).get("engine_include_prerelease"))
    url = f"{api_base}/releases?per_page=20" if include_pre else f"{api_base}/releases/latest"
    status, data, etag = _fetch_json(url, cache.get("etag") or "")

    if status == 304:
        cache["repo"] = repo
        cache["checked_ts"] = time.time()
        cache["checked_at"] = time.strftime("%Y-%m-%d %H:%M")
        _write_json(UPDATE_FILE, cache)
        return cache
    if status != 200:
        cache["repo"] = repo
        cache["checked_ts"] = time.time()
        cache["checked_at"] = time.strftime("%Y-%m-%d %H:%M")
        cache["error"] = ("GitHub 接口限流，请稍后再试" if status == 403
                          else "检查失败（网络不可用）" if status == 0
                          else f"检查失败（HTTP {status}）")
        _write_json(UPDATE_FILE, cache)
        return cache

    if include_pre and isinstance(data, list):
        releases = [r for r in data if not r.get("draft")]
        releases.sort(key=lambda r: version_tuple(r.get("tag_name")), reverse=True)
        release = releases[0] if releases else {}
    else:
        release = data if isinstance(data, dict) else {}

    assets = []
    for asset in release.get("assets") or []:
        name = asset.get("name") or ""
        if not name.lower().endswith((".zip", ".tar.gz")):
            continue
        assets.append({
            "name": name,
            "platform": _asset_platform(name),
            "size": asset.get("size") or 0,
            "digest": asset.get("digest") or "",
            "url": asset.get("browser_download_url") or "",
        })

    tag = release.get("tag_name") or ""
    cache = {
        "repo": repo,
        "checked_ts": time.time(),
        "checked_at": time.strftime("%Y-%m-%d %H:%M"),
        "etag": etag or cache.get("etag") or "",
        "error": "",
        "latest": {
            "version": tag.lstrip("v"),
            "tag": tag,
            "published_at": release.get("published_at") or "",
            "prerelease": bool(release.get("prerelease")),
            "html_url": release.get("html_url") or f"https://github.com/{repo}/releases",
            "notes": (release.get("body") or "")[:1200],
        },
        "assets": assets,
    }
    _write_json(UPDATE_FILE, cache)
    return cache


def _pick_asset(cache: dict) -> dict | None:
    want = f"windows-{arch()}"
    for asset in cache.get("assets") or []:
        if asset.get("platform") == want:
            return asset
    return None


def cancel_download() -> tuple[bool, str]:
    with _LOCK:
        if not STATE["running"]:
            return False, "没有正在进行的下载"
        STATE["cancel"] = True
        STATE["phase"] = "cancelling"
        resp = _ACTIVE.get("resp")
    try:
        if resp is not None:
            resp.close()
    except Exception:      # noqa: BLE001
        pass
    return True, "正在取消"


def download_status() -> dict:
    with _LOCK:
        return dict(STATE)


def start_download(settings: dict, version: str = "") -> tuple[bool, str]:
    with _LOCK:
        if STATE["running"]:
            return False, "已有下载任务在进行"
        STATE.update({"running": True, "phase": "resolve", "version": version,
                      "done": 0, "total": 0, "speed": 0.0, "error": "", "message": "",
                      "path": "", "cancel": False})
    threading.Thread(target=_download_worker, args=(dict(settings), version), daemon=True).start()
    return True, "已开始下载"


def _set_state(**kwargs) -> None:
    with _LOCK:
        STATE.update(kwargs)


def _download_worker(settings: dict, version: str) -> None:
    try:
        cache = check_update(settings, force=True)
        if STATE.get("cancel"):
            raise RuntimeError("已取消")
        latest = cache.get("latest") or {}
        if not version:
            version = latest.get("version") or ""
        asset = _pick_asset(cache)
        if not asset:
            _set_state(running=False, phase="error", error="这个版本没有 Windows 安装包")
            return
        url = _mirror_prefix(settings) + asset["url"]
        DOWNLOAD_DIR.mkdir(parents=True, exist_ok=True)
        for leftover in DOWNLOAD_DIR.glob("*.part"):
            leftover.unlink(missing_ok=True)
        name = Path(asset["name"]).name
        target = DOWNLOAD_DIR / (name + ".part")
        _set_state(phase="download", total=asset.get("size") or 0, message="下载中")
        started = time.time()
        done = 0
        digest = hashlib.sha256()
        req = urllib.request.Request(url, headers={"User-Agent": "basalt-launcher"})
        with urllib.request.urlopen(req, timeout=60) as resp, open(target, "wb") as fh:
            _ACTIVE["resp"] = resp
            try:
                total = int(resp.headers.get("Content-Length") or asset.get("size") or 0)
                _set_state(total=total)
                while True:
                    if STATE.get("cancel"):
                        raise RuntimeError("已取消")
                    reader = getattr(resp, "read1", resp.read)
                    chunk = reader(1024 * 256)
                    if not chunk:
                        break
                    fh.write(chunk)
                    digest.update(chunk)
                    done += len(chunk)
                    elapsed = max(0.001, time.time() - started)
                    _set_state(done=done, speed=done / elapsed)
            finally:
                _ACTIVE["resp"] = None
        if STATE.get("cancel"):
            raise RuntimeError("已取消")
        final = DOWNLOAD_DIR / name
        target.replace(final)
        target = final
        expected = (asset.get("digest") or "").replace("sha256:", "")
        # 自定义更新源必须为 Release asset 提供 SHA-256 digest，否则拒绝安装
        if not expected:
            target.unlink(missing_ok=True)
            _set_state(running=False, phase="error", error="发布包缺少 SHA-256 摘要，已拒绝安装")
            return
        if digest.hexdigest() != expected:
            target.unlink(missing_ok=True)
            _set_state(running=False, phase="error", error="下载校验失败（哈希不一致），已删除")
            return

        _set_state(phase="install", message="解压中")
        installed = _install_zip(target, version, settings)
        target.unlink(missing_ok=True)
        if not installed:
            _set_state(running=False, phase="error", error="解压后校验失败")
            return
        register(installed["path"], "download")
        _ACTIVE["resp"] = None
        adopted = adopt_if_empty(settings, installed["path"])
        _set_state(running=False, phase="done", path=installed["path"],
                   message=(f"已安装 v{installed['version']}，并设为当前引擎" if adopted
                            else f"已安装 v{installed['version']}"))
    except Exception as exc:      # noqa: BLE001
        _ACTIVE["resp"] = None
        for leftover in DOWNLOAD_DIR.glob("*.part"):
            leftover.unlink(missing_ok=True)
        if STATE.get("cancel") or "已取消" in str(exc):
            _set_state(running=False, phase="cancelled", error="", message="已取消")
        else:
            _set_state(running=False, phase="error", error=f"下载失败：{exc}")


def adopt_if_empty(settings: dict, installed_path: str | Path) -> bool:
    """当前引擎目录为空或不存在时，把刚装好的引擎设为当前引擎。

    load() 会自动探测（可能已经探测到刚装好的这个），但探测结果不会写回文件，
    所以这里把最终结果落盘，保证下次启动、自检和「运行」页看到的是同一个路径。
    """
    try:
        installed = Path(installed_path).expanduser().resolve()
        current = str((settings or {}).get("engine_dir") or "").strip()
        if current and Path(current).expanduser().is_dir():
            return False
        fresh = cfg.load()
        effective = str(fresh.get("engine_dir") or "").strip()
        if effective and Path(effective).expanduser().is_dir():
            if Path(effective).expanduser().resolve() != installed:
                return False
            fresh["engine_dir"] = effective
        else:
            fresh["engine_dir"] = str(installed)
        cfg.save(fresh)
        return True
    except Exception:      # noqa: BLE001
        return False


def _ensure_ffmpeg(settings: dict, engine_dir: Path) -> bool:
    """新引擎 bin 缺 FFmpeg DLL 时,从启动器 bin 或已有引擎 bin 补齐。

    部分引擎包(如 0.11.0-ada.x)的 bin 不带 avformat-*.dll,引擎启动时
    按 DLL 搜索顺序(exe 目录→系统→cwd)找不到,视频能力会 off。
    """
    try:
        bin_dir = engine_dir / "bin"
        if not bin_dir.is_dir() or next(bin_dir.glob("avformat-*.dll"), None):
            return False
        src = None
        for cand in (cfg.APP_DIR / "bin", cfg.APP_DIR.parent / "bin"):
            if next(cand.glob("avformat-*.dll"), None):
                src = cand
                break
        if src is None:
            bases = []
            try:
                bases.append(repo_root(settings))
            except Exception:      # noqa: BLE001
                pass
            ed = str((settings or {}).get("engine_dir") or "").strip()
            if ed:
                bases.append(Path(ed))
            bases.append(cfg.APP_DIR / "engines")
            for base in bases:
                try:
                    for child in sorted(base.glob("basalt*")):
                        b = child / "bin"
                        if next(b.glob("avformat-*.dll"), None):
                            src = b
                            break
                except OSError:
                    continue
                if src is not None:
                    break
        if src is None:
            return False
        copied = 0
        for pat in ("av*.dll", "sw*.dll"):
            for f in src.glob(pat):
                dst = bin_dir / f.name
                if not dst.exists():
                    shutil.copyfile(f, dst)
                    copied += 1
        return copied > 0
    except OSError:
        return False


def _install_zip(zip_path: Path, version: str, settings: dict) -> dict | None:
    root = repo_root(settings)
    root.mkdir(parents=True, exist_ok=True)
    staging = DOWNLOAD_DIR / f"staging-{version}-{int(time.time())}"
    if staging.exists():
        shutil.rmtree(staging, ignore_errors=True)
    staging.mkdir(parents=True, exist_ok=True)
    target = None
    try:
        with zipfile.ZipFile(zip_path) as zf:
            stage_root = staging.resolve()
            for info in zf.infolist():
                try:
                    dest = (staging / info.filename).resolve()
                except OSError:
                    return None
                if not dest.is_relative_to(stage_root):
                    return None       # 压缩包里有 .. / 绝对路径，拒绝解压
            zf.extractall(staging)
        entries = [p for p in staging.iterdir()]
        base = entries[0] if len(entries) == 1 and entries[0].is_dir() else staging
        inner = probe(base, use_cache=False)
        if inner.get("valid"):
            # 保留 v0.10.0-ada.2 这类后缀，避免与上游同版本号撞名；
            # probe() 现在会合并 exe 版本与文件夹名后缀，已含同后缀时不再重复拼接。
            tag_suffix = re.sub(r"^v?\d+\.\d+\.\d+", "", str(version or ""))
            base_ver = str(inner["version"] or "")
            if base_ver and tag_suffix and not base_ver.endswith(tag_suffix):
                version = base_ver + tag_suffix
            else:
                version = base_ver or str(version or "")
                if version.startswith("v"):
                    version = version[1:]
            version = version or "unknown"
        target = root / f"basalt-v{version}-windows-{arch()}"
        suffix = 2
        while target.exists():
            target = root / f"basalt-v{version}-windows-{arch()}-{suffix}"
            suffix += 1
        shutil.move(str(base), str(target))
    except Exception:      # noqa: BLE001 -- 损坏的 zip 等
        if target is not None and target.exists() and target.is_dir():
            shutil.rmtree(target, ignore_errors=True)
        return None
    finally:
        shutil.rmtree(staging, ignore_errors=True)
    info = probe(target, use_cache=False)
    if not info["valid"]:
        shutil.rmtree(target, ignore_errors=True)
        return None
    _ensure_ffmpeg(settings, target)
    return info


def import_zip(settings: dict, zip_path: str) -> tuple[bool, str, dict | None]:
    path = Path(zip_path)
    if not path.is_file():
        return False, "文件不存在", None
    match = _FULL_VERSION_RE.search(path.name)
    version = match.group(1) if match else ""
    installed = _install_zip(path, version or "unknown", settings)
    if not installed:
        return False, "压缩包里没有找到可用的引擎", None
    register(installed["path"], "import")
    adopted = adopt_if_empty(settings, installed["path"])
    suffix = "，并设为当前引擎" if adopted else ""
    return True, f"已安装 v{installed['version']}{suffix}", installed
