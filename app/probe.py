"""代理端口探测：通不通、支持什么协议、出口 IP 是什么。

支持自定义代理地址（本机 127.0.0.1 或局域网 192.168.x.x）。
"""
from __future__ import annotations

import socket
import ssl
from dataclasses import dataclass

DEFAULT_PROBE_HOST = "www.gstatic.com"
DEFAULT_PROBE_PORT = 443


@dataclass
class ProbeResult:
    ok: bool
    detail: str
    latency_ms: int = 0

    def __bool__(self) -> bool:  # 方便 if result:
        return self.ok


def _clean_host(host: str | None) -> str:
    h = (host or "127.0.0.1").strip()
    if h.startswith("[") and h.endswith("]"):
        h = h[1:-1]
    return h or "127.0.0.1"


def tcp_open(host: str = "127.0.0.1", port: int = 10808, timeout: float = 1.5) -> bool:
    s = socket.socket()
    s.settimeout(timeout)
    try:
        s.connect((_clean_host(host), int(port)))
        return True
    except OSError:
        return False
    finally:
        s.close()


def _http_connect(host: str, port: int, target: str, dport: int = 443, timeout: float = 6.0) -> bool:
    s = socket.socket()
    s.settimeout(timeout)
    try:
        s.connect((_clean_host(host), int(port)))
        req = (
            f"CONNECT {target}:{dport} HTTP/1.1\r\n"
            f"Host: {target}:{dport}\r\n"
            "Proxy-Connection: keep-alive\r\n\r\n"
        )
        s.sendall(req.encode())
        data = s.recv(128)
        return b"200" in data.split(b"\r\n", 1)[0]
    except OSError:
        return False
    finally:
        s.close()


def _socks5_connect(host: str, port: int, target: str, dport: int = 443, timeout: float = 6.0) -> bool:
    s = socket.socket()
    s.settimeout(timeout)
    try:
        s.connect((_clean_host(host), int(port)))
        s.sendall(b"\x05\x01\x00")
        if s.recv(2) != b"\x05\x00":
            return False
        name = target.encode()
        s.sendall(b"\x05\x01\x00\x03" + bytes([len(name)]) + name + dport.to_bytes(2, "big"))
        resp = s.recv(10)
        return len(resp) >= 2 and resp[1] == 0x00
    except OSError:
        return False
    finally:
        s.close()


def check(port: int, scheme: str = "http", host: str = "127.0.0.1") -> ProbeResult:
    """完整检测：TCP 可达 + 代理握手成功。"""
    import time

    t0 = time.perf_counter()
    addr = f"{_clean_host(host)}:{int(port)}"
    if not tcp_open(host=host, port=port):
        return ProbeResult(False, f"{addr} 无法连接（代理没启动，或没开“允许局域网连接”）")
    ms = int((time.perf_counter() - t0) * 1000)

    if scheme == "socks5":
        if _socks5_connect(host, port, DEFAULT_PROBE_HOST, DEFAULT_PROBE_PORT):
            return ProbeResult(True, f"SOCKS5 可用 · {ms} ms", ms)
        if _http_connect(host, port, DEFAULT_PROBE_HOST, DEFAULT_PROBE_PORT):
            return ProbeResult(True, f"{addr} 是 HTTP 代理，不是 SOCKS5（可改用 http）· {ms} ms", ms)
        return ProbeResult(False, "端口开了但代理握手失败", ms)

    if _http_connect(host, port, DEFAULT_PROBE_HOST, DEFAULT_PROBE_PORT):
        return ProbeResult(True, f"HTTP 代理可用 · {ms} ms", ms)
    if _socks5_connect(host, port, DEFAULT_PROBE_HOST, DEFAULT_PROBE_PORT):
        return ProbeResult(True, f"{addr} 是 SOCKS5（建议把协议改成 socks5）· {ms} ms", ms)
    return ProbeResult(False, f"{addr} 能连上但 CONNECT 失败（节点未连接？）", ms)


def egress_ip(port: int, scheme: str = "http", host: str = "127.0.0.1", timeout: float = 8.0) -> str:
    """通过指定代理查出口 IP，用于确认"这个端口到底走哪条线路"。"""
    target = "api.ipify.org"
    if scheme == "socks5":
        try:
            s = socket.socket()
            s.settimeout(timeout)
            s.connect((_clean_host(host), int(port)))
            s.sendall(b"\x05\x01\x00")
            if s.recv(2) != b"\x05\x00":
                return ""
            name = target.encode()
            s.sendall(b"\x05\x01\x00\x03" + bytes([len(name)]) + name + (80).to_bytes(2, "big"))
            if s.recv(10)[1] != 0:
                return ""
            s.sendall(f"GET / HTTP/1.1\r\nHost: {target}\r\nConnection: close\r\n\r\n".encode())
            body = s.recv(4096).decode("utf-8", "ignore")
            s.close()
            return body.rsplit("\r\n\r\n", 1)[-1].strip()
        except OSError:
            return ""

    try:
        s = socket.socket()
        s.settimeout(timeout)
        s.connect((_clean_host(host), int(port)))
        s.sendall(
            f"GET http://{target}/ HTTP/1.1\r\nHost: {target}\r\n"
            "User-Agent: proxy-software/1.0\r\nConnection: close\r\n\r\n".encode()
        )
        chunks = []
        while True:
            b = s.recv(4096)
            if not b:
                break
            chunks.append(b)
        raw = b"".join(chunks).decode("utf-8", "ignore")
        return raw.rsplit("\r\n\r\n", 1)[-1].strip()
    except OSError:
        return ""


def tls_via_proxy(port: int, host: str = "127.0.0.1", target: str = "www.google.com",
                  timeout: float = 8.0) -> bool:
    """走代理建立真正的 TLS，验证不是"假通"。"""
    s = socket.socket()
    s.settimeout(timeout)
    try:
        s.connect((_clean_host(host), int(port)))
        s.sendall(
            f"CONNECT {target}:443 HTTP/1.1\r\nHost: {target}:443\r\n\r\n".encode()
        )
        if b"200" not in s.recv(128).split(b"\r\n", 1)[0]:
            return False
        ctx = ssl._create_unverified_context()  # noqa: SLF001
        tls = ctx.wrap_socket(s, server_hostname=target)
        tls.close()
        return True
    except OSError:
        return False
    finally:
        try:
            s.close()
        except OSError:
            pass