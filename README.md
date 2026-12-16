<p align="center">
  <img src="assets/icon.png" width="84" alt="留白的折纸鹤图标">
</p>

<h1 align="center">留白 · Liubai</h1>

<p align="center">
  Windows 磁盘清理工具，帮你分清缓存、项目文件和 AI 工作记录。
</p>

<p align="center">
  <a href="https://github.com/caijun-1/qingpan/releases/latest/download/Liubai.exe"><strong>下载 Windows x64 便携版</strong></a>
  &nbsp; · &nbsp; <a href="https://github.com/caijun-1/qingpan/releases/latest">发行说明与校验文件</a>
  &nbsp; · &nbsp; <a href="#english">English</a>
</p>

![留白空间概览，显示磁盘余量、分区使用率与快捷工具](docs/overview.png)

> 从 v2.0 起，原「清盘 CleanDisk」更名为「留白 Liubai」。原仓库地址和旧版下载保留。截图使用示例数据。

## 第一次使用

1. 下载 `Liubai.exe`，双击运行。通常使用标准权限即可。需要 Windows 10/11 x64 和 [Microsoft Edge WebView2 运行时](https://developer.microsoft.com/microsoft-edge/webview2/)。
2. 首页的**全面扫描**检查已知缓存目录。也可以进入 **AI 专清**，只选 Codex、Claude、Cursor 等其中一种工具。
3. 点击结果查看文件大小、修改时间与完整路径。勾选需要处理的项目，打开确认框再次核对清单。
4. 默认**移入回收站**。这些文件仍占用磁盘空间，可先在 Windows 回收站还原。确认不再需要后，再单独清空回收站。清空会影响当前用户从其他软件删除的文件。

**本版未使用代码签名证书。** 在发行页同时下载 `SHA256SUMS.txt`，用 PowerShell 检查下载的 EXE 与发布文件是否一致。

```powershell
(Get-FileHash -Algorithm SHA256 -LiteralPath .\Liubai.exe).Hash
Get-Content -LiteralPath .\SHA256SUMS.txt
```

## 哪些内容可以清理

全面扫描包含 **46 条清理规则**和 **14 条只读统计规则**。另有独立的项目扫描、大文件与重复文件工具。规则、路径和最低保留时间见 [backend/rules.py](backend/rules.py)。

| 功能 | 扫描范围 | 如何处理 |
| --- | --- | --- |
| AI 专清 | 16 个工具或数据来源，可单独选择。检查桌面端、命令行、编辑器和自动化浏览器的缓存、旧日志及崩溃转储 | 渲染缓存可推荐，诊断记录需手选。会话、作品、工作区和模型仅统计 |
| 系统与应用 | 用户和系统临时文件、浏览器、显卡、缩略图、应用缓存、更新下载、旧日志等 | 系统更新、临时目录、诊断记录和最近访问快捷方式需手选 |
| 开发缓存 | npm、npx、pip、NuGet、Go、Cargo、VS Code | 可能触发重新下载、安装或编译。离线使用的工具建议保留 |
| 项目缓存 | 指定目录中的 Python 字节码、pytest、mypy、Ruff、Vite、Next.js、Turbo 等缓存 | 单独选择项目后扫描。保留源码目录、构建产物目录和依赖目录本身 |
| 大文件 | 本地固定磁盘或所选文件夹，默认至少 200 MB | 按名称、路径、大小和时间筛选或排序，可定位原文件 |
| 重复文件 | 默认至少 5 MB。按大小、首尾片段、完整 SHA-256 和逐字节比较依次核对 | 每组至少保留一份。可自行挑选副本，或明确选择每组保留最新文件 |

### AI 专清

![AI 专清的规则筛选、保护统计与文件选择](docs/ai-results.png)

| 来源 | 检查内容 | 保留内容举例 |
| --- | --- | --- |
| Codex | 桌面端及内置浏览器分区、工具目录元数据、旧诊断文件 | 会话、归档、配置、认证、生成图片、可视化项目和工作树 |
| Claude / Claude Code、ChatGPT | 网页、脚本和图形缓存，Claude 调试日志与崩溃转储 | 项目历史、文件快照、设置与登录数据 |
| Cursor、Windsurf、Trae、Antigravity、Kiro、Qoder | 代码与渲染缓存、旧日志、崩溃转储 | 工作区、扩展、对话和项目资料 |
| Gemini CLI、OpenCode、Copilot CLI、OpenClaw | 指定日志目录中符合规则的文件 | Gemini 的 `tmp` 可能包含聊天记录，整目录仅统计 |
| 浏览器自动化 | Playwright、Puppeteer 临时用户配置下的浏览器缓存 | 浏览器本体、Cookie 和会话数据 |
| Cline / Roo Code、本地模型 | 只读统计默认位置的任务数据和 Ollama、LM Studio、Hugging Face 模型 | 不提供批量删除入口 |

只检查已知位置。Codex 和 Claude Code 支持 `CODEX_HOME` 与 `CLAUDE_CONFIG_DIR`。应用版本、安装方式和自定义路径会影响识别结果。找不到匹配目录时，留白不会扩大范围去猜测哪些文件可以删除。

<details>
<summary>查看深色主题</summary>

![留白深色主题](docs/dark.png)

</details>

## 清理前请留意

- **推荐**项目仅在回收站模式下预选，仍需确认。**手动确认**项目默认不选。**仅统计**项目不生成可删除的文件清单。
- 默认保留最近一天修改的缓存。部分规则要求至少保留 3、7、14 或 30 天，设置中可延长到 90 天。大文件和重复文件遵循各自的大小阈值，不受缓存保留时间限制。
- 扫描只读。执行前复核文件身份、大小、时间与排除目录，跳过已变化、被占用或没有权限的项目。不会主动解锁、修改文件属性或删除整个文件夹。回收失败不会自动改为永久删除。
- 对于重要项目，可先在 **设置 → 排除文件夹** 中添加目录。符号链接、重解析点、云端占位文件与多重硬链接不列为清理候选。大文件和重复文件还跳过 Windows、AppData 及常见的工具私有目录。
- 结果按文件逻辑大小统计，采用 1024 进制。文件压缩、硬链接、稀疏分配和系统活动会影响实际空间变化。单次扫描最多保留 250,000 个候选，重复文件最多列出重复占用最大的 300 组。达到上限时可缩小扫描范围。
- 扫描和常规清理可以停止，已执行的操作不会回滚。请先关闭相关应用并备份重要文件。永久删除和清空回收站无法通过本工具撤销。
- 扫描、比对和清理均在本机执行，无需账号或联网服务。偏好、排除目录和最近 50 次汇总记录位于 `%APPDATA%\Liubai\settings.json`。记录不包含被处理的文件名和路径。首次升级会读取旧版主题和大文件阈值，重置删除方式和统计，保留旧配置文件。

## 源码运行与打包

建议使用 Windows x64、Python 3.12 和 PowerShell 7。页面使用本地 HTML、CSS 与 JavaScript，无需 Node 构建。

```powershell
git clone https://github.com/caijun-1/qingpan.git
Set-Location qingpan
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements-build.txt
.\.venv\Scripts\python.exe main.py
```

```powershell
# 单元测试、原生 WebView2 集成测试
.\.venv\Scripts\python.exe -m unittest discover -s tests
.\.venv\Scripts\python.exe tests\native_smoke.py

# 打包，然后检查生成的 Windows 窗口
.\tools\build.ps1 -Python .\.venv\Scripts\python.exe
.\tools\check-exe.ps1
```

打包产物为 `dist\Liubai.exe` 和 `dist\SHA256SUMS.txt`。可选的 [浏览器界面测试](tests/ui_smoke.py) 与 [图标编译](tools/icons.py) 需要 Python 的 Playwright 包和已安装的 Chrome，可通过 `BROWSER_CHANNEL` 改用其他受支持的浏览器通道。详见 [图标和插画说明](docs/artwork.md)。

## English

**Liubai** (formerly CleanDisk) is a portable Windows disk cleaner with a Chinese-language interface. [Download Liubai.exe](https://github.com/caijun-1/qingpan/releases/latest/download/Liubai.exe) for Windows 10/11 x64 with WebView2. The executable is unsigned. Compare its SHA-256 digest with the checksum on the [release page](https://github.com/caijun-1/qingpan/releases/latest).

- Scan system, browser, development and AI application caches, or select one source. Review file paths and uncheck anything you want to keep.
- AI session archives, generated work and local model directories covered by the protected rules are counted separately. They cannot be selected for cleanup.
- Search a chosen folder for project caches, large files or byte-identical duplicates. The duplicate tool keeps at least one copy per group and compares the remaining copy again before removal.
- The default operation requests Windows recycling. Recycled files still use disk space. Emptying the bin is a separate operation that also affects files recycled by other applications.
- Scans and comparisons run locally. Preferences, exclusions and the last 50 summary records are stored under `%APPDATA%\Liubai`. Back up important files before using permanent deletion.

## 许可

本仓库暂未附加开源许可证。No open-source license is included.
