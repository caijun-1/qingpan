"""Explicit Windows paths. No recursive wildcard, shell expansion or executable commands."""

from __future__ import annotations

import os
from dataclasses import dataclass
from os.path import join

from backend.paths import key, local_path

AI = "AI 工具"
DEV = "开发缓存"
SYS = "系统清理"
APP = "应用缓存"
LOGS = ("*.log", "*.log.*", "*.log-*", "*.old.log", "*.log.gz")
WEB = ("Cache", "Code Cache", "GPUCache", "DawnGraphiteCache", "DawnWebGPUCache", "DawnCache")
AI_TOOLS = {
    "codex": "Codex",
    "claude": "Claude / Claude Code",
    "cursor": "Cursor",
    "trae": "Trae",
    "antigravity": "Antigravity",
    "gemini": "Gemini CLI",
    "windsurf": "Windsurf",
    "kiro": "Kiro",
    "qoder": "Qoder",
    "chatgpt": "ChatGPT",
    "opencode": "OpenCode",
    "copilot": "Copilot CLI",
    "openclaw": "OpenClaw",
    "automation": "浏览器自动化",
    "ide": "Cline / Roo Code",
    "local": "本地模型",
}


@dataclass(frozen=True)
class Source:
    path: str
    patterns: tuple[str, ...] = ()
    recursive: bool = True


@dataclass(frozen=True)
class Rule:
    id: str
    name: str
    desc: str
    group: str
    sources: tuple[Source, ...]
    risk: str = "suggested"
    age: int = 1
    admin: bool = False
    mode: str = "cache"

    @property
    def tool(self) -> str:
        return self.id.partition("_")[0] if self.group == AI else ""


def dirs(*paths: str, patterns: tuple[str, ...] = (), recursive: bool = True) -> tuple[Source, ...]:
    return tuple(Source(p, patterns, recursive) for p in dict.fromkeys(paths))


def web_cache(*profiles: str, extra: tuple[str, ...] = ()) -> tuple[Source, ...]:
    return dirs(*(join(root, sub) for root in profiles for sub in WEB + extra))


@dataclass(frozen=True)
class Locations:
    home: str
    local: str
    roaming: str
    temp: str
    windows: str
    program: str
    codex: str
    claude: str

    @classmethod
    def system(cls):
        home = os.path.expanduser("~")
        local = os.environ.get("LOCALAPPDATA") or join(home, "AppData", "Local")
        roaming = os.environ.get("APPDATA") or join(home, "AppData", "Roaming")
        windows = os.environ.get("SYSTEMROOT") or r"C:\Windows"

        def custom(name, default):
            path = os.path.normpath(os.environ.get(name) or default)
            if (
                local_path(path)
                and os.path.dirname(path) != path
                and key(path) not in {key(x) for x in (home, local, roaming, windows)}
            ):
                return path
            return default

        temp = custom("TEMP", join(local, "Temp"))
        if os.path.basename(temp).casefold() not in {"tmp", "temp"}:
            temp = join(local, "Temp")
        return cls(
            home,
            local,
            roaming,
            temp,
            windows,
            os.environ.get("PROGRAMDATA") or r"C:\ProgramData",
            custom("CODEX_HOME", join(home, ".codex")),
            custom("CLAUDE_CONFIG_DIR", join(home, ".claude")),
        )


