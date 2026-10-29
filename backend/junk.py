"""垃圾文件的定义与扫描。

设计原则：
1. 只统计白名单目录 / 匹配规则内的文件，绝不递归删除整块磁盘；
2. 不跟随符号链接、不进入挂载点；
3. 扫描与清理使用同一套规则，保证“看到多少就能清多少”；
4. 占用中的文件自动跳过。
"""
from __future__ import annotations

import glob
import os
import time

# ---------------------------------------------------------------------------
# 工具
# ---------------------------------------------------------------------------

SKIP_FILE_NAMES = {
    "desktop.ini",
    "thumbs.db",
}


def expand(path: str) -> str:
    return os.path.expandvars(os.path.expanduser(path))


def _is_reparse(entry: os.DirEntry) -> bool:
    try:
        return bool(entry.stat(follow_symlinks=False).st_file_attributes & 0x400)
    except (OSError, AttributeError):
        return False


def walk_files(root: str, min_age: float = 0, exclude_names: set[str] | None = None):
    """遍历目录下的普通文件，产出 (path, size)。

    min_age: 仅返回修改时间早于 N 秒的文件，避免误删正在使用的临时文件。
    """
    if not root or not os.path.isdir(root):
        return
    now = time.time()
    stack = [root]
    while stack:
        current = stack.pop()
        try:
            with os.scandir(current) as it:
                for entry in it:
                    try:
                        if entry.is_symlink():
                            continue
                        if entry.is_dir(follow_symlinks=False):
                            if _is_reparse(entry):
                                continue
                            stack.append(entry.path)
                        elif entry.is_file(follow_symlinks=False):
                            if exclude_names and entry.name.lower() in exclude_names:
                                continue
                            st = entry.stat(follow_symlinks=False)
                            if min_age and now - st.st_mtime < min_age:
                                continue
                            yield entry.path, st.st_size
                    except OSError:
                        continue
        except OSError:
            continue


def iter_glob(pattern: str):
    for path in glob.iglob(pattern, recursive=True):
        if os.path.isfile(path) and not os.path.islink(path):
            try:
                yield path, os.path.getsize(path)
            except OSError:
                continue


# ---------------------------------------------------------------------------
# 分类定义
# ---------------------------------------------------------------------------

LOCAL = expand("%LOCALAPPDATA%")
APPDATA = expand("%APPDATA%")
WINDIR = expand("%SystemRoot%") or r"C:\Windows"
TEMP = expand("%TEMP%") or os.path.join(LOCAL, "Temp")
PROGRAMDATA = expand("%ProgramData%") or r"C:\ProgramData"
PROGRAM_FILES = expand("%ProgramFiles%") or r"C:\Program Files"
PROGRAM_FILES_X86 = expand("%ProgramFiles(x86)%") or r"C:\Program Files (x86)"

BROWSER_CACHE_DIRS = [
    os.path.join(LOCAL, "Microsoft", "Edge", "User Data", "*", "Cache"),
    os.path.join(LOCAL, "Microsoft", "Edge", "User Data", "*", "Code Cache"),
    os.path.join(LOCAL, "Microsoft", "Edge", "User Data", "*", "GPUCache"),
    os.path.join(LOCAL, "Microsoft", "Edge", "User Data", "*", "DawnCache"),
    os.path.join(LOCAL, "Google", "Chrome", "User Data", "*", "Cache"),
    os.path.join(LOCAL, "Google", "Chrome", "User Data", "*", "Code Cache"),
    os.path.join(LOCAL, "Google", "Chrome", "User Data", "*", "GPUCache"),
    os.path.join(LOCAL, "Google", "Chrome", "User Data", "*", "DawnCache"),
    os.path.join(LOCAL, "BraveSoftware", "Brave-Browser", "User Data", "*", "Cache"),
    os.path.join(LOCAL, "BraveSoftware", "Brave-Browser", "User Data", "*", "Code Cache"),
    os.path.join(APPDATA, "Mozilla", "Firefox", "Profiles", "*", "cache2"),
    os.path.join(LOCAL, "360Chrome", "Chrome", "User Data", "*", "Cache"),
    os.path.join(LOCAL, "Tencent", "QQBrowser", "User Data", "*", "Cache"),
]

