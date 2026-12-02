"""启动器：给单个软件注入代理环境 / 参数，并管理它的生命周期。"""
from __future__ import annotations

import os
import shlex
import subprocess
import time
import winreg
from dataclasses import dataclass
from pathlib import Path

from .config import AppEntry, Settings
from .winproc import CREATE_NO_WINDOW, find_pids, kill_image, kill_pids

PROXY_ENV_KEYS = (
    "HTTP_PROXY", "HTTPS_PROXY", "ALL_PROXY", "NO_PROXY",
    "http_proxy", "https_proxy", "all_proxy", "no_proxy",
    "FTP_PROXY", "ftp_proxy", "RSYNC_PROXY", "GIT_PROXY_COMMAND",
)

# 这些变量会让 Electron 程序"以为自己是 Node"，直接退出、不开窗口。
# 典型来源：从 VS Code / 其它 Electron 应用的终端里启动本程序时会继承到。
HOSTILE_ENV_KEYS = (
    "ELECTRON_RUN_AS_NODE",
    "ELECTRON_NO_ASAR",
    "ELECTRON_ENABLE_LOGGING",
    "ELECTRON_NO_ATTACH_CONSOLE",
    "ELECTRON_OVERRIDE_DIST_PATH",
    "NODE_OPTIONS",
)

BYPASS = "localhost;127.0.0.1;::1;<local>;*.local"


@dataclass
class LaunchResult:
    ok: bool
    message: str
    pid: int | None = None


# --------------------------------------------------------------------------
# 环境变量
# --------------------------------------------------------------------------
def _split_args(raw: str) -> list[str]:
    """按 Windows 命令行规则拆分参数（CommandLineToArgvW，能正确处理带空格的引号）。"""
    if not raw or not raw.strip():
        return []
    try:
        import ctypes

        argc = ctypes.c_int(0)
        shell32 = ctypes.WinDLL("shell32", use_last_error=True)
        shell32.CommandLineToArgvW.restype = ctypes.POINTER(ctypes.c_wchar_p)
        shell32.CommandLineToArgvW.argtypes = [ctypes.c_wchar_p, ctypes.POINTER(ctypes.c_int)]
        argv = shell32.CommandLineToArgvW(raw, ctypes.byref(argc))
        if not argv:
            return shlex.split(raw, posix=False)
        try:
            return [argv[i] for i in range(argc.value)]
        finally:
            ctypes.WinDLL("kernel32").LocalFree(argv)
    except Exception:  # noqa: BLE001
        return shlex.split(raw, posix=False)


def proxy_url(entry: AppEntry) -> str:
    return f"{entry.scheme}://{entry.addr}"


def build_env(entry: AppEntry, settings: Settings, base: dict[str, str] | None = None) -> dict[str, str]:
    env = dict(os.environ if base is None else base)
    # 先清掉可能从父进程继承来的代理，避免串味
    for key in PROXY_ENV_KEYS:
        env.pop(key, None)
    # 再清掉会让 Electron 程序变成 Node 模式的变量，否则目标程序会静默退出
    for key in HOSTILE_ENV_KEYS:
        env.pop(key, None)

    url = proxy_url(entry)
    no_proxy = (entry.no_proxy or settings.no_proxy or "").strip()

    if entry.proxy_env:
        if entry.scheme == "socks5":
            env["ALL_PROXY"] = url
            env["all_proxy"] = url
            # 部分程序只认 HTTP(S)_PROXY，给一个 socks 形式让它自己判断
            env["HTTP_PROXY"] = url
            env["HTTPS_PROXY"] = url
            env["http_proxy"] = url
            env["https_proxy"] = url
        else:
            env["HTTP_PROXY"] = url
            env["HTTPS_PROXY"] = url
            env["ALL_PROXY"] = url
            env["http_proxy"] = url
            env["https_proxy"] = url
            env["all_proxy"] = url
        if no_proxy:
            env["NO_PROXY"] = no_proxy
            env["no_proxy"] = no_proxy

    # 用户自定义变量，支持占位符
    fmt = {"PORT": str(entry.port), "HOST": entry.host, "SCHEME": entry.scheme, "URL": url, "ADDR": entry.addr}
    for k, v in (entry.env_extra or {}).items():
        if not k:
            continue
        try:
            env[str(k)] = str(v).format(**fmt)
        except (KeyError, IndexError, ValueError):
            env[str(k)] = str(v)
    return env


def build_args(entry: AppEntry) -> list[str]:
    args: list[str] = []
    if entry.chromium_args:
        args.append(f"--proxy-server={proxy_url(entry)}")
        args.append(f"--proxy-bypass-list={BYPASS}")
    args.extend(_split_args(entry.extra_args))
    return args


# --------------------------------------------------------------------------
# 启动 / 停止
# --------------------------------------------------------------------------
def _workdir(entry: AppEntry) -> str:
    if entry.workdir and Path(os.path.expandvars(entry.workdir)).is_dir():
        return os.path.expandvars(entry.workdir)
    exe = Path(entry.resolved_exe)
    return str(exe.parent) if exe.parent.exists() else os.getcwd()


