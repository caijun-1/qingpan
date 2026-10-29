# 清盘 · CleanDisk

一款为 Windows 打造的极简磁盘清理工具。单文件绿色运行，界面干净，清理规则透明。

A minimal disk cleaner for Windows. Single-file portable executable, clean interface, transparent cleaning rules.

[![Platform](https://img.shields.io/badge/Platform-Windows%2010%20%7C%2011-0078D4?logo=windows&logoColor=white)](#系统要求)
[![Python](https://img.shields.io/badge/Python-3.10%2B-3776AB?logo=python&logoColor=white)](#技术栈)
[![Size](https://img.shields.io/badge/Binary-18.2%20MB-brightgreen)](#下载)
[![License](https://img.shields.io/badge/License-Unspecified-lightgrey)](#许可证)

> [中文](#中文文档) · [English](#english)

---

## 中文文档

### 简介

清盘是一款免安装的 Windows 磁盘清理工具。下载 `清盘.exe` 双击即可使用，不需要安装、不需要管理员权限、不联网、不上传任何数据。

它只做三件事：找出可安全删除的垃圾文件、把大文件挑出来、把结果清楚地摆在你面前。

### 下载

前往本仓库的 [Releases](../../releases) 页面，下载最新的 `清盘.exe`。

- 无需安装，双击运行
- 单个文件约 18 MB
- 不写注册表（仅在本机 `%APPDATA%\QingPan\settings.json` 保存界面偏好）

### 功能

| 页面 | 说明 |
| --- | --- |
| 概览 | 自动识别所有本地分区（C/D/E/F…），环形图展示已用空间，点击磁盘卡片直接进入该盘的大文件扫描 |
| 垃圾清理 | 扫描 13 类可清理内容，按分类展示体积并支持逐项勾选，实时显示可释放空间 |
| 大文件 | 按分区扫描体积超过阈值的文件（默认 200 MB），可随时中止，支持删除到回收站或永久删除 |
| 设置 | 浅色/深色主题、删除方式（回收站/永久）、大文件阈值、管理员权限重启 |

### 清理范围

全部规则都是显式白名单，逐条列在 [`backend/junk.py`](backend/junk.py) 中，可以自行审阅和修改。

| 分类 | 说明 | 风险 | 需管理员 |
| --- | --- | --- | --- |
| 临时文件 | 软件运行时产生的临时数据 | 安全 | 否 |
| 系统临时文件 | `C:\Windows\Temp` 中的残留数据 | 安全 | 是 |
| 浏览器缓存 | Edge / Chrome / Firefox / Brave 等的网页缓存 | 安全 | 否 |
| 常用软件缓存 | 微信、QQ、音乐、视频剪辑等软件的缓存 | 安全 | 否 |
| 缩略图缓存 | 资源管理器的图片缩略图数据库，会重新生成 | 安全 | 否 |
| 显卡着色器缓存 | NVIDIA / AMD 着色器缓存，删除后游戏首次加载稍慢 | 安全 | 否 |
| 错误报告存档 | 系统与应用崩溃时生成的报告 | 安全 | 否 |
| 崩溃转储文件 | 程序异常退出生成的 dmp 文件，通常体积很大 | 安全 | 否 |
| Windows 日志 | CBS / DISM / WindowsUpdate 等日志 | 低风险 | 是 |
| Windows 更新缓存 | 已安装更新的安装包残留 | 低风险 | 是 |
| 预读取文件 | 系统启动预读缓存，删除后开机与首次启动稍慢 | 低风险 | 是 |
| 最近使用记录 | 资源管理器的最近访问与跳转列表 | 安全 | 否 |
| 回收站 | 已删除但仍占用磁盘空间的文件 | 谨慎 | 否 |

### 安全设计

清理工具最大的风险是误删，因此本项目的所有删除路径都受以下约束：

- **只清理白名单目录**，不递归删除整块磁盘
- **不跟随符号链接与目录重解析点**，避免越界删除
- **临时文件只删除 1 小时之前的**，避开正在写入的文件
- **占用中的文件自动跳过**，不会强行解锁
- **只删除已清空的目录**，绝不删除有内容的文件夹
- **默认删除到回收站**，可恢复；永久删除与清空回收站都有二次确认
- **扫描与清理共用同一套规则**，保证"看到多少就能清多少"
- **不访问网络**，没有任何遥测与上报

### 系统要求

- Windows 10 1809 及以上 / Windows 11
- WebView2 Runtime（Windows 11 已自带；Windows 10 通常随 Microsoft Edge 一同安装）
- 清理系统级项目（如 `C:\Windows\Temp`、更新缓存、预读取文件）需要以管理员身份运行，其余项目普通权限即可

### 从源码运行

```powershell
# 1. 获取代码
git clone https://github.com/caijun-1/qingpan.git
cd qingpan

# 2. 安装依赖（仅一个运行时依赖）
pip install pywebview

# 3. 启动
python main.py
```

调试模式下会打开开发者工具：

```powershell
$env:QP_DEBUG = "1"
python main.py
```

### 打包为单文件 exe

```powershell
pip install pyinstaller

pyinstaller --noconfirm --clean --onefile --noconsole `
  --name QingPan `
  --icon assets/app.ico `
  --add-data "ui;ui" `
  --exclude-module PIL `
  --exclude-module tkinter `
  main.py
```

产物位于 `dist\QingPan.exe`。

### 项目结构

```
qingli/
├── main.py                  # 程序入口：窗口创建、js_api、事件推送
├── backend/
│   ├── system.py            # 磁盘信息、DPI 与工作区、回收站、管理员提权
│   ├── junk.py              # 13 类垃圾的定义与扫描规则
│   ├── cleaner.py           # 文件删除、清空回收站、空目录剪枝
│   ├── largefiles.py        # 大文件遍历扫描
│   └── window_style.py      # DWM 圆角与无边框窗口缩放
├── ui/
│   ├── index.html           # 四个页面 + SVG 图标精灵
│   ├── styles.css           # 浅色 / 深色主题变量与组件样式
│   └── app.js               # 状态机、渲染、后端事件分发
├── assets/
│   ├── app.ico
│   └── icon.png
├── .gitignore
└── README.md
```

### 技术栈

| 层 | 选型 |
| --- | --- |
| 窗口与渲染 | [pywebview](https://pywebview.flowrl.com/) 6.x + Microsoft Edge WebView2 |
| 后端逻辑 | Python 3.10+，标准库为主，无重型依赖 |
| 前端 | 原生 HTML / CSS / JavaScript，无构建步骤、无框架 |
| 打包 | PyInstaller `--onefile --noconsole` |

选择 WebView2 的原因很直接：系统自带、无需内嵌 Chromium，成品只有 18 MB，而 Electron 方案动辄 150 MB 起步。

### 常见问题

**扫描出 20 GB，实际只清理掉一部分？**
被其他程序占用的文件会被自动跳过，这属于正常现象。关闭相关软件后重新扫描即可。

**为什么杀毒软件会报警？**
PyInstaller 的单文件模式会把 Python 解释器解压到临时目录执行，这是常见的启发式误报特征。本项目全部源码公开，可自行审阅或加入信任列表。

**首次启动有点慢？**
单文件 exe 需要先把自己解压到临时目录，通常会多花 1–2 秒。

**会删除我的个人文件吗？**
不会。垃圾清理只作用于上表列出的白名单目录；大文件页需要你手动勾选并二次确认才会删除。

**数据会上传吗？**
不会。程序不包含任何网络请求代码。

### 许可证

本项目目前未附加开源许可证文件。在添加 `LICENSE` 之前，默认保留所有权利。若计划正式开源，建议补充 MIT 或 Apache-2.0 许可证。

### 免责声明

本软件会删除磁盘文件。尽管已在设计上做了多重保护（白名单、二次确认、默认回收站），仍建议在清理前确认重要数据已有备份。使用本软件产生的任何后果由使用者自行承担。

---

## English

### Overview

CleanDisk (清盘) is a portable disk cleaner for Windows. Download `清盘.exe`, double-click, and it runs — no installer, no administrator rights required, no network access, no telemetry.

It does three things: find junk files that are safe to remove, surface large files worth reviewing, and present the results clearly.

### Download

Get the latest `清盘.exe` from the [Releases](../../releases) page of this repository.

- No installation — just run it
- A single ~18 MB executable
- No registry writes (UI preferences are stored in `%APPDATA%\QingPan\settings.json`)

### Features

| Page | Description |
| --- | --- |
| Overview | Detects all local volumes (C/D/E/F…) and renders usage as a ring chart. Click a card to jump straight to a large-file scan of that drive |
| Junk Cleanup | Scans 13 categories of removable content, shows per-category size, and lets you select items individually |
| Large Files | Scans a volume for files above a size threshold (200 MB by default). Cancellable at any time; deletes to the Recycle Bin or permanently |
| Settings | Light/dark theme, delete mode (Recycle Bin / permanent), size threshold, restart with administrator rights |

### What gets cleaned

Every rule is an explicit allow-list defined in [`backend/junk.py`](backend/junk.py) — review or modify it freely.

| Category | Description | Risk | Admin |
| --- | --- | --- | --- |
| Temporary files | Temp data produced by running applications | Safe | No |
| System temp files | Leftovers in `C:\Windows\Temp` | Safe | Yes |
| Browser caches | Web caches for Edge / Chrome / Firefox / Brave | Safe | No |
| Application caches | Caches of WeChat, QQ, music and video editing apps | Safe | No |
| Thumbnail cache | Explorer thumbnail database; regenerated automatically | Safe | No |
| GPU shader cache | NVIDIA / AMD shader caches; first game launch is slower afterwards | Safe | No |
| Error reports | Crash reports produced by Windows and applications | Safe | No |
| Crash dumps | `.dmp` files left by crashed programs, often very large | Safe | No |
| Windows logs | CBS / DISM / WindowsUpdate logs | Low | Yes |
| Windows Update cache | Installer leftovers of already-applied updates | Low | Yes |
| Prefetch data | Boot prefetch cache; boot and first launches get slower afterwards | Low | Yes |
| Recent items | Explorer recent files and jump lists | Safe | No |
| Recycle Bin | Files already deleted but still occupying disk space | Caution | No |

### Safety by design

The main risk of any cleaner is deleting the wrong thing, so every delete path is constrained:

- **Allow-listed directories only** — never wipes a whole volume
- **Never follows symlinks or directory reparse points**
- **Temp files must be at least 1 hour old**, avoiding files still being written
- **Locked files are skipped silently** rather than force-unlocked
- **Only empty directories are removed** — never a folder that still has content
- **Recycle Bin is the default**, so deletions are recoverable; permanent delete and emptying the Recycle Bin both require confirmation
- **Scan and clean share the same rules**, so the reported size matches what can actually be freed
- **No network access**, no telemetry, no reporting

### Requirements

- Windows 10 1809 or later / Windows 11
- WebView2 Runtime (bundled with Windows 11; usually already present on Windows 10 via Microsoft Edge)
- Cleaning system-level items (e.g. `C:\Windows\Temp`, update cache, prefetch) requires running as administrator; everything else works with normal user rights

### Run from source

```powershell
# 1. Clone
git clone https://github.com/caijun-1/qingpan.git
cd qingpan

# 2. Install the single runtime dependency
pip install pywebview

# 3. Launch
python main.py
```

Enable DevTools with:

```powershell
$env:QP_DEBUG = "1"
python main.py
```

### Build a single-file executable

```powershell
pip install pyinstaller

pyinstaller --noconfirm --clean --onefile --noconsole `
  --name QingPan `
  --icon assets/app.ico `
  --add-data "ui;ui" `
  --exclude-module PIL `
  --exclude-module tkinter `
  main.py
```

The output is `dist\QingPan.exe`.

### Project structure

```
qingli/
├── main.py                  # Entry point: window, js_api, event push
├── backend/
│   ├── system.py            # Drives, DPI/work area, Recycle Bin, elevation
│   ├── junk.py              # Definitions and scan rules for 13 categories
│   ├── cleaner.py           # File deletion, bin emptying, empty-dir pruning
│   ├── largefiles.py        # Recursive large-file scan
│   └── window_style.py      # DWM rounded corners and frameless resize
├── ui/
│   ├── index.html           # Four pages + SVG icon sprite
│   ├── styles.css           # Light / dark theme tokens and components
│   └── app.js               # State machine, rendering, event dispatch
├── assets/
│   ├── app.ico
│   └── icon.png
├── .gitignore
└── README.md
```

### Tech stack

| Layer | Choice |
| --- | --- |
| Window & rendering | [pywebview](https://pywebview.flowrl.com/) 6.x + Microsoft Edge WebView2 |
| Backend | Python 3.10+, standard library only, no heavy dependencies |
| Frontend | Vanilla HTML / CSS / JavaScript — no build step, no framework |
| Packaging | PyInstaller `--onefile --noconsole` |

WebView2 was chosen for a simple reason: it ships with the OS, so nothing has to bundle a Chromium runtime. The result is an 18 MB binary instead of the 150 MB+ an Electron build would need.

### FAQ

**The scan reports 20 GB but far less is freed?**
Files in use by other processes are skipped by design. Close the related applications and scan again.

**Why does antivirus flag the executable?**
PyInstaller's one-file mode unpacks the Python interpreter into a temp directory at runtime, which matches common heuristic signatures. All source code is public — review it, or add an exception.

**First launch feels slow?**
A one-file executable must unpack itself to a temp directory first, which adds a second or two.

**Will it delete my personal files?**
No. Junk cleanup is restricted to the allow-listed directories above; large-file deletion requires manual selection and confirmation.

**Does it send any data anywhere?**
No. The program contains no networking code.

### License

This project does not ship a license file yet. Until a `LICENSE` is added, all rights are reserved. If you intend to open-source it formally, MIT or Apache-2.0 is recommended.

### Disclaimer

This software deletes files from disk. Multiple safeguards are built in (allow-list, confirmation prompts, Recycle Bin by default), but please make sure important data is backed up before cleaning. Use at your own risk.