APP_CACHE_DIRS = [
    os.path.join(APPDATA, "discord", "Cache"),
    os.path.join(APPDATA, "discord", "Code Cache"),
    os.path.join(APPDATA, "Microsoft", "Teams", "Cache"),
    os.path.join(APPDATA, "Microsoft", "Teams", "Code Cache"),
    os.path.join(APPDATA, "Slack", "Cache"),
    os.path.join(APPDATA, "Code", "Cache"),
    os.path.join(APPDATA, "Code", "CachedData"),
    os.path.join(LOCAL, "Netease", "CloudMusic", "Cache"),
    os.path.join(LOCAL, "BaiduYunGuanjia", "cache"),
    os.path.join(LOCAL, "JianyingPro", "User Data", "Cache"),
    os.path.join(LOCAL, "DingTalk", "media_cache"),
    os.path.join(PROGRAM_FILES_X86, "Steam", "appcache"),
    os.path.join(PROGRAM_FILES_X86, "Steam", "steamapps", "shadercache"),
]

CATEGORIES: list[dict] = [
    {
        "id": "temp_user",
        "name": "临时文件",
        "desc": "软件运行时产生的临时数据，可以放心删除",
        "group": "系统垃圾",
        "risk": "safe",
        "admin": False,
        "kind": "tree",
        "roots": [TEMP],
        "min_age": 3600,
    },
    {
        "id": "temp_system",
        "name": "系统临时文件",
        "desc": "Windows 临时目录中的残留数据",
        "group": "系统垃圾",
        "risk": "safe",
        "admin": True,
        "kind": "tree",
        "roots": [os.path.join(WINDIR, "Temp")],
        "min_age": 3600,
    },
    {
        "id": "browser_cache",
        "name": "浏览器缓存",
        "desc": "Edge / Chrome / Firefox 等网页缓存，删除后首次打开网页稍慢",
        "group": "应用缓存",
        "risk": "safe",
        "admin": False,
        "kind": "globs",
        "patterns": [os.path.join(p, "**", "*") for p in BROWSER_CACHE_DIRS],
    },
    {
        "id": "app_cache",
        "name": "常用软件缓存",
        "desc": "微信 / QQ / 音乐 / 视频剪辑等软件的缓存文件",
        "group": "应用缓存",
        "risk": "safe",
        "admin": False,
        "kind": "tree",
        "roots": APP_CACHE_DIRS,
    },
    {
        "id": "thumbnails",
        "name": "缩略图缓存",
        "desc": "资源管理器的图片缩略图数据库，会重新生成",
        "group": "系统垃圾",
        "risk": "safe",
        "admin": False,
        "kind": "globs",
        "patterns": [
            os.path.join(LOCAL, "Microsoft", "Windows", "Explorer", "thumbcache_*.db"),
            os.path.join(LOCAL, "Microsoft", "Windows", "Explorer", "iconcache_*.db"),
        ],
    },
    {
        "id": "gpu_cache",
        "name": "显卡着色器缓存",
        "desc": "NVIDIA / AMD 的着色器缓存，删除后游戏首次加载稍慢",
        "group": "应用缓存",
        "risk": "safe",
        "admin": False,
        "kind": "tree",
        "roots": [
            os.path.join(LOCAL, "D3DSCache"),
            os.path.join(LOCAL, "NVIDIA", "DXCache"),
            os.path.join(LOCAL, "NVIDIA", "GLCache"),
            os.path.join(LOCAL, "AMD", "DxCache"),
            os.path.join(LOCAL, "AMD", "DxcCache"),
        ],
    },
    {
        "id": "wer",
        "name": "错误报告存档",
        "desc": "系统与应用崩溃时生成的报告文件",
        "group": "系统垃圾",
        "risk": "safe",
        "admin": False,
        "kind": "tree",
        "roots": [
            os.path.join(LOCAL, "Microsoft", "Windows", "WER"),
            os.path.join(PROGRAMDATA, "Microsoft", "Windows", "WER"),
        ],
    },
    {
        "id": "crash_dump",
        "name": "崩溃转储文件",
        "desc": "程序异常退出时生成的转储文件，通常体积很大",
        "group": "系统垃圾",
        "risk": "safe",
        "admin": True,
        "kind": "tree",
        "roots": [
            os.path.join(LOCAL, "CrashDumps"),
            os.path.join(WINDIR, "Minidump"),
            os.path.join(WINDIR, "LiveKernelReports"),
        ],
        "extra_files": [os.path.join(WINDIR, "MEMORY.DMP"), os.path.join(WINDIR, "kernel.dmp")],
    },
    {
        "id": "windows_logs",
        "name": "系统日志文件",
        "desc": "Windows 与安装程序留下的日志，不影响系统运行",
        "group": "系统垃圾",
        "risk": "safe",
        "admin": True,
        "kind": "tree",
        "roots": [
            os.path.join(WINDIR, "Logs", "CBS"),
            os.path.join(WINDIR, "Logs", "DISM"),
            os.path.join(WINDIR, "Logs", "WindowsUpdate"),
            os.path.join(WINDIR, "Panther", "UnattendGC"),
        ],
        "min_age": 86400,
    },
    {
        "id": "update_cache",
        "name": "Windows 更新缓存",
        "desc": "已安装更新的安装包残留，可安全清理",
        "group": "系统垃圾",
        "risk": "low",
        "admin": True,
        "kind": "tree",
        "roots": [
            os.path.join(WINDIR, "SoftwareDistribution", "Download"),
        ],
    },
    {
        "id": "prefetch",
        "name": "预读取文件",
        "desc": "系统启动预读缓存，删除后开机与首次启动软件稍慢",
        "group": "系统垃圾",
        "risk": "low",
        "admin": True,
        "kind": "tree",
        "roots": [os.path.join(WINDIR, "Prefetch")],
    },
    {
        "id": "recent",
        "name": "最近使用记录",
        "desc": "资源管理器的最近访问与跳转列表记录",
        "group": "系统垃圾",
        "risk": "safe",
        "admin": False,
        "kind": "tree",
        "roots": [
            os.path.join(APPDATA, "Microsoft", "Windows", "Recent"),
        ],
        "extra_globs": [
            os.path.join(APPDATA, "Microsoft", "Windows", "Recent", "AutomaticDestinations", "*"),
            os.path.join(APPDATA, "Microsoft", "Windows", "Recent", "CustomDestinations", "*"),
        ],
    },
    {
        "id": "recycle_bin",
        "name": "回收站",
        "desc": "已删除但仍占用磁盘空间的文件",
        "group": "系统垃圾",
        "risk": "caution",
        "admin": False,
        "kind": "recycle",
    },
]

