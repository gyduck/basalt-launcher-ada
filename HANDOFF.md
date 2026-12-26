# Basalt Launcher 扩展版 · 跨设备交接与开发手册

> 对应基线：**v0.3.11**（上游 `Hjialiang/basalt-launcher` v0.3.11，commit `7c54169`，Apache-2.0）。
> 变更历史与每个版本的完整 diff 说明在 [`CHANGELOG.md`](CHANGELOG.md)；本文件只讲**怎么在另一台电脑上接着干**。
> 如果你是把任务交给另一台电脑上的 AI 助手：把本文件、`CHANGELOG.md` 和源码目录一起给它，并把第 2 节的提示词模板贴进去即可。

---

## 1. 交接包里有什么

交接包 zip 解压后是这样一个目录（工作区里的 `build/` 就是这个布局）：

```text
BasaltLauncher-handoff/
├─ HANDOFF.md                  ← 本文件
├─ .gitignore                  ← 只忽略虚拟环境 / 缓存 / release 产物
├─ _paths.py                   ← 路径解析：脚本自动定位旁边的 basalt-launcher/
├─ selftest.py                 ← 功能自测（隔离临时目录）
├─ test_engine_monitor.py      ← 引擎监测 39 项（KV/专家/延迟/状态机 + Prom 解析）
├─ test_preset_eligibility.py  ← 4070 Ti Super 推荐参数硬件匹配 18 项
├─ test_elevate.py             ← UAC 提权 + 内置 PawnIO 安装状态机 53 项（mock，不弹真实 UAC）
├─ test_takeover_exe.py        ← 提权重启接管 E2E 9 项（需要 dist/BasaltLauncher.exe）
├─ test_gpu_pcie_temps.py      ← GPU PCIe / 热点 / 显存温度 36 项
├─ test_harness.py             ← DeepSeek Harness 配置合并 17 项
├─ test_single_instance.py     ← 单实例隔离与探活 10 项
├─ test_power.py               ← 功耗积分
├─ test_cpu_sensors.py         ← CPU 温度 / 功耗 / 指令集
├─ verify_source_cpu.py        ← 源码模式 HTTP 断言（含布局顺序、i18n 条数、各 API）
├─ verify_exe.py               ← 打包版端到端验证（会重新生成发布 zip 并跑真实 exe）
└─ basalt-launcher/            ← 完整源码树（app.py、launcher/、web/、BasaltLauncher.spec、CHANGELOG.md、docs/…）
```

要点：

- 所有 Python 脚本通过 `_paths.py` 定位 `basalt-launcher/`，**不再硬编码任何机器上的绝对路径**；在工作区 `build/` 下与交接包根目录下都能直接跑。
- `verify_exe.py` 的产物目录取 `BASALT_OUT_DIR` 环境变量；未设置时，工作区自动用 `output/f9af678c-…/stage3/`，其他机器回退到交接包根目录的 `release/`（自动创建）。
- 交接包**不含** `dist/`、`build/`、`data/`、`engines/`、`*.pyc`、`__pycache__`（这些是产物、运行时缓存或含密钥的本机配置，见第 6 节）。

---

## 2. 新机器上手（Windows 10/11 x64，约 10 分钟）

前提：Python 3.10+ x64；WebView2 Runtime（Win11 自带）；运行 `verify_exe.py` 或打包时需要 `pyinstaller psutil pywebview pythonnet`。

```powershell
# 0) 解压并进入（路径随意；目录名建议保持 BasaltLauncher-handoff）
cd BasaltLauncher-handoff

# 1) 虚拟环境 + 构建依赖（requirements.txt 只列引擎侧依赖说明；构建依赖如下）
python -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install -U pip
python -m pip install pyinstaller psutil pywebview pythonnet

# 2) 单元测试（不需要 exe，全部应打印 ... PASSED）
python test_engine_monitor.py
python test_preset_eligibility.py
python test_elevate.py
python test_gpu_pcie_temps.py
python test_harness.py
python test_power.py
python test_cpu_sensors.py
python test_single_instance.py
python selftest.py

# 3) 源码模式 HTTP 验证（占端口 18997，约 10 秒）
python verify_source_cpu.py        # 末行应为 SOURCE HTTP VERIFY PASSED

# 4) 打包 exe
cd basalt-launcher
python -m PyInstaller --noconfirm BasaltLauncher.spec
#    产物：basalt-launcher/dist/BasaltLauncher.exe（单文件，约 17.9 MB）
cd ..
python test_takeover_exe.py        # 需要上一步产物；末行 TAKEOVER E2E PASSED (9 checks)
python verify_exe.py               # 占端口 18998/18999；生成 release\BasaltLauncher-v0.3.11.1-windows-x64.zip
#    末行应为 EXE E2E VERIFICATION PASSED
```

