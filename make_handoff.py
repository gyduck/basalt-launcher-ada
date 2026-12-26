"""生成跨设备交接包（源码 + 测试/验证脚本 + 文档）与纯源码快照，并同步文档到发布目录。

用法（在工作区 build/ 或交接包根目录均可）：
    python make_handoff.py
产物（默认 output/<id>/stage3/，可用环境变量 BASALT_OUT_DIR 覆盖）：
    BasaltLauncher-v0.3.11.1-handoff.zip   解压即用：basalt-launcher/ + test_*.py + verify_*.py + HANDOFF.md + .gitignore
    BasaltLauncher-v0.3.11.1-source.zip    仅 basalt-launcher/ 源码树
    CHANGELOG.md / HANDOFF.md / RELEASE-<version>.md
"""
import hashlib
import shutil
import sys
import zipfile
from pathlib import Path

from _paths import HERE, OUT_DIR, SRC

VERSION = "v0.3.11.1"
ROOT_NAME = "BasaltLauncher-handoff"
HANDOFF_ZIP = OUT_DIR / "BasaltLauncher-v0.3.11.1-handoff.zip"
SOURCE_ZIP = OUT_DIR / "BasaltLauncher-v0.3.11.1-source.zip"

# 运行时/产物目录不进包：含密钥的本机配置(data)、下载的引擎(engines)、PyInstaller 产物(dist/build)
EXCLUDE_DIRS = {"dist", "build", "data", "engines", "runtime", "logs", "__pycache__",
                ".venv", "venv", ".git", ".pytest_cache"}
EXCLUDE_SUFFIXES = {".pyc", ".pyo", ".log"}
ROOT_SCRIPTS = ("_paths.py", "selftest.py", "verify_source_cpu.py", "verify_exe.py", "make_handoff.py")
ROOT_GITIGNORE = ".venv/\nvenv/\n__pycache__/\n*.pyc\n*.pyo\nrelease/\n*.log\n"


def sha256(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def src_files() -> list[Path]:
    out = []
    for p in sorted(SRC.rglob("*")):
        if not p.is_file():
            continue
        rel = p.relative_to(SRC)
        if any(part in EXCLUDE_DIRS for part in rel.parts[:-1]):
            continue
        if p.suffix.lower() in EXCLUDE_SUFFIXES:
            continue
        out.append(p)
    return out


def handoff_scripts() -> list[Path]:
    names = sorted(HERE.glob("test_*.py"))
    for extra in ROOT_SCRIPTS:
        p = HERE / extra
        if p.is_file():
            names.append(p)
        else:
            print(f"WARN: 缺少交接脚本 {extra}")
    return names


def add_file(zf: zipfile.ZipFile, path: Path, arcname: str) -> None:
    zf.write(path, arcname)


def add_text(zf: zipfile.ZipFile, text: str, arcname: str) -> None:
    zf.writestr(arcname, text.encode("utf-8"))


def build_handoff(files: list[Path], scripts: list[Path]) -> None:
    with zipfile.ZipFile(HANDOFF_ZIP, "w", zipfile.ZIP_DEFLATED, compresslevel=9) as zf:
        add_text(zf, ROOT_GITIGNORE, f"{ROOT_NAME}/.gitignore")
        handoff_md = SRC / "HANDOFF.md"
        if handoff_md.is_file():
            add_file(zf, handoff_md, f"{ROOT_NAME}/HANDOFF.md")
        for p in scripts:
            add_file(zf, p, f"{ROOT_NAME}/{p.name}")
        for p in files:
            rel = p.relative_to(SRC).as_posix()
            add_file(zf, p, f"{ROOT_NAME}/basalt-launcher/{rel}")


def build_source(files: list[Path]) -> None:
    with zipfile.ZipFile(SOURCE_ZIP, "w", zipfile.ZIP_DEFLATED, compresslevel=9) as zf:
        for p in files:
            rel = p.relative_to(SRC).as_posix()
            add_file(zf, p, f"basalt-launcher/{rel}")


def sync_docs() -> list[Path]:
    copied = []
    for name in ("CHANGELOG.md", "HANDOFF.md"):
        src = SRC / name
        if src.is_file():
            dst = OUT_DIR / name
            shutil.copy2(src, dst)
            copied.append(dst)
    rel = SRC / "docs" / "releases" / f"{VERSION}.md"
    if rel.is_file():
        dst = OUT_DIR / f"RELEASE-{VERSION}.md"
        shutil.copy2(rel, dst)
        copied.append(dst)
    return copied


def write_checksums() -> Path:
    """发布目录的 SHA256SUMS.txt：exe、Windows 发布 zip、交接包、源码包（若存在）。"""
    names = ("BasaltLauncher-v0.3.11-ui-display.exe",
             "BasaltLauncher-v0.3.11.1-windows-x64.zip",
             HANDOFF_ZIP.name, SOURCE_ZIP.name)
    lines = [f"{sha256(OUT_DIR / n)}  {n}" for n in names if (OUT_DIR / n).is_file()]
    dst = OUT_DIR / "SHA256SUMS.txt"
    dst.write_text("\n".join(lines) + "\n", encoding="utf-8")
    return dst


def main() -> int:
    if not (SRC / "app.py").is_file():
        print(f"ERROR: 找不到源码树 {SRC}")
        return 1
    OUT_DIR.mkdir(parents=True, exist_ok=True)
    files = src_files()
    scripts = handoff_scripts()
    build_handoff(files, scripts)
    build_source(files)
    docs = sync_docs()
    sums = write_checksums()
    print(f"handoff : {HANDOFF_ZIP.name}  {HANDOFF_ZIP.stat().st_size / 2**20:.2f} MB  "
          f"({len(files)} 源码文件 + {len(scripts)} 脚本)")
    print(f"          SHA-256 {sha256(HANDOFF_ZIP)}")
    print(f"source  : {SOURCE_ZIP.name}  {SOURCE_ZIP.stat().st_size / 2**20:.2f} MB  ({len(files)} 文件)")
    print(f"          SHA-256 {sha256(SOURCE_ZIP)}")
    for d in docs:
        print(f"doc     : {d.name}  {d.stat().st_size} B")
    print(f"sums    : {sums.name}  ({len(sums.read_text(encoding='utf-8').splitlines())} 条)")
    return 0


if __name__ == "__main__":
    sys.exit(main())
