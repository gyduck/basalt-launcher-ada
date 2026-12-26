# Basalt Launcher 变更记录（CHANGELOG）

本源码树基于 [`Hjialiang/basalt-launcher`](https://github.com/Hjialiang/basalt-launcher) **v0.3.11**（上游 commit `7c54169`，Apache-2.0），在其之上叠加了面向本地大模型工具链的扩展：可切换的引擎更新源（Basalt-Ada）、WorkBuddy / DeepSeek Harness 一键接入、以及监测页的功耗 / 温度 / PCIe / 指令集遥测与页面布局整理。

> **给其他电脑上的 AI 编程助手的阅读提示**
> 1. 先看「当前交接基线」「跨设备开发与交接（推荐做法）」和文末「Agent 交接」；需要在新机器上手步骤与提示词模板时看 `HANDOFF.md`。
> 2. 源码不是 git 仓库，没有 `.git`；历史请以本文件 + `各函数注释` 为准（需要版本管理时按 `HANDOFF.md` 第 4 节把交接包根目录 `git init`）。
> 3. 修改前端时注意 `web/i18n/{en,ja,zh-TW}.json` 三份字典与验证脚本 `build/verify_source_cpu.py`、`build/verify_exe.py` 中的断言必须同步更新。

## 当前发布:v0.3.11.1(2026-12-26)

- **版本号**:`launcher/__init__.py` `__version__` 0.3.11 → **0.3.11.1**;GitHub Release tag `v0.3.11.1`,发布包 `BasaltLauncher-v0.3.11.1-windows-x64.zip`(exe 重打,verify_exe 端到端验证);旧 `v0.3.11-ada` release 保留不动。
- **新内容(PR #19~#25)**:模型直接下载(hf/modelscope 源、进度/取消、完成自动进列表,#19);launcher.log 按大小轮转 + sys/threading excepthook 落盘、serve-*.log 启动裁剪保留 20 份、verify_exe 增日志非空断言(#19);按钮蓝底白字(亮/暗两态)、背景跟随系统亮暗(#20);主题 accent 色自定义(拾色器+预设+复位)与监测卡自定义面板(#21);监测卡编辑模式:左上角 × 隐藏 / 拖拽换序(按下即移或长按拾起,落点虚线提示)/ 隐藏卡片进底部抽屉点击恢复(#21~#24);监测页全部 14 张卡片可自定义 + 跨列保形 + 保存串行化竞态修复(#25);README 中英条目与 GIF 演示(docs/monitor-card-edit.gif)(#25)。
- 交接包与发布流程见 `HANDOFF.md`;handoff/source 快照 zip 下次运行 make_handoff.py 时按 v0.3.11.1 重生成。

## 当前交接基线:2026-12-25(v0.3.11,上游重放)

- **基线迁移**:源码基线由上游 v0.3.4(commit `d70762a`)迁移到上游 main 最新 commit `7c54169`(**v0.3.11**,含 winget 清单元数据提交)。拉取方式:git + OpenSSL 后端(`-c http.sslBackend=openssl`;本机 Schannel TLS 凭据损坏时的绕行方案,与仓库无关)。
- **并入的上游变更**(7 个提交):
  - 关闭窗口行为三选一(询问 / 退出并停止引擎 / 最小化到托盘)+ 记住选择(`window_close_action` 设置项、关闭确认弹窗主题化重绘);
  - 系统托盘(`launcher/tray.py`,新增 569 行):开机自启改为隐藏窗口 + 托盘图标,托盘双击打开界面;
  - `/api/launcher/quit` 优雅退出端点(后台属主实例收信号后走 finally 停引擎);
  - 规划器对稠密模型(无专家池)不再崩溃,改提示使用引擎 `--gpu-plan`;
  - README / winget 指向 v0.3.11;`__version__` = 0.3.11。
- **定制重放**:此前全部 WorkBuddy 定制(监测页改版、功耗/温度/PCIe 卡、DDR/TDP/峰值遥测、提权+PawnIO、单实例、4070 Ti Super 预设、WorkBuddy 模型注册等)以三方合并逐块重放到新基线:12 个重叠文件全部合并完成(5 个干净;window.py/README×2 经 LF 统一后干净;i18n×3 经字典合并;__init__ 取上游),无遗留冲突标记。全树 Python 语法 0 错误、i18n JSON 校验通过、app.js node --check 通过。
- **i18n**:各语言 833 → **840** 条(并入上游 7 条关闭行为/托盘文案);`verify_source_cpu.py` 断言同步更新。
- **版本号**:`launcher/__init__.py` 采用上游 `0.3.11`;交接/发布命名 `v0.3.11`(已去除 workbuddy 后缀)。**exe 未重打包**(待发布流程);basalt-launcher 内 build/ dist/ engines/ 为旧产物,下次打包自动重建。
- 备份:重放前的交接包源码完整备份于工作区 `handoff-src-backup-20261225/`。

## 上一交接基线:v0.3.4-workbuddy.7(2026-12-25)

- **最新版本**：源码/文档 `v0.3.4-workbuddy.7`；`exe` 已重打为 `BasaltLauncher-v0.3.4-ui-display.exe`（SHA-256 `1bd0e30bef0d686004b60df10d5c120f50a88c1463cc3c0134c99c5b6c2e1ae1`）；Windows 发布 zip `BasaltLauncher-v0.3.4-ada-workbuddy-windows-x64.zip`（SHA-256 `87646d183cbbcf3d184915cf3a48a28a20b8bdb34936f4705941d3689d715bd2`）；最新交接包 `BasaltLauncher-v0.3.4-workbuddy-handoff.zip`。
- **12-25 第三批增量（`v0.3.4-workbuddy.7`，exe 已重打）**：① 概览页移除与「显存」卡片重复的逐卡 GPU 行（显卡温度/功耗/占用率在「监测」页）；② 概览模型名与引擎管理引擎名改块级自动换行——`.hero-name` 的 flex 布局下 `text-overflow:ellipsis` 不生效，长标题被硬裁剪；③ 引擎版本完整显示：新增 `_FULL_VERSION_RE` 解析 `-ada.2` 类发布后缀（排除 `-windows`/`-x64` 平台标记），`probe()` 取更具体的文件夹名版本，`import_zip`/`_install_zip` 同步防双后缀；旧版下载文件夹丢后缀的数据修正（重命名 + 注册表同步）。目标机实测显示正常。详见 `docs/releases/v0.3.4-workbuddy.7.md`。
- **12-25 第二批增量（`v0.3.4-workbuddy.6`，exe 已重打）**：① `probe.py` 环境检测识别 Ada（sm_89）——此前只放行 Blackwell，40 系被误报「需要 Blackwell」；② cuBLAS 检测优先引擎 `bin\` 目录（`cuda_info(engine_bin)`）；③ `engines.py` `_fetch_json()` 自动重试 3 次 + 失败写真实异常到 `fetch_debug.log`；配合既有 `engine_repo` 设置项可把更新源指向 Basalt-Ada fork。目标机（4070 Ti SUPER）实测：算力 8.9 检测 ok、`eligible=true`、更新检查检出 v0.11.0-ada.1、LHM 温度正常。详见 `docs/releases/v0.3.4-workbuddy.6.md`。
- **12-24 五项增量**：① 监测页 UAC 管理员提权重启；② 内置官方 PawnIO 2.2.0 安装程序并支持静默安装、传感器热重载；③「一键配置」内 WorkBuddy / DeepSeek Harness 统一为二级标题；④ 4070 Ti Super 推荐参数拆为独立设置，并按硬件自动检测显隐、后端拦截非目标机调用；⑤ 监测页新增 KV 缓存/拒绝/抢占、专家分层/RAM-SSD/PCIe 流量、TTFT/排队 P95/完成原因错误率、加载进度与状态机。详见下方 `.1`～`.5` 版本章节。
- **12-25 增量（仅脚本与文档，exe 未变）**：① 全部测试/验证脚本改用 `build/_paths.py` 解析路径，不再硬编码本机路径，交接包解压即可运行；② 新增 `HANDOFF.md`（新机器上手、给其他机器 AI 的提示词模板、跨设备传递方式、发布流水线、隐私清单）与 `docs/releases/v0.3.4-workbuddy.5.md`（GitHub Release 正文）；③ 新增 `build/make_handoff.py`，生成含测试脚本的 handoff zip、纯源码 zip 与 `SHA256SUMS.txt`，并同步文档到 `stage3/`；④ `test_cpu_sensors.py` 按系统实际状态断言（构建机已装 PawnIO）；⑤ `basalt-launcher/.gitignore` 增加 `engines/`，并为打包必需的 `BasaltLauncher.spec`、`.version_info.txt` 加保留例外。
- **接手时先看**：`HANDOFF.md`；`launcher/telemetry.py:engine_metrics` / `_apply_monitor_view`（监测数据汇总）、`launcher/elevate.py`（提权与 PawnIO 安装）、`launcher/workbuddy.py:preset_eligibility`（硬件匹配）、`launcher/api.py`（新增接口）、`web/app.js`（`renderEngineKv` / `renderEngineExperts` / `renderEngineLatency` / `requestElevate` / `installPawnio` / `loadPresetEligibility`）。
- **验证状态**：2026-12-25 复跑 `test_engine_monitor.py` 39 项、`test_elevate.py` 53 项、`test_takeover_exe.py` 9 项、`test_preset_eligibility.py` 18 项、`test_gpu_pcie_temps.py` 36 项、`test_harness.py` 17 项、`test_single_instance.py` 10 项及 `test_power.py` / `test_cpu_sensors.py` / `selftest.py` 全过；源码验证（`verify25.log`）与打包版端到端验证通过；交接包在独立临时目录解压后复跑通过。构建机没有运行中的 Basalt 引擎、不是目标机，真实引擎读数、UAC、PawnIO 安装与 4070 Ti Super 页面显示仍需目标机确认。

---

## 跨设备开发与交接（推荐做法，2026-12-25）

> 完整步骤、命令与贴给 AI 的提示词模板见 [`HANDOFF.md`](HANDOFF.md)。这里只列结论，方便只读 CHANGELOG 的 AI 快速定位。

| 场景 | 推荐做法 | 要点 |
| --- | --- | --- |
| 换一台电脑继续开发 / 把任务交给另一台机器的 AI | **源码交接包 zip**：`python build/make_handoff.py` → `BasaltLauncher-v0.3.4-workbuddy-handoff.zip` | 含 `basalt-launcher/` 源码 + `test_*.py` / `verify_*.py` / `_paths.py` / `make_handoff.py` + `HANDOFF.md` + `.gitignore`；解压即跑，**不含** `data/ dist/ build/ engines/` |
| 多设备长期迭代、回滚、看 diff | **私有 Git 仓库**（仓库根 = 交接包解压后的布局） | 在交接包根目录 `git init`；`basalt-launcher/.gitignore` 已排除密钥与产物，`.spec` / `.version_info.txt` 以 `!` 例外保留 |
| 对外发版 / 给别人成品 | **GitHub Release**：正文用 `docs/releases/<版本>.md`，附件放 exe + Windows 发布 zip + handoff zip | 正文与 `stage3/SHA256SUMS.txt` 列出 SHA-256 |
| 直接拷整个工作区 | 不推荐 | 会带上 `output/`，以及含 `api_key` / `web_token` / `auth_pass` 的 `data/settings.json` 与日志 |

每次发版：改源码 → 对应 `test_*.py` → `verify_source_cpu.py` → PyInstaller → `verify_exe.py` → 复制为新的 `stage3/BasaltLauncher-v0.3.4-<tag>.exe`（不覆盖运行中的旧 exe）→ 写 `CHANGELOG.md` 与 `docs/releases/<版本>.md` → `make_handoff.py` 重打交接包并刷新 `SHA256SUMS.txt`。

---

## [v0.3.4-workbuddy.7] — 2026-12-25

**定位**：UI 显示修正与引擎完整版本显示；exe 已重打（`BasaltLauncher-v0.3.4-ui-display.exe`）。发布正文见 `docs/releases/v0.3.4-workbuddy.7.md`。

### 变更（Changed）

- `web/index.html` + `web/app.js`：概览页移除逐卡 GPU 行（与「显存」卡片数字重复；单卡时完全一样），保留「显存」卡片；显卡明细在「监测」页。
- `web/style.css`：`#ov-model` / `#eng-cur-name` 改块级自动换行（`overflow-wrap:anywhere`）——`.hero-name` 的 flex 布局下 `text-overflow:ellipsis` 对纯文本不生效，长模型名（398px）在窄列（295px）被硬裁剪；带版本徽章的引擎标题保持 flex 不变。
- `launcher/engines.py`：新增 `_FULL_VERSION_RE`（解析 `0.10.0-ada.2` 类完整版本，负向先行排除 `-windows`/`-x64` 等平台标记）；`probe()` 在 exe 版本与文件夹名版本互为前缀扩展时取更具体的；`import_zip()` 解析完整版本；`_install_zip()` 防双后缀拼接。
- 数据修正：本机引擎文件夹 `basalt-v0.10.0-windows-x64` 重命名为正式发布名 `basalt-v0.10.0-ada.2-windows-x64`，`data/engines.json` 注册表路径同步（旧版启动器下载命名丢失后缀所致；新版 `_install_zip` 已保留后缀）。
- `verify_source_cpu.py`：概览布局断言同步（`ov-gpus` 顺序断言改为「已移除」断言）。

### 验证（2026-12-25，目标机 RTX 4070 Ti SUPER / 64 GB / i5-12600KF）

- `test_engine_monitor.py` 39 项、`test_preset_eligibility.py`、`selftest.py` 全过；`verify_source_cpu.py` `SOURCE HTTP VERIFY PASSED`；`test_takeover_exe.py` 9 项过；`verify_exe.py` `EXE E2E VERIFICATION PASSED`，发布 zip 重新生成（SHA-256 `87646d18…`）。
- 实机：概览页无重复 GPU 行；模型标题 1280px / 1000px 下均换行完整显示；引擎管理正确显示 `v0.10.0-ada.2` 与 `v0.11.0-ada.1`。

---

## [v0.3.4-workbuddy.6] — 2026-12-25

**定位**：Ada（sm_89）兼容与更新检查健壮性；exe 已重打（`BasaltLauncher-v0.3.4-ada-compat.exe`）。发布正文见 `docs/releases/v0.3.4-workbuddy.6.md`。

### 变更（Changed）

- `probe.py`：显卡算力检查放行 Ada（`cc.startswith(("12.", "8.9"))`），40 系不再被误报「需要 Blackwell」；提示文案注明 Ada fork 支持算力 8.9。
- `probe.py`：`cuda_info(engine_bin=None)`——系统找不到 cuBLAS 时改查引擎 `bin\` 目录的 `cublas64_13.dll` / `cublasLt64_13.dll`（`fixers.CUDA_DLLS`）；检测调用点传 `exe.parent`。
- `engines.py`：`_fetch_json()` 对瞬时网络/SSL 失败自动重试最多 3 次（1.5s/3s 退避）；3 次都失败才把真实异常（含 `getproxies()` 与 traceback）写入 `data/logs/fetch_debug.log`。

### 验证（2026-12-25，目标机 RTX 4070 Ti SUPER / 64 GB / i5-12600KF）

- 单元测试 9 项全过；已知噪声：`test_single_instance.py` 高负载下 1.5s 存活探测偶发超时（复跑即过）；`test_power.py` / `test_preset_eligibility.py` 解释器退出阶段 CLR 码（断言全过后才发生，pythonnet/LHM 后台线程收尾所致）。
- `verify_source_cpu.py` `SOURCE HTTP VERIFY PASSED`；`test_takeover_exe.py` 9 项过；`verify_exe.py` `EXE E2E VERIFICATION PASSED`，发布 zip 重新生成（SHA-256 `c249ffc6…`）。
- 实机：算力 8.9 检测 ok、cuBLAS 引擎目录检出、`/api/preset/eligible` `eligible=true`、更新检查（`engine_repo=KurrynDev13/Basalt-Ada`）检出 v0.11.0-ada.1、LHM 温度（ACPI 27.9°C）。
- 环境注记：GitHub 部分前端只发叶证书（缺 Sectigo E36 中间证书），Python/OpenSSL 报 `unable to get issuer certificate`；导入该中间证书（SHA-1 `566348E656E1FA6C4E2EE6725916E8F4E3738A07`）到用户 CA 存储可根治，启动器自动重试可缓解。

---

## [v0.3.4-workbuddy.5-handoff] — 2026-12-25

**定位**：只改脚本与文档，**不重打 exe**（`exe` 仍为 `v0.3.4-workbuddy.5` 的 `BasaltLauncher-v0.3.4-engine-monitor.exe`，SHA-256 `a422be2199afdc756becbd54d63e24c54f479bcca389dc7405d284e5a05b5ef3`）。目标是让项目能在另一台电脑上（或交给另一台电脑的 AI）零改动继续开发与发版。

**产物**

| 文件 | 说明 |
| --- | --- |
| `BasaltLauncher-v0.3.4-workbuddy-handoff.zip` | 交接包：`BasaltLauncher-handoff/` = `basalt-launcher/` 源码 103 文件 + 14 个测试/验证/打包脚本 + `HANDOFF.md` + `.gitignore`（约 6.5 MB） |
| `BasaltLauncher-v0.3.4-workbuddy-source.zip` | 纯源码快照刷新（`basalt-launcher/` 103 文件，含 `HANDOFF.md` 与 `docs/releases/`） |
| `CHANGELOG.md` / `HANDOFF.md` / `RELEASE-v0.3.4-workbuddy.5.md` / `SHA256SUMS.txt` | 同步到 `stage3/` |
| exe / Windows 发布 zip | **未变**（`a422be21…` / `cc778830…`） |

### 新增（Added）

- `build/_paths.py`：提供 `HERE` / `SRC` / `OUT_DIR`；`SRC` 自动定位同目录或上级的 `basalt-launcher/`；`OUT_DIR` 支持 `BASALT_OUT_DIR` 覆盖，工作区默认 `output/<id>/stage3/`，其他机器回退到 `<root>/release/`（自动创建）。
- `build/make_handoff.py`：白名单打包交接包（排除 `dist/ build/ data/ engines/ runtime/ logs/ __pycache__/ .venv/ .git/` 与 `*.pyc *.pyo *.log`），同步 `CHANGELOG.md`、`HANDOFF.md`、`RELEASE-<version>.md` 到 `stage3/`，并生成 `stage3/SHA256SUMS.txt`。
- `basalt-launcher/HANDOFF.md`：交接包结构、新机器 10 分钟上手、**给其他机器 AI 的启动提示词模板**、改动→验证→发布流水线、四种跨设备传递方式（交接包 / 私有 Git / GitHub Release / 不推荐直接拷工作区）、隐私安全清单、常见坑、目标机待确认项。
- `basalt-launcher/docs/releases/v0.3.4-workbuddy.5.md`：可直接粘贴到 GitHub Releases 的发布正文（本版重点、自上游 v0.3.4 以来累计变更、验证、资产与 SHA-256、升级说明、已知限制）。
- `stage3/SHA256SUMS.txt`：exe / Windows 发布 zip / handoff zip / source zip 的 SHA-256。

### 变更（Changed）

- 12 个测试/验证脚本不再硬编码 `C:\Users\computer\...`：`selftest.py`、`test_cpu_sensors.py`、`test_elevate.py`、`test_engine_monitor.py`、`test_gpu_pcie_temps.py`、`test_harness.py`、`test_power.py`、`test_preset_eligibility.py`、`test_single_instance.py`、`test_takeover_exe.py`、`verify_source_cpu.py`、`verify_exe.py` 改为 `from _paths import SRC`（`verify_exe.py` 另取 `OUT_DIR`）。
- `test_cpu_sensors.py`：第 3 节按系统实际状态断言（`elevated` / `driver` 与 `tm._is_elevated()` / `tm.pawnio_installed()` 比对），不再假设构建机未装 PawnIO；非管理员时才断言功耗为空、温度来自 ACPI 热区。
- `basalt-launcher/.gitignore`：新增 `engines/`；为 `*.spec` 与 `.version_info.txt` 增加 `!BasaltLauncher.spec`、`!.version_info.txt` 例外（打包必需，私有仓库必须跟踪）。

### 验证

- 2026-12-25 复跑：`test_engine_monitor.py` 39、`test_preset_eligibility.py` 18、`test_elevate.py` 53、`test_gpu_pcie_temps.py` 36、`test_harness.py` 17、`test_single_instance.py` 10、`test_takeover_exe.py` 9，以及 `test_power.py`、`test_cpu_sensors.py`、`selftest.py` 全过；`verify_source_cpu.py`（`verify25.log`）`SOURCE HTTP VERIFY PASSED`。
- 交接包在独立临时目录解压后复跑 `test_engine_monitor.py`、`test_preset_eligibility.py`、`test_single_instance.py`、`verify_source_cpu.py` 全过；`git init && git add -A` 检查：`BasaltLauncher.spec` 与 `.version_info.txt` 被跟踪，`data/ dist/ build/ __pycache__` 无泄漏。
- handoff zip / source zip 的 SHA-256 见 `stage3/SHA256SUMS.txt`（文档在包内，哈希写入包内会自引用，故单独成文件）。

### 已知限制

- 未重打 exe；`HANDOFF.md` 与 `docs/releases/` 只在源码与交接包中，不随 exe 分发。
- 新机器上运行 `test_takeover_exe.py` 与 `verify_exe.py` 前需先按 `HANDOFF.md` 打出 `basalt-launcher/dist/BasaltLauncher.exe`；`verify_exe.py` 会在 `release/` 重新生成 Windows 发布 zip。

---

## [v0.3.4-workbuddy.5] — 2026-12-24

**定位**：把 Basalt 引擎 `/metrics`、`/v1/status`、`/metrics?format=prometheus` 中原本未展示的四类可观测数据写进监测页：① KV 缓存 / KV 拒绝 / 抢占；② 专家分层占比、RAM/SSD 专家量与 PCIe 实测流量；③ 最近 TTFT、TTFT/排队等待 P95、完成原因与错误率；④ 加载百分比与完整运行状态机。顺带修复旧 Prometheus 文本解析「同名指标直接求和、标签丢失」的问题。

**产物**

| 文件 | 说明 |
| --- | --- |
| `BasaltLauncher-v0.3.4-engine-monitor.exe` | 单文件 exe（17,861,820 字节，SHA-256 `a422be2199afdc756becbd54d63e24c54f479bcca389dc7405d284e5a05b5ef3`） |
| `BasaltLauncher-v0.3.4-ada-workbuddy-windows-x64.zip` | 覆盖为同一 exe，结构 `BasaltLauncher/{BasaltLauncher.exe,data/,engines/}` |
| `BasaltLauncher-v0.3.4-workbuddy-source.zip` | 源码快照同步更新（含本节 CHANGELOG） |

### 新增（Added）

- **`launcher/telemetry.py`**
  - 重写 `_parse_prometheus()`：返回 `{series: [(name, labels, value)...], sums: {name: sum}}`，**保留每条样本标签**（`reason` / `tier` / `finished_reason` / `state` / `le` 等），同名 counter 不再盲目相加；直方图 `_bucket` 保留在 `series` 但同样不进 `sums`（兼容旧口径）。
  - 新增 `_prom_labeled` / `_prom_sum` / `_prom_histogram` / `_hist_quantile` / `_hist_avg`：按标签取指标；按 Prometheus 直方图桶线性插值计算 P50/P95（含 `+Inf` 桶处理）。
  - 新增 `_prom_extra()`：提取 `basalt_kv_refused_total{reason="admit|grow"}`、`basalt_requests_preempted`、`basalt_preemptions_total`、`basalt_preemption_seconds_total`、`basalt_kv_cache_used_tokens(_peak)`、`basalt_kv_cache_capacity_tokens`、`basalt_expert_lookups_total{tier="vram|peer|ram|ssd"}`、`basalt_requests_finished_total{finished_reason}`、`basalt_time_to_first_token_seconds`、`basalt_request_queue_time_seconds`、`basalt_request_duration_seconds`、`basalt_ram_experts_bytes`、`basalt_resident_budget_requested_bytes`、`basalt_experts_spilled(_bytes)`、`basalt_model_state` 等。
  - 新增 `_apply_monitor_view()`：把 JSON 与 Prometheus 两路合并为 `metrics.load` / `metrics.kv` / `metrics.experts` / `metrics.latency` 四块并保留原有 `metrics` 字段；不可用字段为 `None`，**不伪造 0**。状态机取 `live.state`（`unloaded/loading/asleep/idle/reading/generating`），缺失时依次由 `status.loading/asleep/loaded` 与 Prom `basalt_model_state` 兜底。
  - `engine_metrics()` 改为同时请求 `/metrics`（Accept: application/json）与 `/metrics?format=prometheus`（Accept: text/plain）：JSON 提供 `experts_map`、最近请求、hardware（PCIe RX/TX MB/s、H2D GB/s、KV 显存分项）；Prometheus 提供带标签计数与直方图。老版本仅返回 Prometheus 或仅返回 JSON 时均能降级；同时修复 Prom-only 路径 `generation_tokens_total` 指标名（原来误读 `generated_tokens_total`）。
  - 新增字段摘要：
    - `metrics.kv`：`used_tokens / capacity_tokens / fill_pct / used_peak_tokens / refused_admit / refused_grow / refused_total / preempted_now / preemptions_total / preemption_seconds / gpu_kv_bytes`
    - `metrics.experts`：`lookups{vram,peer,ram,ssd} / lookup_total / lookup_pct / map_counts[4] / map_pct[4] / map_sampled / map_total / ram_experts_bytes / budget_bytes / spill_experts / spill_bytes / expert_total / expert_slots / last_request{hit_pct,pcie_pct,ssd_pct} / pcie[{index,name,rx_mb_s,tx_mb_s,h2d_gbps,expert_slots}]`
    - `metrics.latency`：`ttft_last_s / ttft_p50_s / ttft_p95_s / ttft_avg_s / ttft_count / ttft_source / queue_p50_s / queue_p95_s / queue_avg_s / queue_count / queue_wait_now_s / elapsed_last_s / duration_avg_s / finish_counts / finish_source / finished_total / error_count / error_rate_pct / length_count / length_rate_pct`
    - `metrics.load`：`{kind, percent, gib}`；另含 `metrics.state`、`metrics.phase`、`metrics.loaded`、`metrics.asleep`、`metrics.uptime_s`。
- **`web/index.html` / `web/style.css` / `web/app.js`**
  - **引擎卡**：标题右侧 `#ens-state` 改为显示真实状态（空闲 / 读取提示词 / 生成中 / 思考中 / 回答中 / 工具调用 / 加载中 / 休眠中 / 未加载），新增 `#ens-load` 进度条（`percent` 百分比，未知百分比时 indeterminate 动画）与 `#ens-load-meta`（加载/唤醒权重 + 已放置 GiB）。
  - **`#ens-kv-card`（KV 缓存与抢占）**：占用率大数字 + 进度条（≥75% 变琥珀、≥90% 变红）；四格指标「已用 tokens / 容量 tokens / 拒绝 admit / grow / 当前 / 累计抢占」；悬停脚注显示 KV 峰值 tokens、抢占累计耗时秒、KV 显存字节；容量缺失时提示该模型未报告弹性 KV 容量。
  - **`#ens-latency-card`（延迟与完成质量）**：最近 TTFT、TTFT P95、排队等待 P95、错误率；`#lat-finish` 渲染完成原因 chips（正常停止 / 达到长度上限 / 已取消 / 客户端断开 / 错误 / KV 空间不足及各自次数与占比，error/room 标红、length 标黄）；脚注显示 P50/平均、当前排队最长等待、最近耗时、截断率与数据来源说明。
  - **`#ens-expert-card`（专家分层与 PCIe）**：四层堆叠条 + 图例（优先使用 `basalt_expert_lookups_total{tier}` 累计查询分布及次数；缺失时退回 `experts_map` 驻留采样分布并注明）；四格指标「内存专家 / SSD 溢出专家（数量 · 字节）/ 最近请求专家命中 / PCIe 实测流量（↓rx ↑tx MB/s）」；脚注显示显存专家槽/总专家、内存预算、SSD 溢出数、最近请求显存命中/PCIe 读取/SSD 回退百分比，以及每卡 RX/TX MB/s 与 H2D GB/s。
  - `app.js` 新增 `ensStateLabel`、`fmtSeconds`、`fmtSize0`、`setText`、`renderEngineKv`、`renderEngineExperts`、`renderEngineLatency`，在 `renderEngineStats()` 内调用；`style.css` 新增 `.ens-load`、`.grid2`、`.stats4`、`.kv-value`、`.bar i.kv.warn/.full`、`.tier-bar`、`.tier-legend`、`.finish-chips`、`.finish-chip` 等，沿用现有明暗主题变量，新增 900px / 720px 响应式断点。
- **`web/i18n/{en,ja,zh-TW}.json`**：各 +70 条监测页新增文案（含动态模板），三份均为 **833 条**。
- **`build/test_engine_monitor.py`**（新测试，**39 项**）：标签保留与求和兼容、直方图分位数、JSON+Prom 全量、Prom-only、JSON-only 降级（拒绝/累计缺失为 `None`、抢占由 `/v1/status` 兜底）、引擎不可达。

### 变更（Changed）

- `web/index.html` 监测页顺序：引擎卡 → 双列 `KV 缓存与抢占` + `延迟与完成质量` → 全宽 `专家分层与 PCIe` → 专家图卡片；原有功耗栏/四列硬件卡/专家图位置不变。
- `build/verify_source_cpu.py`、`build/verify_exe.py`：新增四张卡片 HTML/顺序、JS 函数、CSS 类与 i18n 833 条断言。

### 验证

- `build/test_engine_monitor.py`：**39 项**全过（`ENGINE MONITOR TESTS PASSED`）。
- `build/verify_source_cpu.py`（`verify23.log`）：`SOURCE HTTP VERIFY PASSED`。
- `build/verify_exe.py`（`verify24.log`）：`EXE E2E VERIFICATION PASSED`，覆盖打包版内嵌新 HTML/JS/CSS 与三语字典、接口、单实例与目录隔离，无残留进程。
- `dist/BasaltLauncher.exe`、`stage3/BasaltLauncher-v0.3.4-engine-monitor.exe` 与 `BasaltLauncher-v0.3.4-ada-workbuddy-windows-x64.zip` 内 exe 三者 SHA-256 一致（`a422be21…`）。

### 已知限制

- 构建机没有运行中的 Basalt 引擎且无 NVIDIA 显卡，新增卡片在「引擎未运行」时仅显示占位与随后端返回的降级说明；真实 `metrics` 读数、直方图分位数、24576 专家分层与 4070 Ti Super 的 PCIe 流量曲线需在目标机启动引擎并发送请求后确认。
- `/metrics` JSON 与 `/metrics?format=prometheus` 为两次 GET（每 2 秒轮询一次），比旧版多一次本机请求；若旧版引擎不识别 `?format=prometheus` 则自动跳过/回退。
- 排队等待 P95 依赖 Prometheus 直方图；仅 JSON 模式下为 `—`（不会用当前排队时间冒充历史 P95）。完成原因在无 Prom 时按最近 12 条请求估算并标注来源。

---

## [v0.3.4-workbuddy.4] — 2026-12-24

**定位**：把「套用 4070 Ti Super 推荐参数」从「一键配置 → WorkBuddy」中拆出，成为模型管理页里**独立的设置卡片**，并增加硬件自动检测：只有检测到目标机配置才显示该卡片（按钮与说明），其他机器完全不出现，同时后端拦截非目标机的直接调用。

**匹配条件**（`launcher/workbuddy.py:preset_eligibility`，全部满足才 `eligible=True`）

1. `nvidia-smi` 检测到 GPU 名称含 `4070 ti super`（大小写不敏感），且 `vram_total_mib >= 15360`（16 GB 标称 16384 MiB 留少量余量）；
2. 物理内存总量 `>= 60 GiB`（64 GB 标称实际约 63.9 GiB）；
3. CPU 名称含 `12600kf`；
4. `cpu.features` 中 `AVX2 == True` 且 `AVX-512F == False`（无 AVX-512）。

**产物**

| 文件 | 说明 |
| --- | --- |
| `BasaltLauncher-v0.3.4-preset-auto.exe` | 单文件 exe（17,840,085 字节，SHA-256 `b8563612aa99f50930f4327a0b0c623cd1d9fe0d969eb840519309fd622ca809`） |
| `BasaltLauncher-v0.3.4-ada-workbuddy-windows-x64.zip` | 覆盖为同一 exe，结构 `BasaltLauncher/{BasaltLauncher.exe,data/,engines/}` |
| `BasaltLauncher-v0.3.4-workbuddy-source.zip` | 源码快照同步更新（含本节 CHANGELOG） |

### 新增（Added）

- **`launcher/workbuddy.py`**：常量 `PRESET_GPU_KEY` / `PRESET_GPU_MIN_VRAM_MIB=15360` / `PRESET_MIN_RAM_GIB=60` / `PRESET_CPU_KEY`；`preset_eligibility(hw)` 接收 `telemetry.snapshot()`，返回 `{eligible, reason, gpu, vram_gib, ram_gib, cpu}`；缺项/检测失败一律 `eligible=False`，`reason` 中文说明匹配结果或缺失项。
- **`launcher/api.py`**
  - `GET /api/preset/eligible` → `{"ok": True, **wb.preset_eligibility(telemetry.snapshot())}`；
  - `POST /api/preset/apply` 增加后端守护：非目标机返回 `403` 与 `{"ok": False, "error": "未检测到 4070 Ti Super 16 GB / 64 GB 内存 / 12600KF 配置，不能套用该推荐参数", "reason": ...}`，不写 `settings.json`。
- **`web/index.html`**
  - 「一键配置 → WorkBuddy」说明删去推荐参数描述，按钮行只保留 `md-wb-config` / `md-wb-copy`；
  - 新增独立卡片 `<div class="card" id="preset-4070-card" hidden>`，含标题「4070 Ti Super 推荐参数」、右侧 `#preset-4070-match` 匹配摘要、说明与 `#md-preset-apply` 按钮；**默认 `hidden`，不匹配时不显示按钮与说明**。
- **`web/app.js`**：新增 `loadPresetEligibility()` 调 `/api/preset/eligible`，仅在 `eligible===True` 时 `card.hidden=false` 并填入匹配摘要；`go("models")` 时调用；`#md-preset-apply` 若收到 403 则重新检测并隐藏卡片。
- **`web/i18n/{en,ja,zh-TW}.json`**：各新增 6 条（独立设置标题、新 WorkBuddy 说明片段、推荐参数说明、确认弹窗、403 拒绝提示），三份均为 763 条。
- **`build/test_preset_eligibility.py`**（新测试，18 项）：覆盖目标机匹配、大小写、更大内存、非 Super / 显存不足 / 内存不足 / CPU 不符 / AVX-512F 存在 / 无 AVX2 / features 缺失 / 空快照、不匹配原因、API 判定与 403 拦截且 `settings.json` 未改动、独立卡片默认隐藏与 WorkBuddy 说明解耦。

### 变更（Changed）

- `build/verify_source_cpu.py`、`build/verify_exe.py`：新增独立卡片、`/api/preset/eligible`、403 守护与 i18n 763 条断言，并覆盖打包版内嵌资源。

### 验证

- `build/test_preset_eligibility.py`：**18 项**全过（`PRESET ELIGIBILITY TESTS PASSED`）。
- `build/verify_source_cpu.py`：`SOURCE HTTP VERIFY PASSED`（源码模式下本机 `eligible=False`，`/api/preset/apply` 返回 403）。
- `build/verify_exe.py`（`verify22.log`）：`EXE E2E VERIFICATION PASSED`，覆盖打包版内嵌 `index.html` / `app.js`、`/api/preset/eligible`、403 守护、单实例与目录隔离，无残留进程。
- `dist/BasaltLauncher.exe`、`stage3/BasaltLauncher-v0.3.4-preset-auto.exe` 与 `BasaltLauncher-v0.3.4-ada-workbuddy-windows-x64.zip` 内 exe 三者 SHA-256 一致（`b8563612…`）。

### 已知限制

- 匹配条件按用户给出的目标机（RTX 4070 Ti Super 16 GB / 64 GB DDR4 / i5-12600KF 无 AVX-512）设定；若日后更换其中任一硬件，卡片会自动隐藏（仍需这套参数时可调 `preset_eligibility` 的阈值或条件）。
- 目标机首次进入「模型管理」页才会异步请求 `/api/preset/eligible` 并显示卡片；构建机无 NVIDIA 独显，真机显示效果待目标机确认。

---

## [v0.3.4-workbuddy.3] — 2026-12-24

**定位**：纯前端结构调整——把「模型管理 → 一键配置」卡片内的 **WorkBuddy** 与 **DeepSeek Harness** 两个区块都显式标为统一的二级标题，使「一键配置」与下属两个配置目标形成清晰的层级关系。后端接口、遥测、提权与 PawnIO 安装逻辑均未改动。

**产物**

| 文件 | 说明 |
| --- | --- |
| `BasaltLauncher-v0.3.4-subhead.exe` | 单文件 exe（17,836,734 字节；SHA-256 `a6b17310d8edd107f7c544edfa1eef8fa514479580665646ded5e5af335509f1`） |
| `BasaltLauncher-v0.3.4-ada-workbuddy-windows-x64.zip` | 覆盖为同一 exe，结构 `BasaltLauncher/{BasaltLauncher.exe,data/,engines/}` |
| `BasaltLauncher-v0.3.4-workbuddy-source.zip` | 源码快照同步更新（含本节 CHANGELOG） |

### 变更（Changed）

- **`web/index.html`**（模型管理页「一键配置」卡片）
  - 新增 `<h3 class="sub-head"><span>WorkBuddy</span></h3>`，置于原 WorkBuddy 说明与按钮之前；原先该区块没有独立标题。
  - 原 `<div class="card-head mt"><span>DeepSeek Harness</span><span class="hint" id="md-dsh-detect">…</span></div>` 改为同一 `<h3 class="sub-head">`（保留右侧 `#md-dsh-detect` 检测状态），两者标题样式完全一致。
  - 所有 ID、按钮文案与顺序不变（`md-wb-config` / `md-wb-copy` / `md-preset-apply` / `md-dsh-config` / `md-dsh-copy` / `md-wb-state` / `md-dsh-state`），后端与 `app.js` 无需适配。
- **`web/style.css`**（新增 `.sub-head`，位于 `.card-head.mt` 之后）
  - 卡片内二级标题：顶部 1px 浅分隔线 + 上方留白，字号 12.5px / 字重 650，与前导 3×12px 蓝色强调竖条；`color:var(--text)`、`--line-soft`、`--accent` 均跟随明/暗主题。
  - `.sub-head:first-of-type` 去掉分隔线，让卡片内第一个二级标题紧贴主标题；第二个二级标题用分隔线与上一区块分开。
  - 右侧 `.hint` 自动右对齐（flex `space-between`），DeepSeek Harness 的检测状态位置不变。
- **`build/verify_source_cpu.py`、`build/verify_exe.py`**：各新增一条断言，检查「一键配置」内两个 `<h3 class="sub-head">` 标题与 `.sub-head{` 样式存在。

### 验证

- `build/verify_source_cpu.py`（`verify19.log` 同口径）：`SOURCE HTTP VERIFY PASSED`，含新增的二级标题断言。
- `build/verify_exe.py`（`verify21.log`）：`EXE E2E VERIFICATION PASSED`，覆盖打包版内嵌 `index.html` / `style.css`、HTTP 接口、LHM 降级、单实例与目录隔离，无残留进程。
- `dist/BasaltLauncher.exe`、`stage3/BasaltLauncher-v0.3.4-subhead.exe` 与 `BasaltLauncher-v0.3.4-ada-workbuddy-windows-x64.zip` 内 exe 三者 SHA-256 完全一致（`a6b17310…`）。

### 已知限制

- 仅前端视觉/语义结构调整；目标机仍按上一节说明确认 UAC 弹窗、PawnIO 静默安装与真机传感器读数。

---

## [v0.3.4-workbuddy.2] — 2026-12-24

**定位**：把 PawnIO 驱动安装程序（官方 `PawnIO_setup.exe` 2.2.0）原样内置进启动器，替代上一版的「浏览器打开下载页」：监测页按钮改为 **「安装 PawnIO 驱动」**，点击后经 UAC 授权静默安装（`-install -silent`），安装完成自动重载传感器与刷新界面，无需手动下载、无需重启启动器。上一版（`v0.3.4-workbuddy.1`）的提权重启机制保留不变。

**产物**

| 文件 | 说明 |
| --- | --- |
| `BasaltLauncher-v0.3.4-pawnio.exe` | 单文件 exe（17.01 MB，比上一版 +3.4 MB = 内置安装程序原大小；SHA-256 `ae3f890f…`） |
| `BasaltLauncher-v0.3.4-ada-workbuddy-windows-x64.zip` | 覆盖为同一 exe（16.81 MB），结构 `BasaltLauncher/{BasaltLauncher.exe,data/,engines/}`；与独立 exe SHA-256 一致 |
| `BasaltLauncher-v0.3.4-workbuddy-source.zip` | 源码快照（含 `launcher/vendor/pawnio/`） |

### TL;DR

- **能内置**：PawnIO 安装程序自身声明 `This installer can be redistributed unmodified.`（可在二进制 UTF-16LE 字符串里查到），项目许可证为 **GPL-2.0**（`namazso/PawnIO`）。因此把官方 2.2.0 安装包**未修改**地放进 `launcher/vendor/pawnio/`，并附带 GPL-2.0 许可证全文与来源说明。
- **完整性**：启动器运行前对内置 `PawnIO_setup.exe` 做 SHA-256 校验（`1f519a22e47187f70a1379a48ca604981c4fcf694f4e65b734aaa74a9fba3032`，3,410,960 字节，与 GitHub Release API 的 asset digest 一致）；缺失或被篡改则拒绝执行并自动回退到「浏览器打开下载页」。
- **安装流程**：`POST /api/elevate/pawnio/install` → 后台线程执行 `PawnIO_setup.exe -install -silent`：
  - 启动器**已是管理员**：直接 `subprocess.run` 起子进程（不再弹 UAC），拿真实退出码；
  - 启动器**非管理员**：`ShellExecuteExW(verb="runas", ...)` 触发 UAC 授权并等待进程退出（用户点「否」→ 错误码 1223 → 状态 `cancelled`）。
  - 退出码 `0` → `installed`；`3010` / `1641` → `reboot`（需重启 Windows）；`5` → 提示被拒绝；其他 → `error` 并带退出码。
- **装完即生效**：成功后调用 `telemetry.reset_cpu_sensors()` 让采样线程**重新加载 LibreHardwareMonitor（先 `Close()` 旧 Computer 再 `Open()`）并刷新 `driver` 标记**；前端轮询 `GET /api/elevate/pawnio/status` 到终态后刷新 `/api/hw`（并在 2.6 秒后再刷一次等首次采样）。若启动器仍是非管理员，界面只剩「以管理员身份重启」按钮，点它提权即可读到核心温度/封装功耗。
- **仅本机可触发**：`/api/elevate/pawnio/install` 拒绝局域网远端（`self._remote()` → 403）。

### 新增（Added）

- **`launcher/vendor/pawnio/`**（新目录，随 PyInstaller `datas=[('launcher/vendor','launcher/vendor')]` 一起打包）
  - `PawnIO_setup.exe`：官方 2.2.0 安装程序，未修改。数字签名有效（`CN=namazso.eu`，`GLOBALTRUST 2015 CODESIGNING`）。命令行：`[-install] [-uninstall] [-unrestricted] [-debuginfo] [-silent]`。
  - `LICENSE-PawnIO-GPL-2.0.txt`：GPL-2.0 全文（来自 `namazso/PawnIO` 的 `COPYING`）。
  - `README.txt`：版本、来源 URL、SHA-256、字节数、再分发依据、调用参数与卸载方式。
- **`launcher/elevate.py`** 追加 PawnIO 安装段（原有提权重启逻辑未改）
  - 常量：`PAWNIO_VERSION="2.2.0"`、`PAWNIO_FILE="PawnIO_setup.exe"`、`PAWNIO_REL="pawnio/PawnIO_setup.exe"`、`PAWNIO_SHA256`、`PAWNIO_INSTALL_ARGS="-install -silent"`、`SEE_MASK_NOCLOSEPROCESS` / `SEE_MASK_NOASYNC`、`SW_HIDE`。
  - `_vendor_file(rel)`：按 `sys._MEIPASS/launcher/vendor`、`sys._MEIPASS/vendor`、`launcher/vendor` 顺序找文件（源码/打包通用）。
  - `pawnio_installer()`：返回 `(Path | None, 错误文案)`；缺失 → `"内置 PawnIO 安装程序缺失"`；SHA-256 不符 → `"内置 PawnIO 安装程序校验不通过（文件被修改）"`。
  - `_pawnio_detected()`：调 `telemetry.pawnio_installed()`（注册表优先，LHM 兜底）。
  - 状态机 `_pawnio_state` / `pawnio_status()`：字段 `state`（`idle/installing/installed/reboot/cancelled/error`）、`message`、`code`、`running`、`at`、`version`、`sha256`、`bundled`、`bundle_error`、`installed`、`elevated`。
  - `_SHELLEXECUTEINFOW`（64 位 112 字节）+ `_shell_execute_ex_runas(exe, params, cwd)`：`ShellExecuteExW` 的 `runas`，`GetLastError()==1223` → `(False, 1223, "cancelled")`；`WaitForSingleObject(hProcess, 300000)` 超时 → 错误；`GetExitCodeProcess` 取退出码；`CloseHandle(hProcess)` 收尾。
  - `_run_pawnio_installer(exe)`：`is_elevated()` 时 `subprocess.run([exe, "-install", "-silent"], cwd=exe.parent, timeout=300, creationflags=CREATE_NO_WINDOW)`；否则走 `_shell_execute_ex_runas`。
  - `_describe_pawnio_code(code)`：0/3010/1641/1223/5/其他 的中文说明；`_refresh_cpu_sensors()` → `telemetry.reset_cpu_sensors()`。
  - `_pawnio_worker(exe)`：执行安装 → 更新状态 → 成功/需重启时刷新传感器。
  - `install_pawnio()`：仅 Windows；内置文件缺失/哈希不符返回 `(False, 原因, {"fallback": True, "state": "idle"})`（前端据此回退下载页）；已安装返回 `(True, "已检测到 PawnIO 驱动，无需重复安装", {"state": "installed"})`；安装中重复调用返回当前 `installing` 状态不重起线程；否则置 `installing` 并起 daemon 线程 `pawnio-install`。
- **`launcher/api.py`**
  - `GET /api/elevate/pawnio/status` → `elevate.pawnio_status()`（需通过常规 API 登录闸门）。
  - `POST /api/elevate/pawnio/install`（无参数）→ 仅本机；`{"ok", "message", "error", "state", ...}`；`fallback` 在响应里直接透传。
  - 原 `POST /api/elevate/pawnio` 保留，作为内置安装程序不可用时的回退（浏览器打开发布页）。
- **`launcher/telemetry.py`**
  - `pawnio_installed()`（公开；`_pawnio_installed` 为兼容别名）：**先查注册表** `HKLM\SOFTWARE\Microsoft\Windows\CurrentVersion\Uninstall\PawnIO` 与 `HKLM\SOFTWARE\WOW6432Node\...\Uninstall\PawnIO`（安装完成即写入，不依赖 LHM 内部缓存），查不到再回退 `PawnIo.IsInstalled`。
  - `_cpu_sensor["reload"]=False`；`_cpu_sensor_loop()` 由 `tried` 改为 `first`/`reload`：检测到 `reload` 时先 `lhm["computer"].Close()`，再 `_load_lhm()` 并刷新 `driver`。
  - `reset_cpu_sensors()`：置 `reload=True` 并立即刷新 `driver`。
- **前端（`web/app.js`）**
  - 新状态量 `hwPawnioBusy`、`hwPawnioTimer`；`hwFixActionsHtml` 中 PawnIO 按钮文案改为 `t("安装 PawnIO 驱动")` / `t("正在安装 PawnIO 驱动…")`（安装中禁用）。
  - `installPawnio()`：`POST /api/elevate/pawnio/install`；成功开始轮询；`res.fallback` → toast「内置安装程序不可用，已改为打开下载页」并调 `openPawnioDownload()`；失败 toast 原因。
  - `pollPawnioInstall()`：每 800ms 轮询状态，`installing` 继续等；`installed` → toast「PawnIO 驱动已安装」+ 立即 `refreshHw()`，2.6 秒后再刷一次；`reboot` → toast 需重启 Windows；`cancelled` / `error` → 对应提示并恢复按钮。
  - `setPawnioBusy()` / `stopPawnioPoll()` 辅助；`ensureHwTips()` 的 click 委托里 `.hw-fix-pawnio` 改走 `installPawnio()`。
  - `cpuTempHint` / `cpuPowerHint` 文案改为指向「安装 PawnIO 驱动」。
- **前端（`web/i18n/{en,ja,zh-TW}.json`）**：各移除 `下载 PawnIO 驱动`，新增 13 条（`安装 PawnIO 驱动`、`正在安装 PawnIO 驱动…`、`正在安装 PawnIO 驱动…如出现系统弹窗请点「是」`、`PawnIO 驱动已安装`、`PawnIO 已安装，需重启 Windows 后生效`、`PawnIO 驱动安装失败`、`已取消 PawnIO 驱动安装（未同意 UAC 弹窗）`、`内置安装程序不可用，已改为打开下载页`、`请求安装 PawnIO 驱动失败`、两条 `需安装 PawnIO 驱动（…「安装 PawnIO 驱动」…）` 提示、`正在请求管理员授权并安装 PawnIO 驱动…`、`已检测到 PawnIO 驱动，无需重复安装`）。三份均为 757 条。

### 变更（Changed）

- 监测页操作条按钮：**「下载 PawnIO 驱动」→「安装 PawnIO 驱动」**（就地静默安装，不再跳浏览器）。
- 提示浮层文案同步为「点卡片里的「安装 PawnIO 驱动」」。
- 上一版「已知限制」中“安装后需重启启动器才会生效 / 只做到打开下载页”一条在本版被替代：安装成功即热重载 LHM；仅在退出码 3010/1641 时需要重启 Windows。

### 验证

- `build/test_elevate.py`：**53 项**全过（原 27 项 + 新增 26 项）。新增覆盖：内置文件存在与 SHA-256/字节数、安装包内 `This installer can be redistributed unmodified.` 与 `-silent` 字样、`SHELLEXECUTEINFOW` 大小（x64 112 字节）、退出码映射、`install_pawnio` 全状态机（成功 0 → installed+刷新、3010 → reboot、取消 1223 → cancelled、退出码 5 → error、启动失败 → error、已安装 → 无需重复、安装中重复请求 → 返回 installing、哈希不符/文件缺失 → fallback）、`telemetry.reset_cpu_sensors` 置 reload、源码接线与三语字典断言。**不弹真实 UAC、不改真实注册表**。
- `build/verify_source_cpu.py`（`verify19.log`）、`build/verify_exe.py`（`verify20.log`）全部通过：新增 `GET /api/elevate/pawnio/status` 在源码与打包版均返回 `bundled=true`、`version=2.2.0`、`sha256` 一致、`bundle_error=""`（证明 PyInstaller 单文件解包后内置安装程序完整性也正确）。
- 打包版 exe：`17,836,761` 字节；`dist` / `stage3` / zip 内 exe 三者 SHA-256 均为 `ae3f890fef980524deaa37d1972740e3be33966432e855c3e6126d968e02ba8f`。

### 已知限制（待目标机实测）

- 构建机不是管理员、未装 PawnIO，因此**真实的 UAC 弹窗、静默安装落盘、安装后热重载 LHM 读出 CPU 核心温度/封装功耗**这条完整链路未在本机执行过；状态机与退出码分支均由 mock 覆盖。目标机上首次点「安装 PawnIO 驱动」若失败，请把 toast 文案（含退出码）或 `GET /api/elevate/pawnio/status` 的 JSON 发回排查。
- 静默模式按官方 `-silent` 不显示安装界面，用户只会看到 UAC 授权弹窗；发布者显示为安装程序的数字签名 `namazso.eu`。
- 内置安装程序是官方二进制原样分发；升级到新的 PawnIO 版本需同时替换 `vendor/pawnio/PawnIO_setup.exe`、`LICENSE-PawnIO-GPL-2.0.txt`、`README.txt` 以及 `elevate.py` 的 `PAWNIO_VERSION` / `PAWNIO_SHA256`（并同步测试与验证脚本里的哈希断言）。
- 非管理员启动器安装完成后仍须点「以管理员身份重启」才能读到 MSR 传感器（驱动安装与管理员令牌是两件事）。

---

## [v0.3.4-workbuddy.1] — 2026-12-24

**定位**：解决监测页 CPU 核心温度 / CPU 封装功耗「需要管理员权限」的操作门槛——在页面内直接发起 UAC 提权并以管理员身份重启启动器；缺 PawnIO 驱动时给出下载入口。上一版（`v0.3.4-workbuddy`）的内容见下一节。

**产物**

| 文件 | 说明 |
| --- | --- |
| `BasaltLauncher-v0.3.4-elevate.exe` | 单文件 exe（14.7 MB，含内置 LHM 及依赖 DLL、前端与提权模块），SHA-256 `75086e6d…` |
| `BasaltLauncher-v0.3.4-ada-workbuddy-windows-x64.zip` | 覆盖为同一 exe，结构 `BasaltLauncher/{BasaltLauncher.exe,data/,engines/}`；与独立 exe SHA-256 一致 |

### TL;DR

- **不能静默自动提权**（Windows 安全边界，普通进程无法绕过 UAC），改为**弹出系统 UAC 授权窗口**：
  监测页的「温度」卡片与「功耗」卡片在 `cpu_sensors.elevated === false` 时显示 **「以管理员身份重启」** 按钮；点击后 `ShellExecuteW(..., "runas", ...)` 触发 UAC，用户点「是」后旧实例在 0.8 秒后退出、以管理员令牌重新启动的新实例接管单实例锁与同一端口（数据目录不变），无需手动右键。
- 若 `cpu_sensors.driver === false`（未装 PawnIO 驱动），同一操作条显示 **「下载 PawnIO 驱动」**，在默认浏览器打开官方发布页（不自动下载/执行安装程序）。
- 提示浮层与 `cpuTempHint` / `cpuPowerHint` 文案同步改为指向按钮；i18n 三语新增 13 个词条。
- 顺带修复单实例互斥体句柄处理：`CreateMutexW` 失败（`ERROR_ALREADY_EXISTS`）时立刻关闭本次拿到的句柄，避免新实例在等待旧实例期间「自己把互斥体引用住」，导致接管重试永远失败。

### 新增（Added）

- **`launcher/elevate.py`**（新模块）
  - `is_elevated()`：`shell32.IsUserAnAdmin()`。
  - `_launch_target()`：打包模式（`cfg.FROZEN`）返回 `(sys.executable, [])`；源码模式返回 `(sys.executable, [<app.py 绝对路径>])`（`sys.argv[0]` 不是 `.py` 时回落到 `APP_DIR/app.py`）。
  - `build_command(port, takeover_pid=None)` → `[程序, ...(app.py), "--port", str(port), "--elevated-restart", "--takeover", str(old_pid)]`；`takeover_pid` 缺省为 `os.getpid()`；**不带** `--no-window` / `--autostart` / `--open-only`（新实例要正常打开窗口）。
  - `restart_as_admin(port)`：`ctypes.WinDLL("shell32", use_last_error=True)` 调 `ShellExecuteW(None, "runas", program, params, str(cfg.APP_DIR), SW_SHOWNORMAL)`；`restype=c_void_p`（64 位 HINSTANCE）。判定与文案：
    - 返回值 `> 32` → 成功 `{ok: true, message, port, command}`；
    - `GetLastError() == 1223` → `"已取消管理员授权（未同意 UAC 弹窗）"`；
    - 返回 5 → 系统拒绝（账户非管理员组 / 组策略 / 安全软件拦截）；返回 2 → 找不到程序；其余见 `_SHELL_ERRORS`；
    - 已是管理员 → 400 `"当前已是管理员权限，无需提权"`；端口非法 → 400。
  - `open_pawnio()`：Windows 下 `os.startfile(PAWNIO_URL)`，`PAWNIO_URL = https://github.com/namazso/PawnIO.Setup/releases`。
- **`launcher/api.py`**
  - `POST /api/elevate`（无参数）：取当前 `server_address[1]` 作为 `--port`；调 `elevate.restart_as_admin(port)` 并返回 `{ok, message, error, port, command}`；**成功时**启动延迟线程 `time.sleep(0.8) → os._exit(0)` 让旧实例退出；失败（UAC 取消/拒绝）旧实例不退出。
  - `POST /api/elevate/pawnio`：`{ok, url, error}`。
- **`launcher/main.py`**
  - 新增参数 `--elevated-restart`（提权重启触发）与 `--takeover <pid>`（要等待退出的旧实例 PID）。
  - `_wait_process_exit(pid, timeout=18.0)`：`OpenProcess(SYNCHRONIZE)` + `WaitForSingleObject` 等旧进程真正退出（`argtypes` 全部显式声明，64 位安全）；PID 为空/自身/不存在立即返回。
  - 启动顺序：等待旧 PID 退出（记日志 `提权重启：等待旧实例 <pid> 退出（已结束/等待超时）`）→ `acquire_single_instance()` → 若 `--elevated-restart` 仍未拿到锁，再重试最多 8 秒 → 记 `提权重启：已接管单实例` 或 `提权重启：旧实例仍在运行，按已有实例处理`。原有「已有实例探活 5 秒、不可达则自起服务」逻辑不变。
  - `acquire_single_instance()` 重写：用 `ctypes.WinDLL("kernel32", use_last_error=True)`、`restype=c_void_p`；`ERROR_ALREADY_EXISTS` 时立即 `CloseHandle` 本次句柄并返回 `False`（不覆盖本进程已持有的 `_MUTEX`）。
- **前端**
  - `web/index.html`：`#hw-temp-card` 与 `#hw-power-card` 在 `.meter-foot` 之后各增加 `<div class="hw-fix" id="hw-temp-fix|hw-power-fix" hidden></div>`。
  - `web/style.css`：`.hw-fix`（flex 换行 + 8px 间距）、`.hw-fix[hidden]{display:none}`、`.hw-fix .hw-fix-tip`、禁用态样式。
  - `web/app.js`（插在 `ensureHwTips` 前，状态量 `hwFixSig/hwFixBusy/hwElevatePending`）：
    - `hwFixActionsHtml(cs)`：`elevated === false` → 按钮「以管理员身份重启」；`driver === false` → 按钮「下载 PawnIO 驱动」；两者都不缺 → 空；附说明「CPU 核心温度与封装功耗需要管理员权限 + PawnIO 驱动」。请求中/等待授权中按钮禁用并改文案（「正在请求管理员权限…」/「等待管理员授权…」）。
    - `renderHwFix()`：计算 HTML 并与 `hwFixSig` 比较，变化时才写入两个容器；在 `renderMonitor()` 的 `drawHwCharts(hw)` 之后调用（2 秒轮询）。
    - `requestElevate()`：`POST /api/elevate`；成功 → `hwElevatePending = true` + toast（服务端 message，自动命中 i18n 字典）；失败 → 恢复按钮 + toast 显示 `error`；fetch 抛错（旧实例已退）按「已发出请求」处理。
    - `openPawnioDownload()`：`POST /api/elevate/pawnio`。
    - `ensureHwTips()` 里一次性给 `#page-monitor` 绑定 click 委托（`.hw-fix-elevate` → `requestElevate`，`.hw-fix-pawnio` → `openPawnioDownload`）。
    - `cpuTempHint` / `cpuPowerHint` 文案：`"需以管理员身份运行启动器（点卡片里的「以管理员身份重启」）"`、`"需管理员权限（点「以管理员身份重启」自动提权）"`、`"需安装 PawnIO 驱动（点「下载 PawnIO 驱动」）…"`。
  - `web/i18n/{en,ja,zh-TW}.json`：各 +13 条（按钮 / 状态 / toast / 服务端消息），key 为中文原文：`以管理员身份重启`、`下载 PawnIO 驱动`、`CPU 核心温度与封装功耗需要管理员权限 + PawnIO 驱动`、`等待管理员授权…`、`正在请求管理员权限…`、`已请求管理员权限，请在系统弹窗中点击「是」`、`已发出管理员授权请求：若没有出现系统弹窗，请刷新页面重试`、`请求管理员权限失败`、`已在浏览器打开 PawnIO 下载页`、`打开 PawnIO 下载页失败`、`已请求管理员权限；请在系统弹窗中点击「是」，启动器将以管理员身份自动重启`、`已取消管理员授权（未同意 UAC 弹窗）`、`当前已是管理员权限，无需提权`。
- **测试**
  - `build/test_elevate.py`（27 项）：命令行构造（源码/打包/默认 PID）、假 `ShellExecuteW` 验证成功/取消 1223/拒绝 5/找不到 2/已是管理员/非法端口、`open_pawnio`、`_wait_process_exit` 真实等待子进程、互斥体失败不持句柄且释放后可再取、源码接线检查（路由/HTML/JS/CSS）。不弹真实 UAC。
  - `build/test_takeover_exe.py`（9 项）：单文件 exe 双进程模拟——A 跑在 `--port 18995`，B 用 `--elevated-restart --takeover <A_pid>` 启动（A 活着时 B 等待不退出）→ 结束 A → B 接管同一端口并提供 `/api/state`，日志含「等待旧实例…（已结束）」「已接管单实例」，端口无残留进程。
  - `build/verify_source_cpu.py`（`verify16.log`）与 `build/verify_exe.py`（`verify18.log`）：新增操作容器、JS 函数/接口、CSS、三语字典断言，全部通过。

### 提权重启流程（排障用）

1. 前端 `POST /api/elevate`；旧实例（普通权限）同步调用 `ShellExecuteW("runas")` → 出现 UAC 弹窗（此时 HTTP 请求在等）。
2. 用户点「是」→ 新进程以管理员令牌创建，参数 `--port <旧端口> --elevated-restart --takeover <旧子进程 PID>`，工作目录 = 安装目录。
3. `ShellExecuteW` 返回 `> 32`，旧实例返回 JSON `{ok:true,...}`，0.8 秒后 `os._exit(0)`（不主动停止正在运行的引擎；与 `/api/shutdown` 一致，新实例通过 `engine.manager.status()` 的 `_probe_external()` 识别外部引擎）。
4. 新实例 `_wait_process_exit(oldpid, 18s)` 阻塞到旧进程结束 → `CreateMutexW` 成功 → 日志「提权重启：已接管单实例」→ 绑定旧端口（被占则从旧端口起向后找空闲端口）→ 按 `settings.window_mode` 打开新窗口。
5. 旧 webview 窗口随旧进程退出关闭；Edge/浏览器模式下旧标签页会断连，新窗口按设置自动打开，刷新后数据从新实例读取。
6. 用户点「否」/组策略拒绝：`ShellExecuteW` 失败，旧实例继续服务，前端 toast 显示「已取消管理员授权…」等原因（按钮恢复可点）。

### 已知限制与待实机确认

- **UAC 不能自动跳过**：需要用户看到系统弹窗并点「是」；非管理员账户、组策略禁用提权、安全软件拦截时返回对应错误。
- **PawnIO 驱动**：只做到「未安装 → 打开官方下载页」，下载后需用户自行运行安装程序；安装与提权完成后启动器重启，LHM 才能读 `CPU Package` 温度 / 功耗（核心温度仍需管理员 + PawnIO）。状态里的 `driver` 来自 `PawnIo.IsInstalled`，若在运行中刚装驱动，需重启启动器才会生效（`driver` 为安装前采样）。
- **真实 UAC 弹窗 + 目标机管理员态的 LHM 读数**：本构建机（非管理员、无 NVIDIA 卡）未点真实 UAC、未验证提权后 CPU 核心温度/封装功耗数值；行为用 mock `ShellExecuteW` + 双进程 takeover 测试覆盖。请在目标机确认，若异常请反馈 `/api/hw` 的 `cpu_sensors`（`elevated/driver/temp_c/power_w`）与 `data/logs/launcher.log` 中提权日志。
- **提权重启不停止正在运行的引擎**：引擎进程保持（`basalt.exe` 独立进程），新实例按端口探测显示为外部引擎；如需同时重启引擎，请先停止，或结合设置 `stop_engine_on_exit`（该设置只在正常窗口关闭路径生效，`/api/elevate` 走 `os._exit`）。
- 源码模式下提权重启会重启 `python.exe app.py`（可能出现一个控制台窗口）；推荐使用打包 exe。

---

## [v0.3.4-workbuddy] — 2026-12-23

**产物**

| 文件 | 说明 |
| --- | --- |
| `BasaltLauncher-v0.3.4-dsh.exe` | 单文件 exe（约 14.7 MB，内含前端、LibreHardwareMonitor 及依赖 DLL） |
| `BasaltLauncher-v0.3.4-ada-workbuddy-windows-x64.zip` | 发布包，结构 `BasaltLauncher/{BasaltLauncher.exe,data/,engines/}`；zip 内 exe 与独立 exe SHA-256 一致（`2659fb18…`） |

---

### TL;DR

在官方 v0.3.4 基础上累计做了 13 组改动（1～8 为 12 月 23 日基础功能，9～13 为 12 月 24 日增量）：

1. **引擎更新源可配置**：`settings.json` 新增 `engine_repo`（默认仍为上游 `jesdga95/basalt`），预设两种源并支持任意自定义 `owner/repo`；换源后旧更新缓存自动失效。前端在「引擎」页提供下拉框 + 自定义输入。
2. **WorkBuddy 一键配置**：新增 `launcher/workbuddy.py`，把当前 `.basalt` 模型以自定义模型条目写入 `%USERPROFILE%\.workbuddy\models.json`（兼容旧路径 `~/.codebuddy/models.json`）；对应 `/api/workbuddy/preview`、`/api/workbuddy/configure`。4070 Ti Super 推荐参数已拆为独立设置，见第 12 组。
3. **DeepSeek Harness（dsh）一键配置**：新增 `launcher/harness.py`，把当前模型写入 `~/.dsh/profiles/<profile>/cordis.patch.yml` 的 `llm-pi-ai` 条目下，注册为自定义 provider `basalt-local`（OpenAI Chat Completions 协议）。纯行级 YAML 合并（不依赖 PyYAML），保留注释、其他条目、其他 provider 与换行风格；提供 `/api/harness/status`、`/api/harness/preview`、`/api/harness/configure`。
4. **监测页功耗与累计电量**：新增 `telemetry._power()` 与后台 2 秒采样线程，按时间积分 W·s → Wh/kWh；`/api/hw` 返回 `power`（GPU 分项、CPU 分项、合计、累计、峰值、时长）；前端 `#hw-power-card`。
5. **监测页 CPU 温度 / 功耗**：内置 LibreHardwareMonitorLib 0.9.6（PawnIO 后端，不含 WinRing0，`launcher/vendor/`），通过 pythonnet 读取 CPU Package 温度、Core Max、CPU Package 功耗；无管理员权限或未装 PawnIO 时退回 ACPI 热区温度并如实标注来源，不伪造读数。
6. **CPU 型号与指令集**：型号改读注册表 `ProcessorNameString`（不再显示 `Intel64 Family 6 Model …`）；`IsProcessorFeaturePresent` 检测 SSE4.2 / AVX / AVX2（标记 `required: true`，Basalt-Ada 必需）/ AVX-512F，返回 `cpu.features`，前端以绿色/灰色标签渲染在**概览页顶部卡片第三列**。
7. **GPU 热点 / 显存温度 / PCIe 链路**：`nvidia-smi` 查询增加 `pcie.link.gen.current/.max`、`pcie.link.width.current/.max`（查询失败自动回退基础字段）；GeForce 上 `temperature.memory` 恒为 N/A，改用 LHM 读取 `GPU Hot Spot` / `GPU Memory Junction` 并合并进 `gpus[].hotspot_c` / `gpus[].mem_temp_c`；前端新增 PCIe 卡片与独立的「温度」卡片（2×2：CPU / GPU / 热点 / 显存）。
8. **布局整理**：监测页两行各 4 列（第一行 CPU / 温度 / 内存 / 磁盘；第二行 网络 / GPU 负载 / GPU 显存 / PCIe 链路）；功耗卡片移到 Basalt 引擎卡片正上方；概览页顶部卡片改为三列（推理引擎 | 模型 | 指令集 + 显存 + 内存 + GPU 明细，列间竖线分隔）；「本机」卡片移到概览三张性能卡之下；「热门 .basalt 模型」卡片移到模型管理页、已导入模型卡片之上；监测页长说明改为**悬停卡片/图表弹出浮层**（无 `?` 按钮）。
9. **UAC 管理员提权重启**：新增 `launcher/elevate.py` 与 `/api/elevate`；监测页按需显示「以管理员身份重启」，通过 `runas` 触发系统授权，新进程等待旧实例退出后接管单实例锁与端口，修复接管时互斥体句柄误持有的问题。
10. **内置 PawnIO 一键安装**：原样内置官方 PawnIO 2.2.0 安装程序（GPL-2.0、SHA-256 校验），新增 `/api/elevate/pawnio/install` 与 `/api/elevate/pawnio/status`；支持 `-install -silent`、UAC、退出码状态机、安装成功热重载 LHM；内置文件不可用时回退官方下载页。
11. **一键配置标题层级**：WorkBuddy 与 DeepSeek Harness 两个区块统一为 `<h3 class="sub-head">` 二级标题，DeepSeek Harness 右侧保留检测状态。
12. **4070 Ti Super 推荐参数自动检测**：从 WorkBuddy 区块拆成独立卡片，只有 GPU 为 4070 Ti Super 且显存 ≥15360 MiB、内存 ≥60 GiB、CPU 为 12600KF、有 AVX2 且无 AVX-512F 时才显示；新增 `/api/preset/eligible`，`/api/preset/apply` 对非目标机返回 403。
13. **监测页引擎可观测性补齐**：新增 KV 占用/拒绝(admit/grow)/抢占卡、专家四层查询占比与 RAM/SSD 专家量及 PCIe 实测流量卡、TTFT/排队 P95/完成原因与错误率卡、加载进度条与运行状态机；重写 Prometheus 解析保留标签并支持直方图分位数。

修复：**「无法访问此界面」/ 单实例误判**、**UAC 接管时互斥体句柄误持有**（见「修复」与 `.1` 版本章节）。

---

### 新增（Added）

#### 1. 引擎更新源（更新源目录之外的仓库维度）

- `launcher/settings.py`：`DEFAULTS` 新增 `"engine_repo": "jesdga95/basalt"`。
- `launcher/engines.py`：
  - `REPOS = [{id:"upstream", repo:"jesdga95/basalt", …}, {id:"ada", repo:"KurrynDev13/Basalt-Ada", …}]`；
  - `repo_of(settings)` 读取并校验 `engine_repo`（不合法时退回 `ENGINE_REPO`）；`valid_repo(text)` 正则 `^[A-Za-z0-9_.-]+/[A-Za-z0-9_.-]+$`；
  - `check_update()` 使用 `https://api.github.com/repos/<repo>/releases/...`；`data/engine_update.json` 缓存记录 `repo` 字段，换源即失效，避免串用上一个仓库的 ETag/latest；
  - `api.py` 保存设置时校验 `engine_repo` 格式，非法返回 400；非法或空值回落 `ENGINE_REPO`。
- `web/index.html` + `web/app.js`：引擎页新增 `#eng-repo`（下拉：官方 / Basalt-Ada / 自定义）、`#eng-repo-custom`（owner/repo 输入框）；`/api/engines` 返回 `repos` 与当前 `repo`。

#### 2. WorkBuddy 一键配置

- 新增 `launcher/workbuddy.py`
  - `LOCAL_PRESET`：面向 RTX 4070 Ti Super 16 GB / 64 GB DDR4 / Windows 11 的 Basalt-Ada 稳定优先参数：`engine_repo=KurrynDev13/Basalt-Ada`、`engine_auto_check=False`、`kv=k8v4`、`max_context=16384`、`max_running=1`、`ple_io=ram`、`vram_reserve_mib=1024`、`ram_reserve_mib=8192`、`host=127.0.0.1`、`lan=False`（仅点击按钮时写入，且只覆盖 `DEFAULTS` 已有键）。
  - `backup(path, keep=5)`：写入前生成 `<name>.bak-YYYYmmddHHMMSS`（保留最近 5 份），供 workbuddy / harness / preset 共用。
  - `workbuddy_config_path()`：`~/.workbuddy/models.json`，若仅存在旧版 `~/.codebuddy/models.json` 则用旧路径。
  - `preview(settings, model_path)` / `configure(settings, model_path)`：
    - 条目：`id = name = Path(model_path).stem`、`vendor="Custom"`、`url="http://127.0.0.1:<settings.port>/v1"`、`apiKey`（仅 `lan=True` 时取 `api_key`，否则空）、`supportsToolCall=True`、`supportsImages=True`、`useCustomProtocol=False`；
    - 兼容三种已有结构：`{"models":[...]}`、顶层数组；若存在 `availableModels` 则同步追加 id；同 `id`/`name` 原位替换，否则追加；
    - 解析失败或结构不认识时先备份再返回错误，不修改原文件；原子写入（`.tmp` + `os.replace`）。
  - `apply_preset(settings)`：合并 `LOCAL_PRESET` 后调用 `settings.save`，返回备份路径。
- `launcher/api.py`：
  - `GET /api/workbuddy/preview?model=<path>` → `{ok, error, path, entry, preset}`；
  - `POST /api/workbuddy/configure` body `{model}` → `{ok, message, error, path, entry, backup}`；
  - `POST /api/preset/apply` → `{ok, message, error, settings, backup}`。
- 前端（模型管理页 · 一键配置卡片）：`#md-wb-config`、`#md-wb-copy`（复制 JSON 到剪贴板，经 `/api/clipboard`）、`#md-preset-apply`、`#md-wb-state`。

#### 3. DeepSeek Harness（dsh）一键配置

- 新增 `launcher/harness.py`
  - 路径发现：`DSH_HOME` 环境变量优先，默认 `~/.dsh`；profile 目录 `profiles/*`，`pick_profile()` 优先 `desktop` → `web` → 首个含 `cordis.patch.yml` 的 profile；`app_exe()` 检查 `%LOCALAPPDATA%\Programs\DeepSeek Harness\DeepSeek Harness.exe` 用于判断是否安装。
  - `detect()` → `{installed, home, profile, profiles, config_path, provider_id, provider_name}`。
  - `provider_block()` / `render_entry()` 生成 YAML 片段（`PROVIDER_ID="basalt-local"`、`PROVIDER_NAME="Basalt 本地"`）：
    ```yaml
    - id: llm-pi-ai
      config:
        providers:
          basalt-local:
            displayName: Basalt 本地
            api: openai-completions
            baseURL: http://127.0.0.1:8080/v1
            headers:
              Authorization: Bearer basalt-local
            compat:
              supportsDeveloperRole: false
              maxTokensField: max_tokens
            models:
              - id: Qwen4-35B-A3B-NVFP4.basalt 的 stem
                name: 同上
                contextWindow: <settings.max_context>
                maxTokens: min(8192, contextWindow)
    ```
    - `Authorization` 取 `Bearer <api_key>`（`lan=True` 且设了 key 时）否则占位 `Bearer basalt-local`——pi-ai 的 OpenAI 适配要求非空 Key/Authorization 头；
    - `compat.supportsDeveloperRole: false`、`maxTokensField: max_tokens`：兼容 Basalt / llama.cpp 风格服务端；
    - `_yaml_scalar()` 对标量做安全引号（含空格、纯数字、YAML 保留词、特殊字符时加引号）。
  - `has_provider(text)` 检测 `basalt-local:` 是否存在；`merge_patch(text, settings, model_path)` 为行级合并：定位顶层 `- id: llm-pi-ai`（或 `name: @deepseek-ai/dsh-llm-pi-ai`）条目 → 其 `config.providers` → `basalt-local:` 子块，整块替换；无则追加缺失层级；保留注释、其他顶层条目、其他 provider、原始缩进。
  - `preview()` / `configure()`：读取时 `newline=""` 保留 CRLF/LF 并原样写回；写入前 `backup()`，原子写入；成功消息提示「下一次请求生效，无需重启」；`status()` 返回 `{ok, ...detect(), configured, error}`。
- `launcher/api.py`：
  - `GET /api/harness/status` → `status()`；
  - `GET /api/harness/preview?model=<path>` → `{ok, error, installed, home, profile, profiles, config_path, provider_id, provider_name, configured, model, yaml, provider_yaml}`；
  - `POST /api/harness/configure` body `{model}` → `{ok, message, error, path, profile, backup, provider_id, yaml}`。
- 前端（模型管理页「一键配置」卡片内新增 DeepSeek Harness 区块）：`#md-dsh-detect`（右上角状态提示）、`#md-dsh-config`、`#md-dsh-copy`、`#md-dsh-state`；`loadHarnessStatus()` 在进入模型管理页时拉取状态，未检测到时禁用写入；`loadHarnessPreview()` 支持复制 `yaml` 到剪贴板。

#### 4. 监测页：GPU 功耗与累计电量

- `launcher/telemetry.py`：
  - `_power(gpus, cpu=None)` 返回 `{available, gpu_available, cpu_available, gpu_w, gpu_limit_w, cpu_w, total_w, limit_w, cards:[{index,name,power_w,power_limit_w}], kwh, wh, peak_w, since, elapsed_s, gpu_source, cpu_source}`；
  - 积分：每 2 秒采样一次，`0.2s ≤ dt ≤ 15s` 才累加 `total_w * dt`（休眠/长时间未采样不虚增）；累计值从进程启动算起（不落盘）；
  - `_power_loop()` 独立后台线程 + `_ensure_power_loop()` 懒启动，窗口最小化/切页也不中断；`_latest_gpus()` / `_latest_power()` 供 `snapshot()` 读取。
- 前端：`#hw-power-card` 三个读数框（显卡功耗 / CPU 功耗 / 累计电量 kWh）+ 上限占比条 + 每卡明细 + 不可用原因提示脚注。

#### 5. 监测页：CPU 温度与 CPU 功耗

- `launcher/vendor/`：LibreHardwareMonitorLib 0.9.6 + 13 个托管依赖 DLL + `README.txt`（来源与 PawnIO 说明）；打包通过 spec 的 `datas=[('web','web'), ('launcher/vendor','launcher/vendor')]` 带入，运行时 `_vendor_dir()` 兼容源码目录与 `sys._MEIPASS`。
- `launcher/telemetry.py`：
  - `_load_lhm()`：`_hook_assemblies()` 用 `AssemblyResolve` 解析 vendor 内程序集，pythonnet 加载 `LibreHardwareMonitor.Hardware.Computer`，`IsCpuEnabled=True`，`IsGpuEnabled=True`（GPU 开启失败退回纯 CPU）；非管理员/驱动缺失时按异常降级，不崩溃；
  - `_pawnio_installed()` / `_is_elevated()` 检测 PawnIO 驱动与管理员权限；
  - `_lhm_read()` / `_pick_sensor()` 按优先级 `CPU Package → Core Average → Tctl/Tdie → Package → Core Max` 取温度，`CPU Package → Package → CPU Cores → CPU Platform` 取功耗，过滤 `0.0` 与限值类传感器；
  - `_acpi_thermal()`：`Win32_PerfFormattedData_Counters_ThermalZoneInformation`（ACPI 热区，非管理员可读）作为核心温度兜底，`temp_source='ACPI 热区'`；
  - `_latest_cpu_sensors()` 返回 `{available, temp_c, temp_peak_c, core_max_c, temp_name, power_w, power_peak_w, power_name, temp_source, power_source, zone, elevated, driver, lhm, temp_pending, power_pending, pending, gpu_temps, gpu_temp_source}`；
  - `snapshot()` 新增 `cpu_sensors` 与 `power`；`_power()` 把 CPU 功耗并入 `total_w`。
- 前端：CPU 卡片保留占用率，原温度小格移到独立 `#hw-temp-card`；不可用原因在脚注与提示浮层中给出（需管理员 + PawnIO）。

#### 6. CPU 型号与指令集标签

- `launcher/telemetry.py`：
  - `_cpu_name()` 读 `HKLM\HARDWARE\DESCRIPTION\System\CentralProcessor\0\ProcessorNameString`，失败退回环境变量；`_cpu()` 返回真实型号（如 `Intel(R) Core(TM) i3-7100 CPU @ 3.90GHz`）；
  - `_cpu_features()` → `[{"name","ok","required"}]`，顺序 SSE4.2 / AVX / AVX2（`required: true`）/ AVX-512F，用 `kernel32.IsProcessorFeaturePresent(38/39/40/41)` 检测并缓存。
- 前端：
  - `renderIsaTags(box, features)`（`web/app.js`）生成 `.isa-tag`（支持绿色、不支持灰色、`.req` 标记必需），仅在签名变化时重写 DOM；
  - 概览页顶部卡片第三列 `#ov-cpu-flags`，上方 `card-head` 标题「指令集」+ `#ov-isa-text` 动态提示（`{ok}/{n} 支持 · AVX2 必需` 或 `缺少 AVX2（Basalt-Ada 必需）`）。

#### 7. GPU 热点 / 显存温度与 PCIe 链路

- `launcher/telemetry.py`：
  - `_GPU_FIELDS_PCIE` 在基础 10 字段（`index,name,memory.total,memory.used,utilization.gpu,temperature.gpu,power.draw,power.limit,clocks.sm,fan.speed`）上追加 `pcie.link.gen.current`, `pcie.link.gen.max`, `pcie.link.width.current`, `pcie.link.width.max`；`_gpu_query()` 失败自动退回 `_GPU_FIELDS_BASE`；
  - `_gpu()` 返回追加 `pcie_gen`, `pcie_gen_max`, `pcie_width`, `pcie_width_max`, `hotspot_c`, `mem_temp_c`；
  - `_lhm_read_gpu()` 识别 `GPU Core` / `GPU Hot Spot` / `GPU Memory Junction`（排除 `Max Operating` / `Shutdown` / `Slowdown` / `Target` 等限值类传感器），结果进 `cpu_sensors.gpu_temps`；
  - `_merge_gpu_temps()` 在 `snapshot()` 中按显卡顺序合并 `hotspot_c` / `mem_temp_c`，`temp_c` 缺失时用 LHM 的 core 温度兜底。
- 前端（`web/app.js`）：
  - `pcieGTs(gen)`（0.25 / 0.5 / 0.985 / 1.969 / 3.938 / 8.0 GB/s 每通道）、`pcieBW(gen, width)`，`#hw-pcie-card` 显示当前 Gen/通道/带宽、最大能力占比条，脚注说明空闲降速；
  - `#hw-temp-card` 标题固定「温度」，2×2 格：CPU 温度（`#hw-temp-cpu`）、GPU 温度（`#hw-temp-gpu`）、热点温度（`#hw-temp-hotspot`）、显存温度（`#hw-temp-mem`），右上角 `#hw-temp-meta` 显示 CPU 峰值；阈值变色（热点 90/100 °C，显存 95/105 °C）；脚注 `#hw-temp-foot` 说明数据来源并解释 Hot Spot 与 Memory Junction 是不同传感器。

#### 8. 说明浮层（悬停提示）

- 监测页各卡片的长说明（原 `.meter-foot` 内容）改为默认隐藏，由 `ensureHwTips()` / `showHwTip(card)` / `hideHwTip()` 在鼠标悬停卡片或图表时以 `position: fixed` 的 `.hw-tip-pop` 浮层弹出（`white-space: pre-line`）；滚动/缩放自动收起；**不显示 `?` 标记**。
- `cpuTempHint(cs)` / `cpuPowerHint()` 等根据传感器可用性生成提示文案。

---

### 变更（Changed）

- **监测页布局**（`web/index.html`、`web/style.css`）
  - 两行 `.grid4`（4 列；≤1280px 折 2 列，≤640px 折 1 列）：第一行 CPU → 温度 → 内存 → 磁盘；第二行 网络 → GPU 负载 → GPU 显存 → PCIe 链路；
  - `#hw-power-card` 位于两行网格之后、`<span>Basalt 引擎</span>` 卡片正上方；移除 `.power-card` 的额外 `margin-bottom`；
  - 新增 `.grid4`、`.temp-card .temp-grid`、`.power-grid` / `.power-box`、`.isa-tag.on/.off/.req`、`.hw-tip-pop` 等样式。
- **概览页布局**
  - 顶部 `.hero.card` 改为三列：`.hero-col`（推理引擎）| `.hero-col`（模型）| `.hero-col.hero-res`（最右：指令集标题与标签 → 显存 → 内存 → `.gpu-list`），列间沿用 `.hero-col + .hero-col` 竖线分隔；≤1020px 折为纵向并以横向分隔线分开；
  - 「本机」卡片（`#dt-machine`）由监测页迁到概览页三张性能卡（解码速度 / 预填充速度 / 投机解码）之下；`renderMachine()` 的调用从 `renderMonitor()` 移到 `renderOverview()`。
- **模型管理页布局**
  - 「热门 .basalt 模型」卡片（`#hot-list`、`#hot-source`、`#hot-refresh`、`#hot-source-btn`、`#hot-note`）从概览页移到模型管理页、「已导入的模型」卡片之上；进入 models 页时 `if (!store.hot) loadHot(false)` 兜底加载；
  - 原概览页 `.grid2` 两栏取消，显存/内存卡片独占整行；
  - 设置页来源说明文案改为「模型管理」页的「热门 .basalt 模型」。
- **i18n**：`web/i18n/en.json`、`ja.json`、`zh-TW.json` 同步新增以下 key（与中文原文一致的 key 约定）：
  - `指令集`、`{ok}/{n} 支持 · {name} 必需`、`缺少 {name}（Basalt-Ada 必需）`；
  - `检测中…`、`配置到 DeepSeek Harness`、`复制配置 YAML`、`正在检测 DeepSeek Harness…`、`读取 DeepSeek Harness 状态失败；仍可点「复制配置 YAML」手动粘贴。`；
  - 注意：「热门 .basalt 模型」设置说明 key 已从「概览页的…」整句替换为「`「模型管理」页的「热门 .basalt 模型」按这里的选择拉取；令牌只存在本机。所选来源不可用时会临时改用另一个，并在卡片上标注原因。`」，旧 key 已从三份字典移除。
- **打包**：`BasaltLauncher.spec` 的 `datas` 增加 `('launcher/vendor', 'launcher/vendor')`；`hiddenimports` 增加 `winreg`, `clr`, `webview.platforms.edgechromium`，并 `collect_all` 了 `webview` / `pythonnet` / `psutil`；`excludes=['tkinter','unittest','pydoc']`。

---

### 修复（Fixed）

- **启动器报「无法访问此界面」/ 单实例误判**（`launcher/main.py`）：
  - 根因：单文件 exe 的引导进程退出后，子进程仍持有全局互斥体 `Local\BasaltLauncher.SingleInstance`；再次启动被判为「已有实例」，去连接一个实际未监听的端口，界面因此无法访问。
  - 修复：
    1. 互斥体名按安装目录隔离：`Local\BasaltLauncher.SingleInstance.<sha1(APP_DIR.lower())[:12]>`（`_instance_key()`），不同目录的启动器互不阻塞；
    2. `running_port(settings)` 改为探活：依次尝试 `data/ui_port` 文件、`ui_port` 起连续 12 个端口，仅当 `/api/state` 返回 200 才采纳，否则返回 0；
    3. 「已有实例」分支最多重试约 5 秒探活，仍无可达服务则自行起服务（不再卡在唤起旧窗口）；
    4. `--open-only` 同样带端口回退。
  - 验证脚本相应改为 `taskkill /PID <pid> /T /F` 并断言临时目录无残留进程；新增 `build/test_single_instance.py`（10 项）。
- 非管理员 / 无 PawnIO 时 CPU 核心温度与封装功耗读不到：不显示假数据，改用 ACPI 热区温度兜底并在界面与提示中标注来源与所需条件。
- `nvidia-smi` 在 GeForce 上 `temperature.memory` 恒为 N/A：改由 LHM 提供热点/显存温度。

---

### 文件清单（相对 `build/basalt-launcher/`）

| 文件 | 状态 | 说明 |
| --- | --- | --- |
| `launcher/telemetry.py` | 修改 | 功耗积分与采样线程、CPU 传感器（LHM + ACPI 兜底）、CPU 型号与指令集、GPU PCIe 字段 / 热点 / 显存温度、`snapshot()` 新增 `power` 与 `cpu_sensors` |
| `launcher/main.py` | 修改 | 单实例按目录隔离、端口探活与重试；`--elevated-restart` / `--takeover` 提权重启接管 |
| `launcher/elevate.py` | 新增 | UAC 管理员提权重启、内置 PawnIO 完整性校验与静默安装状态机 |
| `launcher/harness.py` | 新增 | DeepSeek Harness 配置检测、YAML 生成与行级合并、备份 |
| `launcher/workbuddy.py` | 新增 | WorkBuddy `models.json` 写入、`LOCAL_PRESET`、`backup()`、`preset_eligibility()` 硬件匹配 |
| `launcher/api.py` | 修改 | WorkBuddy / Harness / preset / elevate / PawnIO 路由；保存设置时校验 `engine_repo`；preset 与 PawnIO 安装做本机/硬件守护 |
| `launcher/engines.py` | 修改 | `REPOS`、`repo_of()`、`valid_repo()`、按 repo 隔离更新缓存 |
| `launcher/settings.py` | 修改 | `DEFAULTS["engine_repo"]` |
| `launcher/vendor/` | 新增 | LibreHardwareMonitorLib 0.9.6 及依赖 DLL；`pawnio/` 内官方 2.2.0 安装程序、GPL-2.0 许可证与来源说明 |
| `web/index.html` | 修改 | 监测页 grid4 / 温度 / PCIe / 功耗 / 悬浮提示；概览页三列与卡片顺序；模型页热门模型与一键配置（含 DSH 区块）；引擎页更新源选择 |
| `web/app.js` | 修改 | 遥测渲染、ISA 标签、PCIe 带宽换算、提示浮层、Harness / WorkBuddy 配置、热门模型迁移、UAC / PawnIO 安装、推荐参数硬件检测显隐 |
| `web/style.css` | 修改 | `.grid4`、温度卡、功耗卡、PCIe 卡、ISA 标签、`.hw-tip-pop`、`.hero-res`、`.sub-head`、`.hw-fix` 等样式 |
| `web/i18n/en.json` `ja.json` `zh-TW.json` | 修改 | 新增/替换词条（见「变更 → i18n」） |
| `BasaltLauncher.spec` | 修改 | 打包带入 `launcher/vendor`、pythonnet/clr/webview 隐藏导入 |
| `build/selftest.py`、`test_power.py`、`test_cpu_sensors.py`、`test_single_instance.py`、`test_gpu_pcie_temps.py`、`test_harness.py`、`test_elevate.py`、`test_takeover_exe.py`、`test_preset_eligibility.py` | 新增/修改（位于上一级 `build/`） | 单元与集成测试；提权 / PawnIO 用 mock，不弹真实 UAC |
| `build/verify_source_cpu.py`、`build/verify_exe.py` | 修改（位于上一级 `build/`） | 源码级与打包版端到端验证，含布局顺序与 API 字段断言 |

---

### HTTP API 参考（本次新增/变更）

| 方法 | 路径 | 请求 | 响应要点 |
| --- | --- | --- | --- |
| GET | `/api/workbuddy/preview?model=` | `model` 缺省取 `settings.last_model` | `{ok, error, path, entry, preset}`；非 `.basalt` 文件返回 400 |
| POST | `/api/workbuddy/configure` | `{model}` | `{ok, message, error, path, entry, backup}` |
| GET | `/api/preset/eligible` | 无 | `{ok, eligible, reason, gpu, vram_gib, ram_gib, cpu}`；硬件不满足时 `eligible=false` |
| POST | `/api/preset/apply` | 无 | 目标机：`{ok, message, error, settings, backup}`；非目标机：403 且不写设置 |
| POST | `/api/elevate` | 无 | `{ok, message, error, port, command}`；触发 UAC 并安排旧实例退出，失败则旧实例继续运行 |
| POST | `/api/elevate/pawnio` | 无 | `{ok, url, error}`；仅打开发布页，作为内置安装程序不可用时的回退 |
| POST | `/api/elevate/pawnio/install` | 无 | 仅本机；`{ok, message, error, state, ...}`；`fallback=true` 时前端回退下载页 |
| GET | `/api/elevate/pawnio/status` | 无 | `{state, message, code, running, version, sha256, bundled, bundle_error, installed, elevated, ...}` |
| GET | `/api/harness/status` | 无 | `{ok:true, installed, home, profile, profiles, config_path, provider_id, provider_name, configured, error}` |
| GET | `/api/harness/preview?model=` | 同上 | `{ok, error, ...detect(), configured, model, yaml, provider_yaml}`；非 `.basalt` 返回 400 |
| POST | `/api/harness/configure` | `{model}` | `{ok, message, error, path, profile, backup, provider_id, yaml}` |
| GET | `/api/hw` | 无 | `snapshot()`，见下 |

`GET /api/hw` 新增字段（原有 `at/cpu/memory/disk/net/gpus/psutil` 保留）：

```jsonc
{
  "cpu": { "name": "Intel(R) Core(TM) i5-12600KF", "features": [
    { "name": "SSE4.2", "ok": true, "required": false },
    { "name": "AVX",    "ok": true, "required": false },
    { "name": "AVX2",   "ok": true, "required": true },
    { "name": "AVX-512F", "ok": false, "required": false }
  ], "...": "原有 cpu 字段" },
  "gpus": [{
    "...": "原有字段",
    "pcie_gen": 4, "pcie_gen_max": 4, "pcie_width": 16, "pcie_width_max": 16,
    "hotspot_c": 68.0, "mem_temp_c": 74.0
  }],
  "power": {
    "available": true, "gpu_available": true, "cpu_available": false,
    "gpu_w": 42.3, "gpu_limit_w": 285.0, "cpu_w": null,
    "total_w": 42.3, "limit_w": 285.0,
    "cards": [{ "index": 0, "name": "NVIDIA GeForce RTX 4070 Ti SUPER", "power_w": 42.3, "power_limit_w": 285.0 }],
    "kwh": 0.01234, "wh": 12.34, "peak_w": 210.5,
    "since": 1766472000, "elapsed_s": 601,
    "gpu_source": "nvidia-smi", "cpu_source": ""
  },
  "cpu_sensors": {
    "available": true, "temp_c": 55.1, "temp_peak_c": 62.0, "core_max_c": null,
    "temp_name": "ACPI Thermal Zone", "power_w": null, "power_peak_w": null, "power_name": "",
    "temp_source": "ACPI 热区", "power_source": "", "zone": "\\_TZ.HPTZ",
    "elevated": false, "driver": false, "lhm": true,
    "temp_pending": false, "power_pending": true, "pending": false,
    "gpu_temps": [], "gpu_temp_source": ""
  }
}
```

> `cpu_sensors` 各可用性字段含义：`temp_source` 为 `"ACPI 热区"` 表示非管理员/无 PawnIO 的降级读数；`power.power_w` 为 `null`、`cpu_available=false` 时 CPU 不参与 `power.total_w` 与电量积分。`power.available` 仅当 GPU 或 CPU 至少一方有真实读数时为 true。

---

### 数据与文件写入位置

| 路径 | 何时写入 |
| --- | --- |
| `%USERPROFILE%\.workbuddy\models.json`（旧版 `~/.codebuddy/models.json`） | 点击「配置到 WorkBuddy」；写前 `<name>.bak-<时间戳>` 备份，保留 5 份 |
| `%USERPROFILE%\.dsh\profiles\<profile>\cordis.patch.yml`（尊重 `DSH_HOME`） | 点击「配置到 DeepSeek Harness」；写前同样备份；保留原文件 CRLF/LF |
| `<启动器目录>\data\settings.json` | 「套用 4070 Ti Super 推荐参数」及任何设置保存；写前备份 |
| `<启动器目录>\data\engine_update.json` | 检查更新缓存，含 `repo` 字段用于换源失效 |
| `<启动器目录>\data\ui_port` | 运行中写入，用于二次启动探活（`running_port` 首选读取） |

---

### 构建与打包

环境：Windows 10/11 x64，Python 3.10+，`pip install pyinstaller psutil pywebview pythonnet`（`pythonnet` 用于加载内置 LHM）。

```powershell
cd build\basalt-launcher
python -m PyInstaller --noconfirm BasaltLauncher.spec
# 产物：dist\BasaltLauncher.exe（单文件）
```

`BasaltLauncher.spec` 等价参数：

```text
--onefile --windowed --name BasaltLauncher --icon web/icon.ico
--version-file .version_info.txt
--add-data "web;web" --add-data "launcher/vendor;launcher/vendor"
--hidden-import winreg --hidden-import clr --hidden-import webview.platforms.edgechromium
--collect-all webview --collect-all pythonnet --collect-all psutil
--exclude-module tkinter --exclude-module unittest --exclude-module pydoc
app.py
```

发布流程（当前约定）：`dist\BasaltLauncher.exe` → 复制为 `stage3\BasaltLauncher-v0.3.4-<tag>.exe` → 用同名覆盖 `stage3\BasaltLauncher-v0.3.4-ada-workbuddy-windows-x64.zip` 内 `BasaltLauncher/BasaltLauncher.exe` → 校验两处 SHA-256 与 zip 内 exe 三者一致。**若目标机器上正运行旧版 exe（文件被占用），不能覆盖它，需使用新的 `<tag>` 文件名。**

---

### 验证

| 脚本 | 覆盖内容 | 最近结果 |
| --- | --- | --- |
| `build/selftest.py` | 启动器基础功能 | 通过 |
| `build/test_power.py` | 功耗字段、积分边界（dt <0.2s / >15s 不积分） | 通过 |
| `build/test_cpu_sensors.py` | CPU 型号/指令集、LHM 与 ACPI 降级路径、字段完整性 | 通过 |
| `build/test_gpu_pcie_temps.py` | PCIe 解析与 Gen1 降速/N/A/回退、LHM 传感器名匹配、合并逻辑、HTML 列顺序（36 项） | 通过 |
| `build/test_single_instance.py` | 同目录复用、跨目录独立、残留进程清理（10 项） | 通过 |
| `build/test_harness.py` | Harness 检测/合并/幂等/CRLF/保留其他 provider（用 dsh 自带 js-yaml 校验），17 项；全程临时 `DSH_HOME`，不改真实配置 | 通过 |
| `build/test_elevate.py` | UAC 命令与失败分支、互斥体句柄、PawnIO 哈希/安装状态机/传感器重载（mock，不弹真实 UAC），53 项 | 通过 |
| `build/test_takeover_exe.py` | 单文件 exe 双进程模拟提权重启：等待旧 PID 退出、接管同端口，9 项 | 通过 |
| `build/test_preset_eligibility.py` | 4070 Ti Super 硬件匹配、缺项/不符、403 拦截且不写设置、卡片默认隐藏，18 项 | 通过 |
| `build/verify_source_cpu.py` | 源码起服务后的 HTTP 断言：布局顺序、i18n JSON、`/api/hw`、WorkBuddy / Harness / preset / PawnIO 状态 | 通过（最新 verify22 口径） |
| `build/verify_exe.py` | 打包 exe 端到端：启动、内嵌资源、`/api/hw`、WorkBuddy / Harness / preset / PawnIO 状态、单实例、无残留进程 | 通过（`verify22.log`） |

构建机（非目标机）实跑读数示例：i3-7100，非管理员、无独显 —— LHM 加载成功且安全降级，`temp_source='ACPI 热区'`（约 55 °C），`power_w=null`，`cpu.features` 正确返回 AVX-512F 为 false。

---

### 已知限制与需在目标机确认的事项

- **未在目标机实机验证**（构建机无 NVIDIA 独显、非管理员）：
  1. RTX 4070 Ti Super 上的 `nvidia-smi` PCIe 字段、`power.draw`、GPU 功耗累计；
  2. LHM 读取 GPU Hot Spot / Memory Junction 的实际传感器名与数值（驱动/型号不同可能命名不同，`_lhm_read_gpu()` 目前按 `GPU Hot Spot` / `GPU Memory Junction` / `GPU Core` 匹配）；
  3. 管理员 + 安装 PawnIO 驱动下的 CPU 核心温度与 CPU Package 功耗。
  异常时请提供目标机监测页「温度」「功耗」卡片脚注文字与 `/api/hw` 的 `cpu_sensors` / `power` / `gpus` 字段。
- GeForce 驱动下 `nvidia-smi` 不暴露 `temperature.memory`，显存温度依赖 LHM。
- CPU 封装功耗与核心温度需「管理员 + PawnIO」；否则只有 ACPI 热区温度，功耗为空。
- 累计电量从进程启动算起、不持久化；只统计本进程运行期间的 GPU(+CPU 若可用) 功耗。
- 「4070 Ti Super 推荐参数」只对 GPU 名称含 4070 Ti Super、显存 ≥15360 MiB、内存 ≥60 GiB、CPU 为 12600KF、有 AVX2 且无 AVX-512F 的机器显示；不满足时按钮与说明均隐藏，后端也拒绝直接调用。构建机无目标 GPU，目标机显示效果待确认。
- UAC 必须由用户在系统弹窗中确认，无法静默绕过；PawnIO 安装与启动器管理员权限是两件事。非管理员启动器装好驱动后仍需提权，才能读取 CPU 核心温度与封装功耗。
- 内置 PawnIO 安装与真实 UAC 完整链路未在构建机执行；退出码 3010/1641 表示需重启 Windows，安装失败时可查看 `/api/elevate/pawnio/status` 的 `state/message/code`。
- 更新源 `KurrynDev13/Basalt-Ada` 的发行标签带 `-ada.N` 后缀：是否看到预发布由 `engine_include_prerelease` 决定（`True` 取 `/releases?per_page=20` 按 `version_tuple` 选最新，`False` 取 `/releases/latest`）；安装目录名在 `_install_zip()` 中保留该后缀，避免与上游同版本号冲突。
- exe 未签名，SmartScreen 可能提示；上游为个人维护项目，仍建议按文档只在需要时使用自构建版本。
- 单实例按安装目录隔离：**同一目录**旧实例未退出时双击新 exe 只会唤起旧窗口；更换版本请先完全退出旧实例（含托盘/残留子进程），或把新 exe 放到另一个目录。
- 页面布局依赖 CSS 媒体查询：窗口宽度 ≤1280px 时监测页折为 2 列，≤640px 折为 1 列；概览顶部卡片 ≤1020px 时第三列折到下方。

---

### Agent 交接（给其他机器上的 AI 工具）

**工作区约定**

- 本源码树位于 `build/basalt-launcher/`，**不是 git 仓库**（无 `.git`）；如需版本管理，按 `HANDOFF.md` 第 4 节 B 在**交接包根目录**（同时含 `basalt-launcher/` 与测试脚本）`git init`，或在当前工作区以上游 `d70762a` 为基线 `git init`。
- 测试与验证脚本在上一级 `build/`（`test_*.py`、`verify_source_cpu.py`、`verify_exe.py`、`make_handoff.py`、`_paths.py`）；日志为 `build/verify*.log`、`build/pyinstaller-*.log`。脚本通过 `_paths.py` 定位源码树，**不要再写死本机绝对路径**。
- 发布产物目录为 `output/f9af678c-…/stage3/`（以实际工作区为准）；纯源码/交接包快照由 `python build/make_handoff.py` 一键生成，**不要手工 zip 整个目录**。
- 本机原始 `~/.dsh`、`~/.workbuddy/models.json` 是真实用户配置：测试请用临时 `DSH_HOME` / 临时目录（`test_harness.py` 已有先例），不要改动真实文件。
- 跨设备交接、给其他机器 AI 的提示词模板、GitHub Release 做法：见 `HANDOFF.md` 与本文「跨设备开发与交接（推荐做法）」。

**改动流程 checklist**

1. 改源码（前端三件套 `web/index.html`、`web/app.js`、`web/style.css` + 三份 i18n JSON；后端 `launcher/*.py`）。
2. `cd build/basalt-launcher && node --check web/app.js`，并用 Python 校验三份 i18n JSON 可解析。
3. 跑对应测试：`python ../test_xxx.py`，再跑 `python ../verify_source_cpu.py`。
4. `python -m PyInstaller --noconfirm BasaltLauncher.spec`。
5. 跑 `python ../verify_exe.py`（内部用 `taskkill /PID /T /F` 清理进程；断言临时目录无残留）。
6. 把 `dist/BasaltLauncher.exe` 复制为 `stage3/BasaltLauncher-v0.3.4-<tag>.exe`，并更新 zip 内同名 exe；核对三者 SHA-256 一致。
7. 更新本 `CHANGELOG.md`（新增版本节 + 文件清单）与 `docs/releases/<版本>.md`（GitHub Release 正文），同步 `build/verify_source_cpu.py`、`build/verify_exe.py` 的断言。
8. 跑 `python build/make_handoff.py`：重打 handoff/source zip、同步文档到 `stage3/`、刷新 `stage3/SHA256SUMS.txt`。

**前端结构与约定（便于定位改动）**

- 页面 section：`#page-overview`、`#page-engines`、`#page-models`、`#page-run`、`#page-chat`、`#page-monitor`、`#page-settings`。
- 概览页顺序：三列 `.hero.card`（`#ov-engine-*` | `#ov-model*` | `#ov-isa-text` + `#ov-cpu-flags` + `#ov-vram-*` + `#ov-ram-*` + `#ov-gpus`）→ `.grid3` 性能卡（`#ov-dec` / `#ov-pre` / `#ov-acc`）→ 本机 `#dt-machine` → 引擎日志 `#ov-log`。
- 监测页顺序：两行 `.grid4`（`#hw-cpu-*` | `#hw-temp-card` → `#hw-temp-cpu/gpu/hotspot/mem` | `#hw-mem-*` | `#hw-disk-*`；`#hw-net-*` | `#hw-gpu-load-list` | `#hw-gpu-vram-list` | `#hw-pcie-card` + `#hw-pcie-list`）→ `#hw-power-card` → Basalt 引擎卡（`#ens-*`）→ 专家图（`#exp-map`）；「本机」已迁至概览页。
- 模型管理页顺序：热门 .basalt 模型（`#hot-*`）→ 已导入的模型（`#md-table` / `#md-body`）→ 手动登记路径（`#md-path` / `#md-path-add`）→ 一键配置（二级标题 WorkBuddy `#md-wb-*` / DSH `#md-dsh-*`）→ 独立设置卡 `#preset-4070-card`（默认 `hidden`，仅目标硬件显示，内含 `#preset-4070-match` / `#md-preset-apply`）。
- 提权与驱动入口：监测页 `#hw-temp-fix` / `#hw-power-fix` 由 `renderHwFix()` 按 `cpu_sensors.elevated/driver` 渲染；`.hw-fix-elevate` 走 `requestElevate()`，`.hw-fix-pawnio` 走 `installPawnio()`，安装状态由 `pollPawnioInstall()` 轮询。改这些逻辑时同步 `test_elevate.py`，但不要对真实安装/提权 POST 做自动化调用。
- i18n 机制：`web/i18n.js` 以中文原文作 key 查找 `en/ja/zh-TW.json`；新增任何中文文案都要在三份字典补 key（含带 `{占位符}` 的模板），否则外文界面会回退中文。
- 新增前端逻辑时避免内联事件，统一在 `web/app.js` 里以 `$("#id")` 绑定；`renderIsaTags()` 有签名缓存，其他高频渲染（`refreshHw` 每 2 秒）也应避免无谓重写 DOM。

**常见坑（已踩过）**

- 测试/验证脚本通过 `build/_paths.py` 定位源码（`SRC`），**不要**再把 `C:\Users\...` 绝对路径写回脚本；在交接包内 `verify_exe.py` 的产物目录是解压根的 `release/`，可用环境变量 `BASALT_OUT_DIR` 覆盖。
- 修改了 HTML 结构后，`verify_source_cpu.py` / `verify_exe.py` 里依赖位置（`find()` 先后）的断言会失败——按新结构同步断言，不要删断言。
- 运行中的 exe 进程名取决于文件名（如 `BasaltLauncher-v0.3.4-layout.exe`），`Get-Process -Name BasaltLauncher` 查不到，需用 `Get-CimInstance Win32_Process -Filter "Name LIKE 'BasaltLauncher%'"`。
- PyInstaller 单文件 exe 有引导进程 + 子进程两层，清理必须 `taskkill /PID <pid> /T /F`，否则残留进程会占住单实例互斥体与端口。
- `csv` 解析 `nvidia-smi --query-gpu` 时，无独显/驱动异常下返回非零或空输出，`_gpu_query()` 必须能安全返回 `[]`。
- 修改 `launcher/vendor/` 内 DLL 后务必重新打包，并确认 `datas` 里包含该目录；源码模式下 `_vendor_dir()` 指向 `launcher/vendor`，打包模式下指向 `sys._MEIPASS/launcher/vendor`。`launcher/vendor/pawnio/PawnIO_setup.exe` 同理随 `datas` 打包；换版本要同步 `elevate.py` 的 `PAWNIO_VERSION` / `PAWNIO_SHA256`、`vendor/pawnio/README.txt`/`LICENSE-*`，以及 `test_elevate.py`、`verify_exe.py` 里的哈希断言。
- PawnIO 安装/提权相关接口只在真正点击时才会弹 UAC 或写注册表：自动化测试只调用 `GET /api/elevate/pawnio/status` 与 mock `_run_pawnio_installer`，不要对 `/api/elevate/pawnio/install` 或 `/api/elevate` 发真实 POST（会弹 UAC / 重启进程）。
- 写入第三方配置文件一律：先备份 → 原子写（`.tmp` + `os.replace()`）→ 保留原换行风格（`newline=""`）→ 失败不破坏原文件。