说明：

- 测试不会改真实用户配置：涉及 WorkBuddy / DeepSeek Harness / 设置的用例都用临时目录；`test_single_instance.py` 会以 `--no-window` 起临时端口，结束时用 `taskkill /PID <pid> /T /F` 清理。
- **不要**对 `/api/elevate`、`/api/elevate/pawnio/install` 发真实 POST（会弹 UAC 或重启进程）；自动化只调用 `GET /api/elevate/pawnio/status`。
- 本机没装 PawnIO 时 `test_cpu_sensors.py` 与 `test_elevate.py` 也能通过（断言与系统实际状态比对，不假设固定环境）。
- 构建机若是普通权限、没有 NVIDIA 显卡，属于正常情况：GPU/CPU 功耗、PCIe、UAC 安装、真机推荐参数卡片只能在目标机（RTX 4070 Ti Super 16 GB / DDR4 64 GB / i5-12600KF）上目视确认。

### 给其他机器 AI 的启动提示词（直接复制，替换最后一行需求）

```text
你在 Windows 上接手一个 Python 标准库 + WebView2 (pywebview) 的桌面启动器项目「Basalt Launcher 扩展版」。
当前目录是交接包根目录：basalt-launcher/ 是源码树，同级的 test_*.py / verify_*.py 是测试与验证脚本。
开始前先读：
1) HANDOFF.md（上手步骤、约定、发布流水线、常见坑）
2) basalt-launcher/CHANGELOG.md 顶部的「当前交接基线」，以及最新几个版本节、「Agent 交接」「跨设备开发与交接」两节
3) 涉及的前端文件 web/index.html、web/app.js、web/style.css 与 web/i18n/{en,ja,zh-TW}.json

我的需求：<在这里写新需求>

约束：
- 不修改 launcher/vendor/ 下的第三方 DLL；若要升级内置 PawnIO，必须同步 elevate.py 的 PAWNIO_VERSION/PAWNIO_SHA256、vendor/pawnio/README.txt 与测试/验证脚本里的哈希断言。
- 新增任何中文界面文案，同步补 web/i18n/en.json、ja.json、zh-TW.json 三份字典（含 {占位符} 模板），并更新 verify_source_cpu.py / verify_exe.py 的条数断言。
- 改完按 HANDOFF.md 第 3 节流水线验证：对应 test_*.py → verify_source_cpu.py → PyInstaller → verify_exe.py。
- 不做真实 UAC / PawnIO 安装的自动化调用；不改真实的 ~/.dsh 与 ~/.workbuddy/models.json。
- 发布：dist/BasaltLauncher.exe 复制为新的 stage3\BasaltLauncher-v0.3.11-<tag>.exe（不覆盖旧 exe），
  更新 CHANGELOG.md 并新增 docs/releases/<版本>.md，最后汇报改动文件、测试输出、exe SHA-256 与待真机确认项。
```

---

## 3. 改动 → 验证 → 发布 流水线

| 步骤 | 做什么 | 命令 / 检查 |
| --- | --- | --- |
| 1 改源码 | 前端三件套 `web/index.html` `web/app.js` `web/style.css` + 三份 i18n；后端 `launcher/*.py` | 新增中文文案必须进三份字典；新增 ID 同步验证脚本 |
| 2 语法检查 | 前端 JS 语法、i18n JSON 可解析 | `node --check basalt-launcher/web/app.js`；`python -c "import json;[json.load(open(f,encoding='utf-8')) for f in ...]"` |
| 3 单元测试 | 跑受影响的 `test_*.py`（全量更稳，约 2 分钟） | 全部以 `PASSED` 结尾 |
| 4 源码验证 | `python verify_source_cpu.py` | 末行 `SOURCE HTTP VERIFY PASSED` |
| 5 打包 | `cd basalt-launcher && python -m PyInstaller --noconfirm BasaltLauncher.spec` | 产物 `dist/BasaltLauncher.exe` |
| 6 打包验证 | `python verify_exe.py`（内部会重新生成发布 zip 并真实启动 exe） | 末行 `EXE E2E VERIFICATION PASSED`；临时目录无残留进程 |
| 7 交付命名 | 复制 `dist/BasaltLauncher.exe` 为 `stage3\BasaltLauncher-v0.3.11-<tag>.exe`；**不要覆盖正在运行的旧 exe**，用新名字 | `sha256sum` 核对 `dist` / `stage3` / 发布 zip 内 exe 三者一致 |
| 8 写文档 | `CHANGELOG.md` 新增版本节（定位 / 产物表 / 新增 / 变更 / 验证 / 已知限制）；`docs/releases/<版本>.md` 写 Release 正文；更新顶部「当前交接基线」 | 记录 exe 字节数与 SHA-256 |
| 9 重打交接包 | `python make_handoff.py`（工作区里是 `python build/make_handoff.py`） | 生成 handoff zip、纯源码 zip，并同步 `CHANGELOG.md` / `HANDOFF.md` / Release 正文到 `stage3/` |