def ai_rules(p: Locations) -> list[Rule]:
    h, ro, lo, cx, cl = p.home, p.roaming, p.local, p.codex, p.claude
    cx_app = join(ro, "Codex")
    cx_web = join(cx_app, "web", "Codex")
    cx_store = join(lo, "Packages", "OpenAI.Codex_*", "LocalCache", "Roaming", "Codex")
    gem = join(h, ".gemini")
    ag = join(gem, "antigravity")
    claude_app = join(ro, "Claude")
    claude_store = join(lo, "Packages", "Claude_*", "LocalCache", "Roaming", "Claude")
    apps = (
        ("cursor", "Cursor", ("Cursor",)),
        ("windsurf", "Windsurf", ("Windsurf", "Windsurf - Next")),
        ("trae", "Trae", ("Trae", "Trae CN")),
        ("antigravity", "Antigravity", ("Antigravity", "Antigravity IDE")),
        ("kiro", "Kiro", ("Kiro",)),
        ("qoder", "Qoder", ("Qoder",)),
    )
    rules = [
        Rule(
            "codex_cache",
            "Codex 桌面缓存",
            "桌面端、内置浏览器与工具分区的网页和图形缓存。",
            AI,
            web_cache(
                cx_app,
                cx_store,
                join(cx_web, "Default"),
                join(cx_web, "codex-browser-app"),
                join(cx_web, "Default", "Partitions", "*"),
                join(cx_store, "web", "Codex", "Default"),
            )
            + dirs(join(cx_web, "ShaderCache"), join(cx_web, "GPUPersistentCache")),
        ),
        Rule(
            "codex_tools",
            "Codex 工具缓存",
            "工具目录和连接器元数据，使用时会重新获取。",
            AI,
            dirs(
                *(
                    join(cx, "cache", x)
                    for x in (
                        "codex_app_directory",
                        "codex_apps_server_info",
                        "codex_apps_tools",
                        "computer-use",
                    )
                ),
                patterns=("*.json", "*.tmp"),
            ),
            "review",
            7,
        ),
        Rule(
            "codex_logs",
            "Codex 诊断记录",
            "桌面端和命令行的旧日志与崩溃转储。排查问题时建议保留。",
            AI,
            dirs(
                join(cx, "log"),
                join(cx, "logs"),
                join(cx_app, "logs"),
                join(lo, "Codex", "Logs"),
                join(cx_store, "logs"),
                patterns=LOGS,
            )
            + dirs(
                join(cx_app, "Crashpad", "reports"), join(cx_web, "Crashpad", "reports"), patterns=("*.dmp",)
            ),
            "review",
            7,
        ),
        Rule(
            "claude_cache",
            "Claude 桌面缓存",
            "页面、脚本与显卡缓存，保留登录状态和本地存储。",
            AI,
            web_cache(claude_app, claude_store, join(claude_app, "Partitions", "*")),
        ),
        Rule(
            "claude_logs",
            "Claude Code 与桌面诊断",
            "调试文本、旧日志及崩溃转储。",
            AI,
            dirs(join(cl, "debug"), patterns=LOGS + ("*.txt",))
            + dirs(join(claude_app, "logs"), join(claude_store, "logs"), patterns=LOGS)
            + dirs(join(claude_app, "Crashpad", "reports"), patterns=("*.dmp",)),
            "review",
            7,
        ),
        Rule(
            "chatgpt_cache",
            "ChatGPT 桌面缓存",
            "仅检查 Windows 客户端的网页缓存。",
            AI,
            web_cache(
                join(ro, "ChatGPT"),
                join(lo, "Packages", "OpenAI.ChatGPT-Desktop_*", "LocalCache", "Roaming", "ChatGPT"),
            ),
        ),
    ]
    for ident, title, names in apps:
        roots = [join(ro, name) for name in names]
        rules.append(
            Rule(
                ident,
                title + " 缓存",
                "渲染与编译缓存，保留扩展、设置和工作区数据。",
                AI,
                web_cache(*roots, extra=("CachedData",)),
            )
        )
        crashes = [join(root, "Crashpad", "reports") for root in roots]
        if ident == "antigravity":
            crashes.append(join(ag, "crashes"))
        rules.append(
            Rule(
                ident + "_logs",
                title + " 诊断记录",
                "编辑器旧日志和崩溃转储。",
                AI,
                dirs(*(join(root, "logs") for root in roots), patterns=LOGS)
                + dirs(*crashes, patterns=("*.dmp",)),
                "review",
                7,
            )
        )
        rules.append(
            Rule(
                ident + "_workspace",
                title + " 工作区",
                "本地工作区状态、历史与扩展数据。",
                AI,
                dirs(*(join(root, "User", "workspaceStorage") for root in roots)),
                "protected",
                0,
            )
        )
    for ident, title, path in (
        ("opencode", "OpenCode", join(h, ".local", "share", "opencode", "log")),
        ("gemini", "Gemini CLI", join(gem, "logs")),
        ("copilot", "Copilot CLI", join(h, ".copilot", "logs")),
        ("openclaw", "OpenClaw", join(h, ".openclaw", "logs")),
    ):
        rules.append(
            Rule(
                ident + "_logs",
                title + " 日志",
                "运行时留下的旧诊断日志。",
                AI,
                dirs(path, patterns=LOGS),
                "review",
                7,
            )
        )
    rules += [
        Rule(
            "automation",
            "浏览器自动化缓存",
            "Playwright 和 Puppeteer 遗留临时配置中的网页缓存。",
            AI,
            web_cache(
                *(
                    join(p.temp, name, "Default")
                    for name in ("playwright_chromiumdev_profile-*", "puppeteer_dev_chrome_profile-*")
                )
            ),
            "review",
            3,
        ),
        # These counters never keep File objects and cannot be turned into cleanup selections.
        Rule(
            "codex_history",
            "Codex 会话和归档",
            "用于恢复任务的会话记录与历史。",
            AI,
            dirs(join(cx, "sessions"), join(cx, "archived_sessions"))
            + dirs(cx, patterns=("history.jsonl",), recursive=False),
            "protected",
            0,
        ),
        Rule(
            "codex_outputs",
            "Codex 生成作品",
            "生成的图片、可视化项目与导出作品。",
            AI,
            dirs(join(cx, "generated_images"), join(cx, "visualizations")),
            "protected",
            0,
        ),
        Rule(
            "codex_work",
            "Codex 工作副本",
            "独立工作树中的代码和未提交改动。",
            AI,
            dirs(join(cx, "worktrees")),
            "protected",
            0,
        ),
        Rule(
            "claude_history",
            "Claude Code 项目历史",
            "会话、文件快照和任务资料。",
            AI,
            dirs(join(cl, "projects"), join(cl, "file-history"), join(cl, "backups"), join(cl, "sessions")),
            "protected",
            0,
        ),
        Rule(
            "gemini_history",
            "Gemini CLI 会话",
            "临时目录可能包含对话和检查点，保留整个目录。",
            AI,
            dirs(join(gem, "tmp"), join(gem, "history")),
            "protected",
            0,
        ),
        Rule(
            "antigravity_history",
            "Antigravity 工作数据",
            "保留计划、对话与生成的作品。",
            AI,
            dirs(join(ag, "brain"), join(ag, "conversations")),
            "protected",
            0,
        ),
        Rule(
            "ide_history",
            "Cline 与 Roo Code",
            "保留 VS Code 扩展的任务记录和工作数据。",
            AI,
            dirs(
                *(
                    join(ro, "Code", "User", "globalStorage", ext, "tasks")
                    for ext in ("saoudrizwan.claude-dev", "rooveterinaryinc.roo-cline")
                )
            ),
            "protected",
            0,
        ),
        Rule(
            "local_models",
            "本地模型",
            "Ollama、LM Studio 和 Hugging Face 默认目录中的模型数据。",
            AI,
            dirs(
                join(h, ".ollama", "models"),
                join(h, ".lmstudio", "models"),
                join(h, ".cache", "lm-studio", "models"),
                join(h, ".cache", "huggingface", "hub"),
            ),
            "protected",
            0,
        ),
    ]
    return rules