CATEGORY_MAP = {c["id"]: c for c in CATEGORIES}


# ---------------------------------------------------------------------------
# 扫描
# ---------------------------------------------------------------------------

def _collect(cat: dict, on_tick=None):
    """产出 (path, size) 迭代器。"""
    kind = cat.get("kind")
    if kind == "globs":
        seen = set()
        for pattern in cat.get("patterns", []):
            for path, size in iter_glob(pattern):
                low = path.lower()
                if low in seen:
                    continue
                seen.add(low)
                yield path, size
    elif kind == "tree":
        seen = set()
        for root in cat.get("roots", []):
            for path, size in walk_files(root, cat.get("min_age", 0), SKIP_FILE_NAMES):
                low = path.lower()
                if low in seen:
                    continue
                seen.add(low)
                yield path, size
        for path in cat.get("extra_files", []):
            try:
                if os.path.isfile(path):
                    yield path, os.path.getsize(path)
            except OSError:
                pass
        for pattern in cat.get("extra_globs", []):
            for path, size in iter_glob(pattern):
                yield path, size
    # recycle 由 cleaner 单独处理


def scan_category(cat: dict) -> dict:
    if cat.get("kind") == "recycle":
        from backend import system

        size = system.recycle_bin_size()
        return {
            "id": cat["id"],
            "size": size,
            "files": 0,
            "accessible": True,
        }

    total = 0
    count = 0
    for _path, size in _collect(cat):
        total += size
        count += 1
    return {
        "id": cat["id"],
        "size": total,
        "files": count,
        "accessible": True,
    }


def public_categories() -> list[dict]:
    out = []
    for c in CATEGORIES:
        out.append(
            {
                "id": c["id"],
                "name": c["name"],
                "desc": c["desc"],
                "group": c["group"],
                "risk": c["risk"],
                "admin": c["admin"],
            }
        )
    return out