版本与命名约定：

- 版本号沿用当前发布(当前 `v0.3.11.1`)；纯文档/脚本变更不重打 exe 时用 `-handoff` / `-repack` 后缀并在 CHANGELOG 写明 exe 未变。
- exe 文件名 `BasaltLauncher-v<版本>-<tag>.exe`；Windows 发布包 `BasaltLauncher-v<版本>-windows-x64.zip`（当前 `BasaltLauncher-v0.3.11.1-windows-x64.zip`，结构 `BasaltLauncher/{BasaltLauncher.exe,data/,engines/}`）；交接包 `BasaltLauncher-v0.3.11.1-handoff.zip`；纯源码快照 `BasaltLauncher-v0.3.11.1-source.zip`。

---

## 4. 跨设备传递：四种方式与推荐组合

| 方式 | 适合 | 内容 | 备注 |
| --- | --- | --- | --- |
| **A. 源码交接包 zip（推荐日常）** | 换一台电脑继续开发、把任务交给另一台机器的 AI | 源码 + 全部测试/验证脚本 + 文档 | 解压即用，不依赖网络与 git；每次发布前用 `make_handoff.py` 重新生成 |
| **B. 私有 Git 仓库（推荐长期主线）** | 多台设备长期迭代、回滚、看 diff | 交接包根目录整体入库（源码 + 测试 + 文档） | 仓库根就是交接包布局；`basalt-launcher/.gitignore` 已排除 `data/ dist/ build/ engines/` |
| **C. GitHub Release 附件（推荐对外发版）** | 给用户或其他机器直接下载成品 | exe + Windows 发布 zip + handoff zip | Release 正文直接用 `docs/releases/<版本>.md`；正文里列出各资产 SHA-256 |
| D. 直接拷工作区目录 | 不推荐 | 会夹带 `output/`（含所有历史 exe/zip）、`data/settings.json`（含 `api_key` / `web_token` / `auth_pass`）、日志 | 只在自己的同一台机器上临时用 |

**推荐组合**：私有 Git 仓库做主存储（每次改动先 commit + tag）→ `make_handoff.py` 生成 handoff zip 做离线/给别人 → 打 tag 后在 GitHub Release 上传三个资产，正文用 `docs/releases/<版本>.md`。

### A. 生成与使用交接包

```powershell
# 工作区里（build/ 下）
python build/make_handoff.py
# 输出：output\...\stage3\BasaltLauncher-v0.3.11-handoff.zip
#       output\...\stage3\BasaltLauncher-v0.3.11-source.zip
#       output\...\stage3\{CHANGELOG.md, HANDOFF.md, RELEASE-v0.3.11.md}
```

在另一台机器上：解压 → 按第 2 节跑测试即可。无需先 `pip install -e`，也不依赖原工作区路径。

### B. 做成私有 Git 仓库

```powershell
# 在交接包解压目录（= 仓库根）执行
git init -b main
git add .
git status                     # 确认没有 data/ dist/ build/ engines/ .venv/ release/
git commit -m "chore: import basalt-launcher v0.3.4 + workbuddy extensions (v0.3.4-workbuddy.5)"
git remote add origin <你的私有仓库地址>
git push -u origin main
git tag -a v0.3.4-workbuddy.5 -m "engine monitor: KV/experts/latency/state + handoff docs"
git push origin v0.3.4-workbuddy.5
```

注意：

- 仓库根 `.gitignore` 忽略 `.venv/ release/ __pycache__/ *.pyc *.log`；`basalt-launcher/.gitignore` 另外忽略 `data/ runtime/ logs/ engines/ dist/ build/ *.spec .version_info.txt`，但**保留了 `!BasaltLauncher.spec` 与 `!.version_info.txt` 例外**（两者是打包必需文件，不能丢）。
- 新设备 `git clone` 后按第 2 节第 1 步建 venv 即可；`git pull` 后先跑对应测试再改。
- 私有仓库别公开：`CHANGELOG.md` 里记录了你的目标机硬件配置与个人使用习惯。

### C. GitHub Release 发布

1. 把 `stage3/` 下三个资产（exe、Windows 发布 zip、handoff zip）作为 Release 附件上传；
2. 正文直接复制 `basalt-launcher/docs/releases/<版本>.md`；
3. 在正文「资产与校验」处填好 `sha256sum` 输出（或 `Get-FileHash -Algorithm SHA256`）；
4. 用 CLI 也可以：

