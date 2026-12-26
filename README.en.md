# Basalt Launcher · Basalt-Ada Custom Edition

[![version](https://img.shields.io/badge/version-0.3.11--ada-blue)](https://github.com/gyduck/basalt-launcher-ada)
[English](README.en.md) · [简体中文](README.md)

A Windows GUI launcher for the [Basalt](https://github.com/jesdga95/basalt) inference engine: manage engine versions, pick `.basalt` model packs, tune launch parameters, watch hardware and engine metrics, and expose it on your LAN when needed. **It is not a chat product** — point your own agent or client at `http://127.0.0.1:8080/v1`.

> **This is the Basalt-Ada (RTX 40 series / sm_89) custom edition**: based on upstream [Hjialiang/basalt-launcher](https://github.com/Hjialiang/basalt-launcher) v0.3.11, adding monitor-page power/temperature/PCIe enhancements, UAC elevation + bundled PawnIO, WorkBuddy / DeepSeek Harness one-click setup, context auto-sync and more — see the next section.

Since 0.3.0 the UI runs in a **WebView2 window**: no extra Edge instance, no browser extensions, no first-run/import prompts.

## Customizations of this fork (Basalt-Ada)

Compared with upstream v0.3.11, this fork adds the following customizations (verified on a real RTX 4070 Ti SUPER 16GB / 64GB RAM / i5-12600KF machine; test suite 10/10 passing):

### Engine and hardware

- **Basalt-Ada engine source**: one-click switch of the update source to `KurrynDev13/Basalt-Ada` (RTX 40 series / sm_89 optimized), coexisting with the official upstream source
- **Bundled sensor dependencies**: `launcher/vendor/` ships LibreHardwareMonitor 0.9.6, .NET runtime DLLs and the PawnIO 2.2.0 installer — no manual dependency installation
- **UAC elevation restart**: one-click elevation for full hardware read access (MSR registers, etc.), with bundled silent PawnIO installation and status polling
- **RTX 4070 Ti SUPER recommended settings**: auto-detects the hardware config (4070 Ti SUPER / 64GB / 12600KF), one click to apply measured tuned parameters

### Monitor page enhancements

- **Power cards**: GPU / CPU power shown independently (current / limit, cumulative energy kWh) with power curves
- **Temperature cards**: CPU / GPU / hotspot / VRAM as four independent readings, with °C/°F toggle and auto-shrinking numbers to prevent wrapping
- **PCIe link card**: link generation / width detection and bandwidth conversion
- **DDR / TDP / peak telemetry**: memory type and rated TDP detection, temperature / power peak tracking, GPU fan-stop detection
- **Engine version detection fixes**: full version comparison with release suffixes (-ada.N), version display consistent with the engine list, update-verdict display (rate-limit errors no longer mask the verdict)
- **Monitor card customization**: click **Customize cards** to enter edit mode — all 14 cards (hardware / engine / KV / latency / expert) can be hidden via the corner × button and reordered by dragging (press-and-move or long-press to pick up, dashed drop hint); hidden cards collect in a bottom drawer and restore on click; order and visibility persist

### Integration and automation

- **WorkBuddy / DeepSeek Harness one-click setup**: one click to write the local model provider (basalt-local) into the DSH / WorkBuddy config
- **Context auto-sync**: automatically syncs context settings to the DeepSeek Harness patch when the engine loads — no manual clicking
- **Single instance**: isolated per install directory; multiple installs don't block each other

### Other

- **i18n expanded to 909 entries** (Simplified Chinese / Traditional Chinese / English / Japanese), covering all pages including engine/model/chat/monitor; round-trip switching between the four locales is stable (no freeze, no leftovers), and "follow system" really follows the OS locale
- **Test suite**: 9 `test_*.py` scripts in the repo root, three more under `tools/`, plus verify_source_cpu / verify_exe / selftest

## Why use it

- **One exe, ready to run** — CPython is bundled; nothing to install
- **Clean window** — no browser chrome, extensions or first-run popups; built-in / Edge / browser / do-not-open modes
- **Full engine lifecycle** — `engines\` repository, version switch, update checks, mirror downloads, zip install, removal
- **Self-check that repairs** — Python and CUDA/cuBLAS problems fixed in one click with progress; engines with `uv.lock` get their own `.venv` at the pinned versions
- **Auto-save** — every setting is stored as you change it

## Install

Latest: **[v0.3.11-ada](https://github.com/gyduck/basalt-launcher-ada/releases/latest)** (Basalt-Ada / RTX 40 series custom edition)

1. Download `BasaltLauncher-v0.3.11-ada-windows-x64.zip` (the Release ships `SHA256SUMS.txt` for verification)
2. Extract to a writable folder (avoid `C:\Program Files` unless running as admin)
3. Run `BasaltLauncher\BasaltLauncher.exe`

```
BasaltLauncher\
├─ BasaltLauncher.exe    bundles CPython; double-click to run
├─ data\                 settings/logs/WebView2 data, created on first run
└─ engines\              engine versions live here (default repository)
```

Install or select an engine under **Engine management**, import a `.basalt` pack under **Models**, then start it from **Run**.

Notes:

- The built-in window needs the **WebView2 Runtime** (bundled with Windows 11; installed with Edge on Windows 10). If missing, the launcher falls back to an Edge app window, then the default browser
- Only the engine (`basalt.exe serve`) needs Python 3.12–3.14 and its dependencies; Self-check lists what is missing or differs from `uv.lock`, and can install it
- The exe is unsigned; choose "Run anyway" if SmartScreen warns

## Interface

![Overview](docs/overview-en.png)

![Run](docs/run-en.png)

![Monitor](docs/monitor-en.png)

## Features

### Overview

Engine and model side by side: version, pid, port, uptime, size, context, KV, load state, file paths. Below it: decode/prefill speed, draft hit rate, VRAM and RAM usage and the engine log.

This fork: the popular `.basalt` list moved to the **Models** page; the top cards now include instruction-set tags and VRAM / RAM info, with the local-machine card below the performance cards.

### Engine management

- **Repository**: defaults to `engines\` next to the launcher (created on first run); can point at another disk or NAS
- **Version detection and switching**: finds `basalt-v*` inside the repository; a repository root or a specific version folder both work; after switching, **the selected version is what actually launches**, and the version shown in the UI matches the running engine (release suffixes like `-ada.N` included)
- **Environment repair**: every engine row carries a "Repair environment" button (creates/validates the engine's own `.venv` from `uv.lock`, with live progress); switching to an engine that lacks `.venv` triggers the repair automatically
- **FFmpeg DLL auto-fill**: on install/switch, if the new engine's bin lacks `avformat-*.dll`, it is copied from the launcher's bin or an existing engine's bin (otherwise the video capability stays off)
- **Update checks**: queries GitHub directly, prereleases included
- **Downloads**: domestic mirrors (ghproxy, ghfast, hub.gitmirror, gh-proxy), live progress, cancel at any time, sha256 verification, automatic extraction; failures never damage the current install
- **Local zip install**: pick a zip, no manual extraction needed
- **Removal**: drop the record only, or delete the files too

![Engine management](docs/engines-en.png)

### Models

Scans model folders for `.basalt` packs, imports them manually, sets the current model, reveals the file, removes it. Paths only — no network downloads. Supports v2 single-file packs and v3 packs in parts: select the `-01.basalt` start part, and the launcher checks that the other parts are present; importing into a model folder copies all parts of the pack.

This fork adds to the Models page:

- **Popular list**: the popular `.basalt` model list (moved here from the Overview page), above the imported-models card, one-click import
- **One-click setup**: WorkBuddy / DeepSeek Harness one click to write the local model provider (basalt-local) into the config, with a config preview and one-click copy
- **Optimized settings**: recommended parameters auto-detected from this machine's hardware (e.g. RTX 4070 Ti SUPER measured tuning), one click to apply

![Models](docs/models-en.png)

### Run

- **Footprint estimate**: VRAM / RAM / disk, recomputed live as parameters change, with a verdict
- **Every launch parameter**: port, context, KV precision and residency, concurrency, vision, expert table I/O, speculative window, expert cache, VRAM/RAM reserves, extra args, LAN
- **Control**: start / stop / restart, API key, live console
- **Recommended settings**: one click to fill a measured configuration; parameters lock while the model runs
- **Multi-GPU**: per-GPU selection with peer / split working modes, see below

### Multi-GPU

- **GPU multi-select**: tick any number of NVIDIA GPUs on the Run page; the second GPU must also be Blackwell (RTX 50 series) and the lowest index is the main GPU
- **Working mode**: `split` puts whole layers on each GPU — faster decoding, but slower cold prefill of brand-new very long prompts; `peer` lets the second GPU share experts — expert rows travel over PCIe, with little gain when the second GPU sits on a slow link (e.g. PCIe x4)
- **Second-GPU VRAM reserve**: raise it when the second GPU also drives a display or other apps (peer mode only)
- **Resident-RAM expert cap**: limits the page-locked expert cache; lower it when RAM is tight
- **Recommended settings**: dual-GPU machines get a tuned multi-GPU preset
- The footprint estimate lists per-GPU weight / expert / budget splits; Overview and Monitor show separate load and memory rows and curves for each card

### Chat

A small self-test chat: every reply reports first-token latency, decode/prefill tok/s and draft hit rate; the stats bar summarizes the session; temperature, max output and thinking level are adjustable.

### Monitor

Real-time hardware and engine metrics, each with a line chart:

- **Core six**: CPU / RAM / disk / network / GPU load / GPU memory; with multiple GPUs each card gets its own load / memory row and chart (main and second in different colours)
- **Power** (added by this fork): GPU / CPU power shown independently — current / limit power, cumulative energy (kWh) and peaks, with power curves
- **Temperature** (added by this fork): CPU / GPU / hotspot / VRAM as four independent readings, with °C / °F toggle and auto-shrinking numbers; temperature peak tracking
- **PCIe link** (added by this fork): link generation / width detection and bandwidth conversion
- **Memory and TDP** (added by this fork): DDR memory type and rated TDP detection; GPU fan-stop detection
- **Engine metrics and expert map**: one cell per expert, blue = VRAM, grey = RAM, amber = SSD; bright cells were used in the last second

Network throughput, CPU frequency and disk I/O rates come from the psutil bundled into the launcher; without it those items show a "psutil required" notice and everything else keeps working. CPU core temperature and package power need admin rights + the PawnIO driver (safe degradation when not elevated).

![Monitor](docs/monitor-en.png)

**Card customization** (added by this fork): every card on the Monitor page supports edit mode — after clicking **Customize cards**, a corner × button hides that card; press a card (or press and move) to drag-reorder it with a dashed drop hint, applied on release; hidden cards collect in a bottom drawer and restore on click. Order and visibility persist to settings.

![Monitor card customization demo](docs/monitor-card-edit.gif)

### Settings

- **Self-check**: engine directory, Python, model folders, GPU, CUDA, port, autostart, LAN, API reachability
- **One-click repair**: Python / CUDA fixes with a progress bar and the current step
- **Window mode**: built-in WebView2 / Edge app window / default browser tab / do not open
- **Autostart and auto-run**: start in the system tray at login (no main window; click the tray icon to open it), optionally load a model
- **Close behaviour**: ask / exit and stop the engine (release all resources) / minimize to system tray when closing the window; optionally remember the choice; Edge/browser modes keep the window heartbeat timeout
- **Appearance**: light / dark / system
- **Language**: Simplified Chinese / Traditional Chinese / English / Japanese
- **Login and LAN**: access code, username/password, failure lockout, unlock
- **Model source**: HuggingFace / ModelScope, optional API key

## Window modes

| Mode | Description |
| --- | --- |
| Built-in (default) | Native WebView2 window: no browser UI, extensions or first-run prompts; on close choose exit and stop the engine, or minimize to the system tray |
| Edge app window | Fallback; own profile, keeps your browsing history clean |
| Default browser tab | Lightest: no extra process, reuses your running browser |
| Do not open | Server only, for remote or headless use |

Fallback chain:

```
WebView2 window → Edge app window → default browser
```

Clicking the X of the WebView2 window follows the close behaviour: ask every time (default; the prompt has a "Don't ask again" checkbox), exit the launcher and stop the engine it started while releasing the model's VRAM/RAM, or minimize to the system tray. From the tray icon you can reopen the window; right-click the tray icon to exit and stop the engine. The exit option also closes a background autostart instance so the engine and model resources are fully released. Edge/browser modes still exit on window heartbeat timeout and stop the engine. Launching again focuses the existing window instead of starting a second server.

![Settings · window](docs/settings-window-en.png)

## Engine and Python dependencies

Typical engine repository layout (this fork defaults to KurrynDev13/Basalt-Ada; switchable back to official jesdga95/basalt):

```
engines\
└─ basalt-v0.11.0-ada.1-windows-x64\
   ├─ bin\basalt.exe      the engine binary
   ├─ serve\              the serve program
   ├─ pyproject.toml       dependency declaration
   ├─ uv.lock              version lock (strictly verified since 0.8.0)
   └─ .venv\              the engine's own venv (built by one-click repair)
```

- Verified engine versions: 0.7.1 / 0.7.3 / 0.8.0 / 0.10.0 / 0.11.0; Basalt-Ada: 0.10.0-ada.2 / 0.11.0-ada.1
- The engine needs Python 3.12–3.14 with `numpy / jinja2 / pyyaml / regex / tqdm / pillow / pypdf / psutil`; since engine 0.8.0 it verifies versions against its bundled `uv.lock`, and the launcher's one-click repair builds the engine's own `.venv` at those pinned versions
- It also needs the CUDA 13 runtime and cuBLAS (`cublas64_13.dll`, `cublasLt64_13.dll`); without them it exits with `-1073741515`
- The launcher exe bundles psutil: network throughput, CPU frequency, disk I/O rates and the engine-process memory estimate on the Monitor page use it; without it those items show a notice and neither starting nor inference is affected
- Settings → Self-check verifies all of this and can repair missing Python or CUDA

## LAN access and security

Two independent gates:

1. **Access code = path prefix.** The LAN URL is `http://<host>:8799/<code>/`; requests without the prefix get a plain 404. It defeats port scanners, but it is **not** a password
2. **Single-user login.** After reaching `/<code>/` you need a username and password; local `127.0.0.1` requests skip login

Details:

- Passwords are stored as PBKDF2-HMAC-SHA256 (200k rounds, random salt) and never returned
- Sessions are `HttpOnly`, `SameSite=Lax` cookies scoped to the code prefix, kept in memory only, 24 hours by default
- Repeated failures lock the client IP (5 tries / 30 minutes by default); without a password, remote access is refused

## Languages and themes

Simplified Chinese / Traditional Chinese / English / Japanese, switched under **Settings → Appearance → Language** and remembered; the default follows the OS locale, and "follow system" always tracks the OS locale. Themes: light / dark / system, with quick pickers at the bottom of the sidebar. Switching is round-trip stable: translated nodes carry cycle guards and source-text memory, so switching back and forth never freezes or leaves leftovers.

![日本語](docs/overview-ja.png)

![Dark](docs/overview-dark-en.png)

![Narrow window](docs/responsive-en.png)

![Sidebar quick settings](docs/sidebar-quick-en.png)

Mechanically: Chinese is the source copy, the other locales are `"Chinese source" → "translation"` dictionaries in `web/i18n/<locale>.json`; rendered text nodes and `placeholder`/`title`/`aria-label` are replaced in place, and a `MutationObserver` keeps translating later output.

## Data and privacy

- No models, runtimes, logs or secrets are committed
- `data\` is created locally: settings, logs, run configs, WebView2 data; it is gitignored
- It contains the access code, API key and session state — never commit it
- The server binds `127.0.0.1` unless LAN access is explicitly enabled

## Running from source

```powershell
python -m pip install pywebview        # for the built-in window; without it the launcher falls back to Edge
python -m launcher.main                # or .\run.ps1 / start.bat
```

`run.ps1 -NoWindow` starts the server only; `python -m launcher.main --port 8799 --no-window` does the same.

## Build and release

Releases are a zip containing a self-contained single-file exe and two empty folders:

```powershell
python -m pip install pyinstaller pywebview psutil
powershell -ExecutionPolicy Bypass -File tools\build.ps1 -Package
# -> dist\BasaltLauncher-v<version>-windows-x64.zip (~17.5 MB)
```

Exe only: `tools\build.ps1`. Deploy to a local workspace: `tools\deploy.ps1 -Exe`.

### Verifying downloads

Releases are unsigned; SmartScreen shows "unknown publisher" on first run — choose "Run anyway". To verify integrity:

```powershell
Get-FileHash .\BasaltLauncher-v<version>-windows-x64.zip -Algorithm SHA256
```

Compare with `SHA256SUMS.txt` on the release, and verify provenance:

```bash
gh attestation verify BasaltLauncher-v<version>-windows-x64.zip --repo Hjialiang/basalt-launcher
```

The release workflow lives in `.github/workflows/release.yml`: pushing a `v*` tag builds on a clean Windows runner, writes SHA256SUMS, attaches build provenance and publishes the release. The winget manifest is at `packaging/winget/Hjialiang.BasaltLauncher.yaml`.

## Project layout

```
app.py                 entry point
run.ps1 / start.bat    launch scripts (run.ps1 -NoWindow: server only)
requirements.txt       Python dependencies
launcher/
  main.py              server + single instance + watchdog + window dispatch
  window.py            window layer (WebView2 / Edge / browser fallback)
  tray.py              system tray icon and window-close prompt
  autostart.py         Windows autostart (HKCU Run, no admin needed)
  api.py               HTTP routes, static files, login gate
  auth.py              password hashing, sessions, lockout
  engine.py            engine process, config, logs, state
  engines.py           engine repository, version scan, download/install
  elevate.py           UAC elevation restart + bundled PawnIO driver install
  fixers.py            one-click Python / CUDA repair
  models.py            .basalt scanning and validation
  packinfo.py          .basalt pack reading (v2 single-file / v3 parts)
  planner.py           footprint estimate (VRAM/RAM/disk)
  recommend.py         launch-parameter suggestions by model + GPU (measured tuning)
  telemetry.py         CPU/RAM/disk/GPU/engine metrics
  probe.py             self-check
  settings.py          settings and paths
  hub.py               popular model lists
  net.py               LAN address and firewall
  pyenv.py             Python discovery
  workbuddy.py         WorkBuddy one-click setup
  harness.py           DeepSeek Harness one-click setup
  vendor/              bundled sensor deps (LibreHardwareMonitor DLLs + PawnIO installer)
web/                   index.html, app.js, style.css, i18n, icons
tools/                 build.ps1, package.ps1, deploy.ps1, regression.py, ...
packaging/winget/      winget manifest
docs/                  screenshots
test_*.py / verify_*.py / selftest.py   test and verification scripts (10 tests + source/exe checks)
```

## Development and regression

- UI text: Chinese is the source; run `python tools/extract_i18n.py` to list new strings, then add them to `web/i18n/*.json`
- New locale: copy `en.json`, translate, extend `LOCALES` in `web/i18n.js` and the Settings dropdown
- Regression: `python tools/regression.py` (launcher running, engine available) — 52 checks across the API, settings, four locales, engine start/stop, chat stats, LAN 404/401/login/logout and lockout handling; the LAN section enables LAN access automatically and restores it afterwards (`BASALT_LAN_HOST` / `BASALT_CODE` override the derivation)
- Icons: `python tools/make_icon.py`

## License

[Apache-2.0](LICENSE). The Basalt engine, model packs, and the column geometry of the logo belong to their respective authors.
