# Basalt 启动器 · Basalt-Ada 定制版

[![version](https://img.shields.io/badge/version-0.3.11--ada-blue)](https://github.com/gyduck/basalt-launcher-ada)
[简体中文](README.md) · [English](README.en.md)

给 [Basalt](https://github.com/jesdga95/basalt) 推理引擎做的 Windows 图形启动器：管理引擎版本、挑选 `.basalt` 模型、调启动参数、看硬件与引擎指标，需要时开局域网访问。**它不提供对话产品**——对话交给你的 Agent 或客户端，用界面给出的 `http://127.0.0.1:8080/v1` 接入。

> **这是 Basalt-Ada（RTX 40 系 / sm_89）定制版**：基于上游 [Hjialiang/basalt-launcher](https://github.com/Hjialiang/basalt-launcher) v0.3.11，增加了监测页功耗/温度/PCIe 增强、UAC 提权 + 内置 PawnIO、WorkBuddy / DeepSeek Harness 一键配置、上下文自动同步等能力，详见下节。

从 0.3.0 起，界面运行在 **WebView2 内置窗口**里：不再额外拉起一整个 Edge，不加载浏览器插件，也不会弹首次运行/导入提示。

## 本 fork 的定制（Basalt-Ada）

相对上游 v0.3.11，本 fork 增加了以下定制（已在 RTX 4070 Ti SUPER 16GB / 64GB 内存 / i5-12600KF 实机验证，测试套件 10/10 通过）：

### 引擎与硬件

- **Basalt-Ada 引擎源**：更新源一键切换 `KurrynDev13/Basalt-Ada`（RTX 40 系 / sm_89 优化），与官方上游源并存
- **内置传感器依赖**：`launcher/vendor/` 自带 LibreHardwareMonitor 0.9.6、.NET 运行时 DLL 与 PawnIO 2.2.0 安装程序，无需手动装依赖
- **UAC 提权重启**：一键提权获得完整硬件读取权限（MSR 寄存器等），内置 PawnIO 静默安装与状态轮询
- **RTX 4070 Ti SUPER 推荐参数**：自动检测硬件配置（4070 Ti SUPER / 64GB / 12600KF），一键套用实测调优参数

### 监测页增强

- **功耗卡**：GPU/CPU 功耗独立显示（当前/上限、累计电量 kWh）与功耗曲线
- **温度卡**：CPU / GPU / 热点 / 显存四路独立读数，支持 °C/°F 切换、数字自适应收缩防换行
- **PCIe 链路卡**：链路代数/宽度识别与带宽换算
- **DDR/TDP/峰值遥测**：内存类型与额定 TDP 识别、温度/功耗峰值追踪、GPU 风扇停转识别
- **引擎版本识别修复**：带发布后缀（-ada.N）的完整版本比较、版本显示与引擎列表一致、更新判定显示（限流错误不再盖住判定）
- **监测卡片自定义**：点「自定义卡片」进入编辑模式——全部 14 张卡片（硬件 / 引擎 / KV / 延迟 / 专家）左上角 × 隐藏、拖拽换序（按下即移或长按拾起，落点虚线提示）、隐藏卡片收进底部抽屉点击恢复；顺序与显隐持久化

### 集成与自动化

- **WorkBuddy / DeepSeek Harness 一键配置**：一键把本地模型提供商（basalt-local）写入 DSH/WorkBuddy 配置
- **上下文自动同步**：引擎加载时自动把上下文设置同步到 DeepSeek Harness 补丁，无需手动点击
- **单实例**：按安装目录隔离，多套安装互不阻塞

### 其它

- **i18n 扩充至 909 条**（简体中文 / 繁體中文 / English / 日本語），覆盖引擎/模型/对话/监测等全部页面；四语往返切换稳定（不冻屏、不留残留），「跟随系统」真正跟随系统
- **测试套件**：仓库根目录 9 个 `test_*.py` + `tools/` 下另 3 个 + verify_source_cpu / verify_exe / selftest

## 为什么用它

- **一个 exe，开箱即用**：内置 Python 运行时，用户机器不需要装 Python
- **窗口干净**：无浏览器 UI、无插件、无首启弹窗；内置窗口 / Edge / 浏览器 / 不打开四种方式可切
- **引擎全生命周期**：默认 `engines\` 仓库、版本探测与切换、检查更新、镜像下载、zip 安装、删除旧版本
- **自检能修**：Python 依赖、CUDA/cuBLAS 缺失都能一键修复，带进度条；带 `uv.lock` 的引擎会用引擎目录自己的 `.venv` 按锁定版本安装
- **设置改哪存哪**：不用再和「保存」按钮搏斗

## 下载安装

最新版本：**[v0.3.11-ada](https://github.com/gyduck/basalt-launcher-ada/releases/latest)**（Basalt-Ada / RTX 40 系定制版）

1. 下载 `BasaltLauncher-v0.3.11-ada-windows-x64.zip`（Release 附 `SHA256SUMS.txt` 可校验）
2. 解压到任意可写目录（不要放 `C:\Program Files`，除非用管理员运行）
3. 双击 `BasaltLauncher\BasaltLauncher.exe`

```
BasaltLauncher\
├─ BasaltLauncher.exe    内置 Python 运行时，双击即用
├─ data\                 首次运行后写入设置/日志/WebView2 数据
└─ engines\              引擎版本装在这里（默认仓库）
```

启动后先在「引擎管理」里安装或选择引擎，再在「模型管理」导入 `.basalt`，就可以在「运行」页启动模型了。

几个提醒：

- 内置窗口需要 **WebView2 Runtime**。Windows 11 自带；Windows 10 随 Edge 安装。缺失时自动回退到 Edge 应用窗口，再不行用默认浏览器，功能不受影响
- 只有引擎 `basalt.exe serve` 需要 Python 3.12–3.14 和依赖；缺什么或版本与 `uv.lock` 不一致，自检会列出来，也可以直接点「一键安装/修复」
- 发行包未签名，SmartScreen 提示「未知发布者」时选「仍要运行」

## 界面

![概览](docs/overview.png)

![运行](docs/run.png)

![监测](docs/monitor.png)

## 功能

### 概览

引擎与模型两栏并排：版本、pid、端口、运行时长、体积、上下文、KV、加载状态、文件路径。下方是解码/预填充速度、草稿命中率、显存与内存占用与引擎日志。

本 fork 改动：热门 `.basalt` 榜单移到「模型管理」页；概览顶部卡片并入指令集标签与显存 / 内存信息，本机卡片置于性能卡之下。

### 引擎管理

- **引擎仓库**：默认是启动器目录下的 `engines\`，首次运行自动创建；也可以指到别的盘或 NAS
- **版本探测与切换**：自动识别仓库里的 `basalt-v*`，点一下切换当前引擎；仓库根或具体版本目录都能填；切换后**真正启动的就是所选版本**，界面显示的版本号与运行中引擎一致（含 `-ada.N` 等发布后缀）
- **环境修复**：每个引擎行带「修复环境」按钮（按 `uv.lock` 创建/校验引擎自己的 `.venv`，带实时进度）；切换到缺 `.venv` 的引擎时会自动先触发修复
- **FFmpeg DLL 自动补齐**：安装/切换时若新引擎的 bin 缺 `avformat-*.dll`，自动从启动器 bin 或已有引擎的 bin 补齐（否则引擎的视频能力会 off）
- **检查更新**：直接查 GitHub（支持预发布），显示新版本号与更新说明
- **下载安装**：国内镜像（ghproxy、ghfast、hub.gitmirror、gh-proxy 等）、实时进度、随时取消、sha256 校验、自动解压，失败不污染现有版本
- **本地 zip 安装**：选中 zip 包即可安装，不需要先手动解压
- **删除旧版本**：可选只移除记录，或连文件一起删

![引擎管理](docs/engines.png)

### 模型管理

扫描模型目录里的 `.basalt`，也可以手动导入；列表里能设为当前模型、打开所在位置、移除。只登记路径，不联网下载。支持 v2 单文件与 v3 分卷：分卷请选择 `-01.basalt` 启动卷，启动器会校验其余分卷是否齐全；导入到模型目录时会把整个包的所有分卷一起复制。

本 fork 在模型管理页新增：

- **热门榜单**：热门 `.basalt` 模型榜单（从概览页移到这里），位于已导入模型卡片之上，可一键导入
- **一键配置**：WorkBuddy / DeepSeek Harness 一键把本地模型提供商（basalt-local）写入配置，附配置预览与一键复制
- **优化配置**：按本机硬件自动检测的推荐参数（如 RTX 4070 Ti SUPER 实测调优），一键套用

![模型管理](docs/models.png)

### 运行

- **占用预估**：显存 / 内存 / 硬盘三档，跟着参数实时重算，给出「能不能跑、怎么跑」的结论
- **全部启动参数**：端口、上下文长度、KV 精度与 KV 驻留、并发、视觉、专家表读取、投机窗口、专家缓存、显存/内存预留、附加参数、局域网
- **控制**：启动 / 停止 / 重启、API Key、实时控制台
- **推荐参数**：一键填入实测过的配置；模型运行时参数锁定，停止后可改
- **多显卡**：显卡多选与 peer / split 工作模式，见下节

### 多显卡

- **显卡多选**：「运行」页可勾选多张 NVIDIA 显卡；第二张卡需与主卡同为 Blackwell（RTX 50 系），编号小的是主卡
- **工作模式**：`split` 把模型按层拆到两张卡——解码更快，但全新超长提示词的冷预填充更慢；`peer` 让第二张卡分担专家——专家行要走 PCIe，副卡链路慢（如 PCIe x4）时收益有限
- **第二卡显存预留**：第二张卡也要跑显示或其它程序时调大（仅 peer 模式生效）
- **常驻内存专家上限**：限制锁页内存里的专家缓存；内存紧张时调低
- **推荐参数**：检测到双卡时给出按实测调优的多卡预设
- 占用预估逐卡列出权重 / 专家 / 预算分配；概览与监测页每卡独立的负载、显存行与曲线

### 对话测试

自测用的小对话页：每条回复附首字延迟、解码/预填充 tok/s、草稿命中率；统计条汇总本次会话；可调温度、最大输出和思考档位。

### 监测

实时硬件与引擎指标，每项带折线图：

- **基础六项**：CPU / 内存 / 磁盘 / 网络 / GPU 负载 / GPU 显存；多卡时每张卡各有独立的负载 / 显存行与曲线（主卡、副卡分色）
- **功耗**（本 fork 新增）：GPU / CPU 功耗独立显示——当前 / 上限功耗、累计电量（kWh）与峰值，附功耗曲线
- **温度**（本 fork 新增）：CPU / GPU / 热点 / 显存四路独立读数，支持 °C / °F 切换、数字自适应收缩防换行；追踪温度峰值
- **PCIe 链路**（本 fork 新增）：链路代数 / 宽度识别与带宽换算
- **内存与 TDP**（本 fork 新增）：DDR 内存类型与额定 TDP 识别；GPU 风扇停转识别
- **引擎侧指标与专家图**：每格一个专家，蓝 = 显存、灰 = 内存、琥珀 = SSD，亮的是最近 1 秒被用到的

网络吞吐、CPU 频率与磁盘读写速率来自启动器内置的 psutil；缺失时这几项显示「需要 psutil」，其余功能不受影响。CPU 核心温度与封装功耗需管理员权限 + PawnIO 驱动（未提权时安全降级）。

![监测](docs/monitor.png)

**卡片自定义**（本 fork 新增）：监测页全部卡片支持编辑模式——点「自定义卡片」后，卡片左上角出现 × 按钮，点击即隐藏该卡；按住卡片（或按下后直接移动）拖拽调整顺序，落点带虚线提示，松手即生效；被隐藏的卡片收进底部抽屉，点击抽屉条目即可恢复。顺序与显隐持久化到设置。

![监测卡片自定义演示](docs/monitor-card-edit.gif)

### 设置

- **启动器自检**：引擎目录、Python、模型目录、显卡、CUDA、端口、开机自启、局域网、接口连通
- **一键修复**：Python / CUDA 缺失时直接修，带进度条与当前步骤
- **窗口方式**：内置 WebView2 / Edge 应用窗口 / 默认浏览器标签 / 不自动打开
- **开机自启与自动运行**：登录后在系统托盘中启动（不弹主窗口，点击托盘图标可打开界面），可选自动运行指定模型
- **关闭行为**：关闭窗口时询问 / 退出并停止引擎并释放所有资源 / 最小化到系统托盘；可勾选下次不再提醒；Edge/浏览器模式保留窗口心跳超时
- **外观**：白天 / 夜间 / 跟随系统
- **界面语言**：简体中文 / 繁體中文 / English / 日本語
- **登录与局域网**：访问码、用户名密码、失败锁定、解除锁定
- **榜单来源**：HuggingFace / 魔搭，可填 API Key

## 窗口

| 方式 | 说明 |
| --- | --- |
| 内置窗口（默认） | WebView2 原生窗口，无浏览器 UI/插件/首启弹窗；关闭时可选择退出并停止引擎，或最小化到系统托盘 |
| Edge 应用窗口 | 回退选项，使用独立配置目录，不污染浏览记录 |
| 默认浏览器标签 | 最轻，零新进程，复用你已开的浏览器 |
| 不自动打开 | 只起后台服务，适合服务器或远程调试 |

回退链：

```
WebView2 内置窗口 → Edge 应用窗口 → 默认浏览器
```

点击 WebView2 窗口的 X 时按「关闭行为」执行：每次询问（默认，可在提示里勾选「下次不再提醒」）、退出启动器并停止由它启动的引擎并释放大模型显存/内存，或最小化到系统托盘。最小化后可从托盘图标重新打开窗口，右键托盘图标可退出并停止引擎；退出选项也会关闭后台自启实例，确保引擎和模型资源全部释放。Edge/浏览器模式仍按窗口心跳超时退出并停止引擎。重复启动只会聚焦已有窗口，不会起第二个服务。

![设置 · 窗口](docs/settings-window.png)

## 引擎与 Python 依赖

引擎仓库的典型结构（本 fork 默认源为 KurrynDev13/Basalt-Ada，即可切回官方 jesdga95/basalt）：

```
engines\
└─ basalt-v0.11.0-ada.1-windows-x64\
   ├─ bin\basalt.exe      引擎主体
   ├─ serve\              serve 程序
   ├─ pyproject.toml       依赖声明
   ├─ uv.lock              版本锁定（0.8.0 起严格校验）
   └─ .venv\              引擎专属虚拟环境（一键修复创建）
```

- 已验证引擎版本：0.7.1 / 0.7.3 / 0.8.0 / 0.10.0 / 0.11.0；Basalt-Ada：0.10.0-ada.2 / 0.11.0-ada.1
- 引擎需要 Python 3.12–3.14，依赖：`numpy / jinja2 / pyyaml / regex / tqdm / pillow / pypdf / psutil`；引擎 0.8.0 起会按自带的 `uv.lock` 严格校验版本，启动器的一键修复会在引擎目录建 `.venv` 并安装锁定版本
- 引擎还要 CUDA 13 运行库与 cuBLAS（`cublas64_13.dll`、`cublasLt64_13.dll`）；缺了会以 `-1073741515` 退出
- 启动器 exe 自带 psutil：监测页的网卡吞吐、CPU 频率、磁盘读写速率与引擎进程内存估算依赖它；缺失时这些项显示「需要 psutil」，不影响启动与推理
- 这些都由「设置 → 启动器自检」检查，缺 Python / 缺 CUDA 可以直接一键修复

## 局域网访问与安全

两层互相独立的保护：

1. **访问码 = 路径前缀**。局域网地址形如 `http://<主机IP>:8799/<访问码>/`，不带前缀一律 404。它用来挡端口扫描，不是密码
2. **单用户登录**。打开 `/<访问码>/` 后要输用户名和密码；本机 `127.0.0.1` 免登录

细节：

- 密码用 PBKDF2-HMAC-SHA256（20 万轮 + 随机盐）存散列，接口不返回散列
- 会话是 `HttpOnly` + `SameSite=Lax` 的 cookie，Path 就是访问码前缀，默认 24 小时，只存在内存
- 连续失败达到阈值（默认 5 次）锁定该 IP 30 分钟；没设密码时外部访问一律拒绝

![设置 · 登录](docs/settings-login.png)

## 多语言与主题

界面支持 **简体中文 / 繁體中文 / English / 日本語**，在「设置 → 外观 → 界面语言」切换，立即生效并记住；默认跟随系统语言，且「跟随系统」始终跟随系统当前语言。主题支持白天 / 夜间 / 跟随系统，侧栏底部还有快捷开关。切换是往返稳定的：翻译节点带循环防护与源文记忆，来回切换多次不会冻屏或留下残留文本。

![English](docs/overview-en.png)

![日本語](docs/overview-ja.png)

![夜间](docs/overview-dark.png)

![窄屏](docs/responsive.png)

![侧栏快捷配置](docs/sidebar-quick.png)

实现方式：中文是源文案，其它语言是 `web/i18n/<locale>.json` 里的「中文原文 → 译文」字典；渲染出的文本节点、`placeholder`/`title`/`aria-label` 会被就地替换，轮询和弹窗产生的新文本由 `MutationObserver` 继续翻译。

## 数据与隐私

- 仓库不含模型、运行时、日志或密钥
- `data\` 在本机生成：设置、日志、运行配置、WebView2 数据；已被 `.gitignore` 排除
- 里面有访问码、API Key 和会话信息，不要提交
- 默认只监听 `127.0.0.1`；只有显式开启「局域网访问」才会监听 `0.0.0.0`

## 从源码运行

```powershell
python -m pip install pywebview        # 内置窗口需要；不装会自动回退 Edge
python -m launcher.main                # 或 .\run.ps1 / start.bat
```

`run.ps1 -NoWindow` 只起服务；`python -m launcher.main --port 8799 --no-window` 同效。

## 构建与发布

发行包是 zip，里面是自包含的单文件 exe 加两个空目录：

```powershell
python -m pip install pyinstaller pywebview psutil
powershell -ExecutionPolicy Bypass -File tools\build.ps1 -Package
# 产物：dist\BasaltLauncher-v<版本>-windows-x64.zip（约 17.5 MB）
```

只构建 exe：`tools\build.ps1`。发布到本机工作区（调试用）：`tools\deploy.ps1 -Exe`。

### 校验下载

发行版未签名，SmartScreen 会提示「未知发布者」，选「仍要运行」即可。想确认完整性：

```powershell
Get-FileHash .\BasaltLauncher-v<版本>-windows-x64.zip -Algorithm SHA256
```

与 Release 附件里的 `SHA256SUMS.txt` 对照；构建来源可以验证：

```bash
gh attestation verify BasaltLauncher-v<版本>-windows-x64.zip --repo Hjialiang/basalt-launcher
```

发布流程在 `.github/workflows/release.yml`：打 `v*` tag 后由 GitHub Actions 在干净的 Windows 运行器上构建、生成 SHA256SUMS、写入构建溯源、发布 Release。winget 清单在 `packaging/winget/Hjialiang.BasaltLauncher.yaml`。

## 项目结构

```
app.py                 入口
run.ps1 / start.bat    启动脚本（run.ps1 -NoWindow 只起服务）
requirements.txt       Python 依赖
launcher/
  main.py              服务 + 单实例 + 心跳看门狗 + 窗口调度
  window.py            窗口层（WebView2 / Edge / 浏览器回退）
  tray.py              系统托盘图标与窗口关闭提示
  autostart.py         Windows 开机自启（HKCU Run，免管理员）
  api.py               HTTP 路由、静态页面、登录闸门
  auth.py              密码散列、会话、失败锁定
  engine.py            引擎进程、配置生成、日志、状态
  engines.py           引擎仓库、版本扫描、下载安装
  elevate.py           UAC 提权重启 + 内置 PawnIO 驱动安装
  fixers.py            一键修复 Python / CUDA
  models.py            .basalt 扫描与校验
  packinfo.py          .basalt 打包文件读取（v2 单文件 / v3 分卷）
  planner.py           占用预估（显存/内存/硬盘）
  recommend.py         按模型 + 显卡的启动参数建议（实测调优）
  telemetry.py         CPU/内存/磁盘/GPU/引擎指标
  probe.py             启动器自检
  settings.py          设置与路径
  hub.py               热门模型榜单
  net.py               局域网地址与防火墙
  pyenv.py             找可用的 Python
  workbuddy.py         WorkBuddy 一键配置
  harness.py           DeepSeek Harness 一键配置
  vendor/              内置传感器依赖（LibreHardwareMonitor DLL + PawnIO 安装程序）
web/                   index.html app.js style.css 及 i18n、图标
tools/                 build.ps1 package.ps1 deploy.ps1 regression.py 等
packaging/winget/      winget 清单
docs/                  截图
test_*.py / verify_*.py / selftest.py   测试与校验脚本（10 个测试 + 源码/exe 验证）
```

## 开发与回归

- 改文案：中文直接写进 `index.html` / `app.js`，跑 `python tools/extract_i18n.py` 生成待翻译清单，再补到 `web/i18n/*.json`
- 加语言：复制 `en.json` 翻译，扩展 `web/i18n.js` 的 `LOCALES` 和设置页下拉
- 回归：`python tools/regression.py`（启动器在跑、引擎可用），覆盖 52 项接口、权限、引擎启停、对话统计、局域网与登录；局域网权限段会自动开启局域网访问并在跑完恢复（`BASALT_LAN_HOST` / `BASALT_CODE` 可覆盖推导）
- 图标：`python tools/make_icon.py`

## 许可证

[Apache-2.0](LICENSE)。Basalt 引擎、模型与图标中的柱阵几何分别归各自作者所有。