def dev_rules(p: Locations) -> list[Rule]:
    lo, ro, h = p.local, p.roaming, p.home
    npm = (join(lo, "npm-cache"), join(ro, "npm-cache"), join(h, ".npm"))
    return [
        Rule(
            "npm",
            "npm 下载缓存",
            "包内容与索引，后续安装可能需要重新下载。",
            DEV,
            dirs(*(join(n, "_cacache") for n in npm)),
            "review",
            7,
        ),
        Rule(
            "npx",
            "npx 临时工具",
            "临时安装的命令行工具。离线使用或仍在运行时请保留。",
            DEV,
            dirs(*(join(n, "_npx") for n in npm)),
            "review",
            30,
        ),
        Rule(
            "npm_logs",
            "npm 安装日志",
            "安装依赖时留下的旧日志。",
            DEV,
            dirs(*(join(n, "_logs") for n in npm), patterns=LOGS),
            "review",
            7,
        ),
        Rule(
            "pip",
            "pip 下载缓存",
            "Python 包的 HTTP 响应和已构建的 wheel。",
            DEV,
            dirs(*(join(lo, "pip", "Cache", sub) for sub in ("http", "http-v2", "wheels"))),
            "review",
            7,
        ),
        Rule(
            "nuget",
            "NuGet HTTP 缓存",
            "仅检查下载缓存，保留全局包目录。",
            DEV,
            dirs(join(lo, "NuGet", "v3-cache"), join(lo, "NuGet", "Cache")),
            "review",
            7,
        ),
        Rule(
            "go", "Go 构建缓存", "下次编译时可能需要重新构建。", DEV, dirs(join(lo, "go-build")), "review", 7
        ),
        Rule(
            "cargo",
            "Cargo 下载包",
            "只匹配注册表缓存中的 .crate 压缩包。",
            DEV,
            dirs(join(h, ".cargo", "registry", "cache"), patterns=("*.crate",)),
            "review",
            7,
        ),
        Rule(
            "code",
            "VS Code 缓存",
            "脚本、图形和编译缓存，保留项目与扩展。",
            DEV,
            web_cache(join(ro, "Code"), join(ro, "Code - Insiders"), extra=("CachedData",)),
        ),
        Rule(
            "code_logs",
            "VS Code 日志",
            "旧版运行和扩展诊断日志。",
            DEV,
            dirs(join(ro, "Code", "logs"), join(ro, "Code - Insiders", "logs"), patterns=LOGS),
            "review",
            7,
        ),
    ]


