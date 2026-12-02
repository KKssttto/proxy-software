"""配置模型与持久化。

配置存放在 %APPDATA%\\ProxySoftware\\config.json，与程序目录分离，
这样打包成 exe 或换目录都不会丢配置。
"""
from __future__ import annotations

import json
import os
import uuid
from dataclasses import asdict, dataclass, field
from pathlib import Path
from typing import Any

APP_NAME = "ProxySoftware"
APP_DIR = Path(os.environ.get("APPDATA") or Path.home()) / APP_NAME
CONFIG_PATH = APP_DIR / "config.json"
LOG_DIR = APP_DIR / "logs"

DEFAULT_NO_PROXY = (
    "localhost,127.0.0.1,::1,10.*,172.16.*,172.17.*,172.18.*,172.19.*,"
    "172.20.*,172.21.*,172.22.*,172.23.*,172.24.*,172.25.*,172.26.*,"
    "172.27.*,172.28.*,172.29.*,172.30.*,172.31.*,192.168.*,*.local,<local>"
)

KINDS = ("electron", "cli", "custom")
SCHEMES = ("http", "socks5")


@dataclass
class AppEntry:
    """一个"要让它走代理"的软件。"""

    id: str = field(default_factory=lambda: uuid.uuid4().hex[:10])
    name: str = "新建应用"
    exe: str = ""
    kind: str = "custom"           # electron / cli / custom
    host: str = "127.0.0.1"        # 代理服务器地址（本机或局域网机器）
    port: int = 10808              # 该软件走哪个端口
    scheme: str = "http"           # http / socks5
    enabled: bool = True           # 是否显示在列表里并可一键全部启动
    proxy_env: bool = True         # 注入 HTTP_PROXY / HTTPS_PROXY / ALL_PROXY
    chromium_args: bool = False    # 追加 --proxy-server（Electron / Chromium 系）
    extra_args: str = ""           # 额外的命令行参数
    workdir: str = ""              # 工作目录，空则用 exe 所在目录
    no_proxy: str = ""             # 留空则用全局 NO_PROXY
    env_extra: dict[str, str] = field(default_factory=dict)
    note: str = ""

    # ---------- 序列化 ----------
    def to_dict(self) -> dict[str, Any]:
        return asdict(self)

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> "AppEntry":
        known = {f for f in cls.__dataclass_fields__}
        clean = {k: v for k, v in data.items() if k in known}
        clean.setdefault("id", uuid.uuid4().hex[:10])
        if clean.get("scheme") not in SCHEMES:
            clean["scheme"] = "http"
        if clean.get("kind") not in KINDS:
            clean["kind"] = "custom"
        entry = cls(**clean)
        entry.host = (entry.host or "127.0.0.1").strip() or "127.0.0.1"
        entry.port = max(1, min(65535, int(entry.port or 10808)))
        if not isinstance(entry.env_extra, dict):
            entry.env_extra = {}
        return entry

    # ---------- 展示辅助 ----------
    @property
    def exists(self) -> bool:
        return bool(self.exe) and Path(os.path.expandvars(self.exe)).exists()

    @property
    def resolved_exe(self) -> str:
        return os.path.expandvars(self.exe or "")

    @property
    def exe_name(self) -> str:
        return Path(self.resolved_exe).name if self.exe else ""

    @property
    def addr(self) -> str:
        """host:port，IPv6 自动加方括号。"""
        host = (self.host or "127.0.0.1").strip()
        if ":" in host and not host.startswith("["):
            host = f"[{host}]"
        return f"{host}:{self.port}"

    @property
    def is_cli(self) -> bool:
        """命令行工具（.cmd/.bat/.ps1）在独立终端窗口里跑，进程名不可靠。"""
        return self.kind == "cli" or self.resolved_exe.lower().endswith((".cmd", ".bat", ".ps1"))


@dataclass
class Settings:
    default_host: str = "127.0.0.1"
    default_port: int = 10808
    default_scheme: str = "http"
    no_proxy: str = DEFAULT_NO_PROXY
    kill_before_start: bool = True     # 启动前结束同名旧进程（否则环境变量不生效）
    minimize_to_tray: bool = True
    close_to_tray: bool = True
    set_system_proxy: bool = False     # 启动时顺带把 Windows 系统代理指向默认端口
    poll_interval_ms: int = 2000
    theme: str = "dark"                # dark / light / system


@dataclass
class Config:
    version: int = 1
    settings: Settings = field(default_factory=Settings)
    apps: list[AppEntry] = field(default_factory=list)

    # ---------- 持久化 ----------
    @classmethod
    def load(cls) -> "Config":
        if not CONFIG_PATH.exists():
            cfg = cls()
            cfg.apps = _default_apps()
            cfg.save()
            return cfg
        try:
            raw = json.loads(CONFIG_PATH.read_text(encoding="utf-8"))
        except Exception:
            cfg = cls()
            cfg.apps = _default_apps()
            return cfg

        known = {f for f in Settings.__dataclass_fields__}
        settings = Settings(**{k: v for k, v in (raw.get("settings") or {}).items() if k in known})
        apps = [AppEntry.from_dict(a) for a in (raw.get("apps") or []) if isinstance(a, dict)]
        if not apps:
            apps = _default_apps()
        return cls(version=raw.get("version", 1), settings=settings, apps=apps)

    def save(self) -> None:
        APP_DIR.mkdir(parents=True, exist_ok=True)
        payload = {
            "version": self.version,
            "settings": asdict(self.settings),
            "apps": [a.to_dict() for a in self.apps],
        }
        tmp = CONFIG_PATH.with_suffix(".json.tmp")
        tmp.write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8")
        tmp.replace(CONFIG_PATH)

    # ---------- 查询 ----------
    def get(self, app_id: str) -> AppEntry | None:
        return next((a for a in self.apps if a.id == app_id), None)

    def add(self, entry: AppEntry) -> AppEntry:
        self.apps.append(entry)
        return entry

    def remove(self, app_id: str) -> None:
        self.apps = [a for a in self.apps if a.id != app_id]


def _default_apps() -> list[AppEntry]:
    """首次运行时根据 presets 自动生成条目（找不到的也保留，方便用户自己填路径）。"""
    from .presets import PRESETS, detect

    out: list[AppEntry] = []
    for preset in PRESETS:
        path = detect(preset)
        out.append(
            AppEntry(
                name=preset["name"],
                exe=path or preset["paths"][0],
                kind=preset["kind"],
                port=10808,
                scheme="http",
                chromium_args=preset["kind"] == "electron",
                enabled=bool(path),
                note=preset.get("note", ""),
            )
        )
    return out