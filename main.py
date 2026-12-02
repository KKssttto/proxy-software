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
from PyQt6.QtWidgets import QApplication, QMessageBox  # noqa: E402

from app.config import Config  # noqa: E402
from app.ui import theme as ui_theme  # noqa: E402
from app.ui.main_window import MainWindow  # noqa: E402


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


def main() -> int:
    _set_dpi_aware()
    app = QApplication(sys.argv)
    app.setApplicationName("Proxy Software")
    app.setOrganizationName("proxy-software")
    app.setQuitOnLastWindowClosed(False)
    app.setFont(QFont("Microsoft YaHei UI", 9))
    sys.excepthook = _excepthook

    config = Config.load()
    ui_theme.set_theme(config.settings.theme)
    app.setStyleSheet(ui_theme.build_qss())

    win = MainWindow(config)
    win.show()
    return app.exec()


if __name__ == "__main__":
    raise SystemExit(main())