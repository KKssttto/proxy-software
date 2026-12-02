"""Windows 进程枚举 / 查找 / 结束（纯 ctypes，无第三方依赖）。"""
from __future__ import annotations

import ctypes
import ctypes.wintypes as wt
import os
import subprocess
from pathlib import Path

CREATE_NO_WINDOW = 0x08000000
TH32CS_SNAPPROCESS = 0x00000002
INVALID_HANDLE_VALUE = ctypes.c_void_p(-1).value


class PROCESSENTRY32W(ctypes.Structure):
    _fields_ = [
        ("dwSize", wt.DWORD),
        ("cntUsage", wt.DWORD),
        ("th32ProcessID", wt.DWORD),
        ("th32DefaultHeapID", ctypes.c_void_p),
        ("th32ModuleID", wt.DWORD),
        ("cntThreads", wt.DWORD),
        ("th32ParentProcessID", wt.DWORD),
        ("pcPriClassBase", ctypes.c_long),
        ("dwFlags", wt.DWORD),
        ("szExeFile", ctypes.c_wchar * 260),
    ]


_k32 = ctypes.WinDLL("kernel32", use_last_error=True)
_k32.CreateToolhelp32Snapshot.restype = ctypes.c_void_p
_k32.CreateToolhelp32Snapshot.argtypes = [wt.DWORD, wt.DWORD]
_k32.Process32FirstW.restype = wt.BOOL
_k32.Process32FirstW.argtypes = [ctypes.c_void_p, ctypes.POINTER(PROCESSENTRY32W)]
_k32.Process32NextW.restype = wt.BOOL
_k32.Process32NextW.argtypes = [ctypes.c_void_p, ctypes.POINTER(PROCESSENTRY32W)]
_k32.CloseHandle.restype = wt.BOOL
_k32.CloseHandle.argtypes = [ctypes.c_void_p]
_k32.OpenProcess.restype = ctypes.c_void_p
_k32.OpenProcess.argtypes = [wt.DWORD, wt.BOOL, wt.DWORD]
_k32.QueryFullProcessImageNameW.restype = wt.BOOL
_k32.QueryFullProcessImageNameW.argtypes = [
    ctypes.c_void_p, wt.DWORD, wt.LPWSTR, ctypes.POINTER(wt.DWORD)
]

PROCESS_QUERY_LIMITED_INFORMATION = 0x1000


def snapshot() -> list[tuple[int, str, int]]:
    """返回 [(pid, exe_name, ppid), ...]"""
    snap = _k32.CreateToolhelp32Snapshot(TH32CS_SNAPPROCESS, 0)
    if not snap or snap == INVALID_HANDLE_VALUE:
        return []
    out: list[tuple[int, str, int]] = []
    try:
        entry = PROCESSENTRY32W()
        entry.dwSize = ctypes.sizeof(PROCESSENTRY32W)
        ok = _k32.Process32FirstW(snap, ctypes.byref(entry))
        while ok:
            out.append((int(entry.th32ProcessID), entry.szExeFile, int(entry.th32ParentProcessID)))
            ok = _k32.Process32NextW(snap, ctypes.byref(entry))
    finally:
        _k32.CloseHandle(snap)
    return out


def full_path(pid: int) -> str:
    h = _k32.OpenProcess(PROCESS_QUERY_LIMITED_INFORMATION, False, pid)
    if not h:
        return ""
    try:
        buf = ctypes.create_unicode_buffer(32768)
        size = wt.DWORD(len(buf))
        if _k32.QueryFullProcessImageNameW(h, 0, buf, ctypes.byref(size)):
            return buf.value
        return ""
    finally:
        _k32.CloseHandle(h)


def find_pids(image_name: str) -> list[int]:
    """按 exe 文件名（不带路径）查找进程 pid。"""
    if not image_name:
        return []
    target = Path(image_name).name.lower()
    return [pid for pid, name, _ in snapshot() if name.lower() == target]


def is_running(image_name: str) -> bool:
    return bool(find_pids(image_name))


def kill_pids(pids: list[int]) -> tuple[bool, str]:
    """用 taskkill 结束进程树（Electron 主进程会带一堆子进程）。"""
    ok = True
    msgs = []
    for pid in pids:
        try:
            cp = subprocess.run(
                ["taskkill", "/F", "/T", "/PID", str(pid)],
                capture_output=True,
                text=True,
                encoding="utf-8",
                errors="ignore",
                creationflags=CREATE_NO_WINDOW,
                timeout=15,
            )
            if cp.returncode != 0:
                ok = False
                msgs.append((cp.stdout or cp.stderr or "").strip())
        except Exception as exc:  # noqa: BLE001
            ok = False
            msgs.append(str(exc))
    return ok, " / ".join(m for m in msgs if m)


def kill_image(image_name: str) -> tuple[bool, str]:
    pids = find_pids(image_name)
    if not pids:
        return True, "没有运行中的进程"
    return kill_pids(pids)