```powershell
gh release create v0.3.4-workbuddy.5 `
  --title "v0.3.4-workbuddy.5 — 监测页补齐 KV/专家分层/延迟/加载状态" `
  --notes-file basalt-launcher\docs\releases\v0.3.4-workbuddy.5.md `
  stage3\BasaltLauncher-v0.3.4-engine-monitor.exe `
  stage3\BasaltLauncher-v0.3.4-ada-workbuddy-windows-x64.zip `
  stage3\BasaltLauncher-v0.3.4-workbuddy-handoff.zip
```

---

## 5. `make_handoff.py` 打包规则

- 源码：递归 `basalt-launcher/`，**排除**目录 `dist/ build/ data/ engines/ runtime/ logs/ __pycache__/ .venv/ venv/ .git/` 与文件 `*.pyc *.pyo *.log`；包含 `launcher/vendor/`（LHM DLL + 官方 PawnIO 2.2.0 安装程序）。
- 脚本：交接包根放 `_paths.py`、`selftest.py`、`verify_source_cpu.py`、`verify_exe.py`、`test_*.py`，与根目录 `.gitignore`。
- 纯源码快照 `…-source.zip` 只含 `basalt-launcher/`，不含测试脚本，供只读浏览或上游对照。
- 每次改完 `CHANGELOG.md` / `HANDOFF.md` / Release 正文后重跑一次，脚本会把三份文档同步复制到 `stage3/`。

---

## 6. 隐私与安全清单（打包/提交前必看）

- **绝不要**把 `basalt-launcher/data/` 打进包或提交：`data/settings.json` 含 `api_key`、`web_token`、`auth_pass` / `auth_user`、`modelscope_token`，`data/logs/` 含本地路径与请求记录。
- 不要打包 `dist/`、`build/`（PyInstaller 中间产物，25 MB+）；不要打包 `*.basalt` 模型文件。
- 不要打包用户目录：`%USERPROFILE%\.workbuddy\models.json`、`%USERPROFILE%\.dsh\profiles\…`；测试里涉及它们的断言全部使用临时 `DSH_HOME` / 临时目录。
- 生成交接包一律用 `make_handoff.py`（白名单 + 排除表），不要手工 `zip -r` 整个目录。
- 内置的 `PawnIO_setup.exe` 是官方 2.2.0 原样分发（SHA-256 `1f519a22…3032`，GPL-2.0，附许可证与来源说明），不要修改或替换成不明来源文件。
- exe 未签名，SmartScreen 可能提示；私有仓库保持私有。

---

## 7. 常见坑（跨设备环境）

- `verify_source_cpu.py` / `verify_exe.py` 分别依赖本机端口 18997 与 18998 / 18999；端口被占用时会超时，先关掉占用进程再跑。
- 测试/验证脚本要求 Python 3.10+；`pywebview` 在 Windows 上需要 `pythonnet`，缺了 `verify_exe.py` 的 /api/hw 断言会失败。
- 打包前确认 `basalt-launcher/BasaltLauncher.spec` 与 `.version_info.txt` 在（私有仓库第一次提交时检查 `git ls-files | findstr spec` 是否含 `BasaltLauncher.spec`）。
- 运行中的 exe 进程名取决于文件名（如 `BasaltLauncher-v0.3.4-layout.exe`），`Get-Process -Name BasaltLauncher` 查不到，需 `Get-CimInstance Win32_Process -Filter "Name LIKE 'BasaltLauncher%'"`。
- PyInstaller 单文件 exe 有引导进程 + 子进程两层，结束必须 `taskkill /PID <pid> /T /F`，否则残留进程占住单实例互斥体与端口。
- 同一目录下旧 exe 仍在运行，会占住文件无法覆盖；发布时换 `<tag>` 新文件名，或先完全退出旧实例。
- 改 HTML 结构后，`verify_source_cpu.py` / `verify_exe.py` 里依赖 `find()` 先后顺序的断言会失败——按新结构同步断言，不要删断言。
- 想确认某个功能的「设计意图」，优先看 `CHANGELOG.md` 对应版本节与「已知限制」，而不是猜。

---

## 8. 当前版本已知待确认项（目标机）

- Basalt-Ada 真实运行时：`/api/engine-stats` 中 KV 拒绝原因、抢占、专家分层、RAM/SSD 专家量、PCIe RX/TX/H2D、TTFT/排队 P95、完成原因、加载进度是否正常显示（构建机无运行中的 Basalt 引擎与 NVIDIA 显卡）。
- 目标机（RTX 4070 Ti Super 16 GB / 64 GB / i5-12600KF）：推荐参数卡片显示与 `/api/preset/eligible` 返回 `eligible=true`。
- 管理员 + PawnIO：UAC 弹窗、静默安装、安装后 LHM 热重载读出核心温度与封装功耗。
- 监测页新增卡片在真实 WebView2 中的深/浅色主题与 ≤1280px 窄窗口表现。