def _write_cli_wrapper(entry: AppEntry, args: list[str]) -> Path:
    """给 .cmd / .bat 类工具生成一个带标题、保留窗口的包装脚本。"""
    cache = Path(os.environ.get("APPDATA", Path.home())) / "ProxySoftware" / "run"
    cache.mkdir(parents=True, exist_ok=True)
    safe = "".join(c if c.isalnum() else "_" for c in entry.name)[:24] or "app"
    path = cache / f"{safe}.bat"
    quoted = " ".join(f'"{a}"' if " " in a else a for a in args)
    lines = [
        "@echo off",
        "chcp 65001 >nul",
        f'title {entry.name}  [proxy {entry.scheme}://{entry.addr}]',
        f'cd /d "{_workdir(entry)}"',
        f'call "{entry.resolved_exe}" {quoted}'.rstrip(),
        "echo.",
        "echo [proxy-software] 进程已退出，按任意键关闭窗口。",
        "pause >nul",
    ]
    path.write_text("\r\n".join(lines) + "\r\n", encoding="utf-8")
    return path


def launch(entry: AppEntry, settings: Settings, auto_kill: bool | None = None) -> LaunchResult:
    exe = entry.resolved_exe
    if not exe:
        return LaunchResult(False, "还没有设置可执行文件路径")
    if not Path(exe).exists():
        return LaunchResult(False, f"找不到文件：{exe}")

    image = Path(exe).name
    killed_note = ""
    if auto_kill if auto_kill is not None else settings.kill_before_start:
        pids = find_pids(image)
        if pids:
            ok, msg = kill_pids(pids)
            if not ok:
                return LaunchResult(False, f"结束旧进程失败：{msg}")
            killed_note = f"（已结束 {len(pids)} 个旧进程）"
            time.sleep(0.8)

    env = build_env(entry, settings)
    args = build_args(entry)
    cwd = _workdir(entry)

    try:
        ext = Path(exe).suffix.lower()
        if ext in (".cmd", ".bat"):
            wrapper = _write_cli_wrapper(entry, args)
            proc = subprocess.Popen(
                ["cmd.exe", "/c", "start", "", "cmd.exe", "/k", str(wrapper)],
                cwd=cwd,
                env=env,
                creationflags=CREATE_NO_WINDOW,
            )
            return LaunchResult(True, f"已在终端窗口启动 {entry.name}{killed_note}", proc.pid)

        if ext == ".ps1":
            proc = subprocess.Popen(
                ["cmd.exe", "/c", "start", "", "powershell.exe", "-NoExit", "-File", exe, *args],
                cwd=cwd,
                env=env,
                creationflags=CREATE_NO_WINDOW,
            )
            return LaunchResult(True, f"已在 PowerShell 启动 {entry.name}{killed_note}", proc.pid)

        proc = subprocess.Popen(
            [exe, *args],
            cwd=cwd,
            env=env,
            close_fds=True,
            creationflags=0,
        )
        return LaunchResult(
            True,
            f"已启动 {entry.name} → {proxy_url(entry)} (pid {proc.pid}){killed_note}",
            proc.pid,
        )
    except Exception as exc:  # noqa: BLE001
        return LaunchResult(False, f"启动失败：{exc}")


def stop(entry: AppEntry) -> LaunchResult:
    image = Path(entry.resolved_exe).name
    if not image:
        return LaunchResult(False, "没有可执行文件，无法定位进程")
    ok, msg = kill_image(image)
    if ok:
        return LaunchResult(True, f"已停止 {entry.name}")
    return LaunchResult(False, f"停止 {entry.name} 失败：{msg}")


# --------------------------------------------------------------------------
# Windows 系统代理（可选，替代 TUN 的"温和全局"）
# --------------------------------------------------------------------------
_INET_KEY = r"Software\Microsoft\Windows\CurrentVersion\Internet Settings"


def set_system_proxy(server: str, bypass: str = "") -> None:
    with winreg.OpenKey(winreg.HKEY_CURRENT_USER, _INET_KEY, 0, winreg.KEY_SET_VALUE) as key:
        winreg.SetValueEx(key, "ProxyEnable", 0, winreg.REG_DWORD, 1)
        winreg.SetValueEx(key, "ProxyServer", 0, winreg.REG_SZ, server)
        if bypass:
            winreg.SetValueEx(key, "ProxyOverride", 0, winreg.REG_SZ, bypass)
    _notify()


def clear_system_proxy() -> None:
    with winreg.OpenKey(winreg.HKEY_CURRENT_USER, _INET_KEY, 0, winreg.KEY_SET_VALUE) as key:
        winreg.SetValueEx(key, "ProxyEnable", 0, winreg.REG_DWORD, 0)
    _notify()


def get_system_proxy() -> tuple[bool, str]:
    try:
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, _INET_KEY) as key:
            enabled, _ = winreg.QueryValueEx(key, "ProxyEnable")
            try:
                server, _ = winreg.QueryValueEx(key, "ProxyServer")
            except FileNotFoundError:
                server = ""
            return bool(enabled), str(server)
    except FileNotFoundError:
        return False, ""


def _notify() -> None:
    try:
        import ctypes

        wininet = ctypes.WinDLL("wininet")
        wininet.InternetSetOptionW(0, 39, 0, 0)  # SETTINGS_CHANGED
        wininet.InternetSetOptionW(0, 37, 0, 0)  # REFRESH
    except Exception:  # noqa: BLE001
        pass