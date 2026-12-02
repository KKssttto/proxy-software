"""Proxy Software 入口。

用法：
    python main.py
    pythonw main.py      （无控制台窗口）
"""
from __future__ import annotations

import ctypes
import os
import sys
import traceback
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

from PyQt6.QtCore import Qt  # noqa: E402
from PyQt6.QtGui import QFont  # noqa: E402
from PyQt6.QtNetwork import QLocalServer, QLocalSocket  # noqa: E402
from PyQt6.QtWidgets import QApplication, QMessageBox  # noqa: E402

from app.config import Config  # noqa: E402
from app.ui import theme as ui_theme  # noqa: E402
from app.ui.main_window import MainWindow  # noqa: E402

INSTANCE_KEY = "ProxySoftware-SingleInstance"


def _set_dpi_aware() -> None:
    try:
        ctypes.windll.shcore.SetProcessDpiAwareness(2)
    except Exception:  # noqa: BLE001
        try:
            ctypes.windll.user32.SetProcessDPIAware()
        except Exception:  # noqa: BLE001
            pass


def _excepthook(exc_type, exc, tb) -> None:
    text = "".join(traceback.format_exception(exc_type, exc, tb))
    log_dir = Path(os.environ.get("APPDATA", Path.home())) / "ProxySoftware" / "logs"
    log_dir.mkdir(parents=True, exist_ok=True)
    (log_dir / "error.log").write_text(text, encoding="utf-8")
    try:
        QMessageBox.critical(None, "Proxy Software 出错了", text[-1500:])
    except Exception:  # noqa: BLE001
        print(text, file=sys.stderr)


def _wake_existing() -> bool:
    """已有实例在运行就把它叫出来，返回 True。"""
    sock = QLocalSocket()
    sock.connectToServer(INSTANCE_KEY)
    if sock.waitForConnected(400):
        sock.write(b"activate")
        sock.flush()
        sock.waitForBytesWritten(400)
        sock.disconnectFromServer()
        return True
    return False


def _install_single_instance(app: QApplication, win: MainWindow) -> QLocalServer:
    QLocalServer.removeServer(INSTANCE_KEY)
    server = QLocalServer(app)

    def _on_new_connection() -> None:
        conn = server.nextPendingConnection()
        if conn is not None:
            conn.disconnectFromServer()
            conn.deleteLater()
        win.activate_window()

    if not server.listen(INSTANCE_KEY):
        print(f"[warn] 单实例服务启动失败：{server.errorString()}", file=sys.stderr)
    server.newConnection.connect(_on_new_connection)
    return server


def main() -> int:
    _set_dpi_aware()
    app = QApplication(sys.argv)
    app.setApplicationName("Proxy Software")
    app.setOrganizationName("proxy-software")
    app.setQuitOnLastWindowClosed(False)   # 托盘模式需要
    app.setFont(QFont("Microsoft YaHei UI", 9))
    sys.excepthook = _excepthook

    # 已经开着就唤醒它，不再开第二个（避免托盘里堆一排图标）
    if _wake_existing():
        return 0

    config = Config.load()
    ui_theme.set_theme(config.settings.theme)
    app.setStyleSheet(ui_theme.build_qss())

    win = MainWindow(config)
    win.show()
    server = _install_single_instance(app, win)
    code = app.exec()
    server.close()
    return code


if __name__ == "__main__":
    raise SystemExit(main())