def regular_rules(p: Locations) -> list[Rule]:
    lo, ro, win = p.local, p.roaming, p.windows
    profiles = [
        join(lo, vendor, "User Data", "*")
        for vendor in (
            join("Microsoft", "Edge"),
            join("Google", "Chrome"),
            join("BraveSoftware", "Brave-Browser"),
            join("360Chrome", "Chrome"),
            join("Tencent", "QQBrowser"),
            "Vivaldi",
        )
    ]
    return [
        Rule(
            "browser",
            "浏览器缓存",
            "Edge、Chrome、Firefox、Brave 等浏览器的网页与渲染缓存。",
            APP,
            web_cache(*profiles) + dirs(join(lo, "Mozilla", "Firefox", "Profiles", "*", "cache2")),
        ),
        Rule(
            "apps",
            "常用应用缓存",
            "Discord、Teams、Slack 等应用的网页与图形缓存。",
            APP,
            web_cache(join(ro, "discord"), join(ro, "Microsoft", "Teams"), join(ro, "Slack")),
        ),
        Rule(
            "media",
            "影音应用缓存",
            "网易云音乐、剪映和钉钉等应用，可能包含离线媒体。",
            APP,
            dirs(
                join(lo, "Netease", "CloudMusic", "Cache"),
                join(lo, "BaiduYunGuanjia", "cache"),
                join(lo, "JianyingPro", "User Data", "Cache"),
                join(lo, "DingTalk", "media_cache"),
            ),
            "review",
            7,
        ),
        Rule(
            "gpu",
            "图形着色器缓存",
            "DirectX、NVIDIA、AMD 缓存，首次启动游戏时可能重新编译。",
            APP,
            dirs(
                join(lo, "D3DSCache"),
                join(lo, "NVIDIA", "DXCache"),
                join(lo, "NVIDIA", "GLCache"),
                join(lo, "AMD", "DxCache"),
                join(lo, "AMD", "DxcCache"),
            ),
            "suggested",
            3,
        ),
        Rule(
            "thumbs",
            "缩略图与图标缓存",
            "资源管理器会按需重建。",
            SYS,
            dirs(
                join(lo, "Microsoft", "Windows", "Explorer"),
                patterns=("thumbcache_*.db", "iconcache_*.db"),
                recursive=False,
            ),
        ),
        Rule(
            "temp",
            "用户临时文件",
            "可能有软件仍在使用。跳过常见文档、图片和项目目录。",
            SYS,
            dirs(p.temp, join(lo, "Temp")),
            "review",
            3,
            mode="temp",
        ),
        Rule(
            "sys_temp",
            "系统临时文件",
            "Windows 临时目录中的旧文件。",
            SYS,
            dirs(join(win, "Temp")),
            "review",
            7,
            True,
            "temp",
        ),
        Rule(
            "wer",
            "Windows 错误报告",
            "系统与应用的历史错误报告。",
            SYS,
            dirs(join(lo, "Microsoft", "Windows", "WER"), join(p.program, "Microsoft", "Windows", "WER")),
            "review",
            7,
        ),
        Rule(
            "dump",
            "应用崩溃转储",
            "用户目录中用于调试的 .dmp 文件。",
            SYS,
            dirs(join(lo, "CrashDumps"), patterns=("*.dmp",)),
            "review",
            7,
        ),
        Rule(
            "sys_dump",
            "系统崩溃转储",
            "蓝屏与内核诊断数据，故障排查期间请保留。",
            SYS,
            dirs(join(win, "Minidump"), join(win, "LiveKernelReports"), patterns=("*.dmp",))
            + dirs(win, patterns=("memory.dmp", "kernel.dmp"), recursive=False),
            "review",
            14,
            True,
        ),
        Rule(
            "windows_logs",
            "Windows 归档日志",
            "只匹配旧的日志和压缩归档。",
            SYS,
            dirs(
                *(join(win, "Logs", n) for n in ("CBS", "DISM", "WindowsUpdate")),
                patterns=LOGS + ("cbspersist*.cab", "*.etl"),
            ),
            "review",
            14,
            True,
        ),
        Rule(
            "update",
            "Windows 更新下载",
            "可能仍用于待安装更新。请先完成更新并重启。",
            SYS,
            dirs(join(win, "SoftwareDistribution", "Download")),
            "review",
            30,
            True,
        ),
        Rule(
            "prefetch",
            "预读取记录",
            "删除后可能降低程序首次启动速度。",
            SYS,
            dirs(join(win, "Prefetch"), patterns=("*.pf",), recursive=False),
            "review",
            30,
            True,
        ),
        Rule(
            "recent",
            "最近访问快捷方式",
            "只匹配旧的快捷方式，保留固定项目和跳转列表。",
            SYS,
            dirs(join(ro, "Microsoft", "Windows", "Recent"), patterns=("*.lnk",), recursive=False),
            "review",
            30,
        ),
    ]


def rules_for(kind: str, locations: Locations | None = None, tool: str = "") -> list[Rule]:
    p = locations or Locations.system()
    if tool:
        if kind != "ai" or not isinstance(tool, str) or tool not in AI_TOOLS:
            raise ValueError("未知工具")
        return [r for r in ai_rules(p) if r.tool == tool]
    if kind == "all":
        return regular_rules(p) + ai_rules(p) + dev_rules(p)
    if kind == "ai":
        return ai_rules(p)
    if kind == "dev":
        return dev_rules(p)
    raise ValueError("未知扫描类型")
