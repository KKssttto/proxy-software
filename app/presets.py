"""内置常用软件的预设与路径自动探测。"""
from __future__ import annotations

import glob as _glob
import os
import shutil
from pathlib import Path

# 每条：name / kind / paths(按优先级，支持环境变量) / glob(可选) / note
PRESETS: list[dict] = [
    {
        "key": "antigravity",
        "name": "Antigravity",
        "kind": "electron",
        "paths": [
            r"%LOCALAPPDATA%\Programs\antigravity\Antigravity.exe",
            r"%ProgramFiles%\Antigravity\Antigravity.exe",
            r"%ProgramFiles(x86)%\Antigravity\Antigravity.exe",
        ],
        "note": "Google 系 IDE，环境变量即可生效",
    },
    {
        "key": "codex",
        "name": "Codex CLI",
        "kind": "cli",
        "paths": [
            r"%APPDATA%\npm\codex.cmd",
            r"%LOCALAPPDATA%\Programs\nodejs\codex.cmd",
            r"%USERPROFILE%\.local\bin\codex.exe",
        ],
        "which": ["codex"],
        "note": "OpenAI Codex 命令行",
    },
    {
        "key": "claude",
        "name": "Claude Code",
        "kind": "cli",
        "paths": [
            r"%APPDATA%\npm\claude.cmd",
            r"%USERPROFILE%\.local\bin\claude.exe",
        ],
        "which": ["claude"],
        "note": "Anthropic 官方 CLI",
    },
    {
        "key": "gemini",
        "name": "Gemini CLI",
        "kind": "cli",
        "paths": [r"%APPDATA%\npm\gemini.cmd"],
        "which": ["gemini"],
        "note": "",
    },
    {
        "key": "discord",
        "name": "Discord",
        "kind": "electron",
        "paths": [
            r"%LOCALAPPDATA%\Discord\app-*\Discord.exe",
            r"%LOCALAPPDATA%\Discord\Discord.exe",
            r"%LOCALAPPDATA%\Discord\Update.exe",
        ],
        "note": "Electron，建议开启 --proxy-server",
    },
    {
        "key": "cursor",
        "name": "Cursor",
        "kind": "electron",
        "paths": [r"%LOCALAPPDATA%\Programs\cursor\Cursor.exe"],
        "note": "基于 VS Code",
    },
    {
        "key": "vscode",
        "name": "VS Code",
        "kind": "electron",
        "paths": [
            r"%LOCALAPPDATA%\Programs\Microsoft VS Code\Code.exe",
            r"%ProgramFiles%\Microsoft VS Code\Code.exe",
        ],
        "note": "",
    },
    {
        "key": "chatgpt",
        "name": "ChatGPT 桌面版",
        "kind": "electron",
        "paths": [r"%LOCALAPPDATA%\Programs\ChatGPT\ChatGPT.exe"],
        "note": "",
    },
    {
        "key": "trae",
        "name": "Trae",
        "kind": "electron",
        "paths": [
            r"%LOCALAPPDATA%\Programs\Trae CN\Trae CN.exe",
            r"%LOCALAPPDATA%\Programs\Trae\Trae.exe",
            r"%PROGRAMFILES%\Trae CN\Trae CN.exe",
        ],
        "note": "",
    },
    {
        "key": "cherrystudio",
        "name": "Cherry Studio",
        "kind": "electron",
        "paths": [
            r"%LOCALAPPDATA%\Programs\CherryStudio\Cherry Studio.exe",
            r"%PROGRAMFILES%\Cherry Studio\Cherry Studio.exe",
        ],
        "note": "",
    },
]

PRESET_INDEX = {p["key"]: p for p in PRESETS}


def _expand(p: str) -> str:
    return os.path.expandvars(os.path.expanduser(p))


def detect(preset: dict) -> str:
    """返回第一个存在的路径；找不到返回空串。"""
    for raw in preset.get("paths", []):
        p = _expand(raw)
        if "*" in p or "?" in p:
            hits = sorted(_glob.glob(p))
            if hits:
                return hits[-1]
            continue
        if Path(p).exists():
            return p
    for cmd in preset.get("which", []):
        found = shutil.which(cmd)
        if found:
            return found
    return ""


def kind_of(path: str) -> str:
    low = path.lower()
    if low.endswith((".cmd", ".bat", ".ps1")) or low in ("codex", "claude", "gemini"):
        return "cli"
    return "electron" if low.endswith(".exe") else "custom"