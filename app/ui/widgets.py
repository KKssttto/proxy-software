"""自定义控件：应用卡片、状态点、异步探测。"""
from __future__ import annotations

from pathlib import Path

from PyQt6.QtCore import QFileInfo, QSize, Qt, QThread, pyqtSignal
from PyQt6.QtGui import QColor, QFont, QIcon, QPainter, QPixmap
from PyQt6.QtWidgets import (
    QCheckBox,
    QComboBox,
    QFileIconProvider,
    QFrame,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QMenu,
    QPushButton,
    QSizePolicy,
    QSpinBox,
    QVBoxLayout,
    QWidget,
)

from ..config import AppEntry
from ..probe import check as probe_check
from ..winproc import find_pids
from . import theme

_ICON_CACHE: dict[str, QIcon] = {}
_FILE_ICONS = QFileIconProvider()

PALETTE = [
    "#4f8cff", "#7c5cff", "#2ecc8f", "#f5a524",
    "#f2555a", "#22b8cf", "#e64980", "#82c91e",
]


def _letter_color(name: str) -> str:
    return PALETTE[sum(ord(c) for c in name) % len(PALETTE)]


def app_icon(entry: AppEntry, size: int = 40) -> QIcon:
    """优先读 exe 自带图标，失败就用首字母色块。"""
    key = f"{entry.resolved_exe}|{size}"
    if key in _ICON_CACHE:
        return _ICON_CACHE[key]

    icon = QIcon()
    exe = entry.resolved_exe
    if exe and Path(exe).exists():
        icon = _FILE_ICONS.icon(QFileInfo(exe))

    if icon.isNull():
        pm = QPixmap(size, size)
        pm.fill(Qt.GlobalColor.transparent)
        p = QPainter(pm)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        p.setBrush(QColor(_letter_color(entry.name)))
        p.setPen(Qt.PenStyle.NoPen)
        p.drawRoundedRect(0, 0, size, size, size * 0.3, size * 0.3)
        initial = (entry.name.strip()[:1] or "?").upper()
        f = QFont()
        f.setPixelSize(int(size * 0.46))
        f.setBold(True)
        p.setFont(f)
        p.setPen(QColor("#ffffff"))
        p.drawText(pm.rect(), Qt.AlignmentFlag.AlignCenter, initial)
        p.end()
        icon = QIcon(pm)

    _ICON_CACHE[key] = icon
    return icon


class StatusDot(QWidget):
    """小圆点：灰=未启动 / 绿=运行中 / 蓝=启动中 / 红=异常。"""

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setFixedSize(10, 10)
        self._state = "idle"

    def set_state(self, state: str) -> None:
        self._state = state
        self.update()

    def paintEvent(self, _ev) -> None:  # noqa: N802
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        p.setBrush(QColor(theme.state_color(self._state)))
        p.setPen(Qt.PenStyle.NoPen)
        p.drawEllipse(1, 1, 8, 8)
        p.end()


class NoWheelSpinBox(QSpinBox):
    """滚轮不改变数值：避免上下滑动页面时误改端口，只认键盘输入。"""

    def wheelEvent(self, ev) -> None:  # noqa: N802
        ev.ignore()


class ProbeWorker(QThread):
    done = pyqtSignal(bool, str)

    def __init__(self, host: str, port: int, scheme: str, parent=None):
        super().__init__(parent)
        self.host = host
        self.port = port
        self.scheme = scheme

    def run(self) -> None:
        try:
            res = probe_check(self.port, self.scheme, self.host)
            self.done.emit(res.ok, res.detail)
        except Exception as exc:  # noqa: BLE001
            self.done.emit(False, f"检测异常：{exc}")


class AppCard(QFrame):
    launch_requested = pyqtSignal(str)
    stop_requested = pyqtSignal(str)
    edit_requested = pyqtSignal(str)
    delete_requested = pyqtSignal(str)
    changed = pyqtSignal(str)

    def __init__(self, entry: AppEntry, parent=None):
        super().__init__(parent)
        self.entry = entry
        self.setObjectName("Card")
        self.setProperty("active", "false")
        self.setProperty("disabled", "false" if entry.enabled else "true")
        self.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Fixed)
        self.setMinimumHeight(132)
        self.setContextMenuPolicy(Qt.ContextMenuPolicy.CustomContextMenu)
        self.customContextMenuRequested.connect(self._context_menu)
        self._running = False
        self._cli_launched = False
        self._probe: ProbeWorker | None = None
        self._build()

    # ------------------------------------------------------------------
    def _build(self) -> None:
        root = QHBoxLayout(self)
        root.setContentsMargins(16, 14, 16, 14)
        root.setSpacing(14)

        self.icon_label = QLabel()
        self.icon_label.setFixedSize(42, 42)
        self.icon_label.setPixmap(app_icon(self.entry).pixmap(QSize(42, 42)))
        root.addWidget(self.icon_label, 0, Qt.AlignmentFlag.AlignTop)

        right = QVBoxLayout()
        right.setSpacing(8)
        right.setContentsMargins(0, 0, 0, 0)

        top = QHBoxLayout()
        top.setSpacing(8)
        self.name_label = QLabel(self.entry.name)
        self.name_label.setObjectName("AppName")
        top.addWidget(self.name_label)
        self.dot = StatusDot()
        top.addWidget(self.dot)
        self.state_label = QLabel("未启动")
        self.state_label.setObjectName("StatusText")
        top.addWidget(self.state_label)
        top.addStretch(1)

        self.enable_box = QCheckBox("启用")
        self.enable_box.setChecked(self.entry.enabled)
        self.enable_box.setToolTip("取消勾选后不参与“全部启动”，但仍可单独启动")
        self.enable_box.toggled.connect(self._on_enable)
        top.addWidget(self.enable_box)

        self.more_btn = QPushButton("⋯")
        self.more_btn.setObjectName("IconBtn")
        self.more_btn.setFixedWidth(28)
        self.more_btn.setToolTip("更多操作")
        self.more_btn.clicked.connect(self._context_menu_at_button)
        top.addWidget(self.more_btn)
        right.addLayout(top)

        self.path_label = QLabel()
        self.path_label.setObjectName("AppPath")
        self.path_label.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse)
        self.path_label.setToolTip(self.entry.resolved_exe or "路径未设置")
        right.addWidget(self.path_label)

        bottom = QHBoxLayout()
        bottom.setSpacing(8)

        ip_label = self._dim("IP")
        ip_label.setFixedWidth(20)
        bottom.addWidget(ip_label)
        self.host_edit = QLineEdit(self.entry.host)
        self.host_edit.setFixedWidth(126)
        self.host_edit.setPlaceholderText("127.0.0.1")
        self.host_edit.setToolTip(
            "代理服务器地址。本机代理填 127.0.0.1；\n"
            "走局域网另一台机器的代理填它的 IP，如 192.168.1.100"
        )
        self.host_edit.textChanged.connect(self._on_host)
        bottom.addWidget(self.host_edit)

        colon = QLabel(":")
        colon.setObjectName("Hint")
        bottom.addWidget(colon)

        self.port_spin = NoWheelSpinBox()
        self.port_spin.setRange(1, 65535)
        self.port_spin.setValue(int(self.entry.port))
        self.port_spin.setFixedWidth(84)
        self.port_spin.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.port_spin.setToolTip("代理端口（可直接输入；滚轮不会改动，避免滑页面时误触）")
        self.port_spin.valueChanged.connect(self._on_port)
        bottom.addWidget(self.port_spin)

        self.scheme_box = QComboBox()
        self.scheme_box.addItems(["http", "socks5"])
        self.scheme_box.setCurrentText(self.entry.scheme)
        self.scheme_box.setFixedWidth(82)
        bottom.addWidget(self.scheme_box)
        self.scheme_box.currentTextChanged.connect(self._on_scheme)

        self.test_btn = QPushButton("测试")
        self.test_btn.setObjectName("Ghost")
        self.test_btn.setFixedWidth(52)
        self.test_btn.setToolTip("测试这个地址能不能用")
        self.test_btn.clicked.connect(self._on_test)
        bottom.addWidget(self.test_btn)

        bottom.addStretch(1)

        self.launch_btn = QPushButton("启动")
        self.launch_btn.setObjectName("Primary")
        self.launch_btn.setFixedWidth(64)
        self.launch_btn.clicked.connect(lambda: self.launch_requested.emit(self.entry.id))
        bottom.addWidget(self.launch_btn)

        self.stop_btn = QPushButton("停止")
        self.stop_btn.setObjectName("Danger")
        self.stop_btn.setFixedWidth(56)
        self.stop_btn.setVisible(False)
        self.stop_btn.clicked.connect(lambda: self.stop_requested.emit(self.entry.id))
        bottom.addWidget(self.stop_btn)

        right.addLayout(bottom)
        root.addLayout(right, 1)
        self._refresh_path()

    def _dim(self, text: str) -> QLabel:
        lb = QLabel(text)
        lb.setObjectName("Hint")
        return lb

    def _path_text(self) -> str:
        exe = self.entry.resolved_exe
        if not exe:
            return "未选择可执行文件"
        if not Path(exe).exists():
            return f"路径不存在：{exe}"
        return exe

    def _refresh_path(self) -> None:
        """按当前卡片宽度做中间省略，避免首尾被二次裁切。"""
        text = self._path_text()
        fm = self.path_label.fontMetrics()
        avail = max(160, self.width() - 128)
        self.path_label.setText(fm.elidedText(text, Qt.TextElideMode.ElideMiddle, avail))
        self.path_label.setToolTip(self.entry.resolved_exe or "路径未设置")

    def resizeEvent(self, ev) -> None:  # noqa: N802
        super().resizeEvent(ev)
        self._refresh_path()

    # ------------------------------------------------------------------
    def _on_enable(self, on: bool) -> None:
        self.entry.enabled = on
        self.setProperty("disabled", "false" if on else "true")
        self._restyle()
        self.changed.emit(self.entry.id)

    def _on_port(self, value: int) -> None:
        self.entry.port = int(value)
        self.changed.emit(self.entry.id)

    def _on_host(self, text: str) -> None:
        self.entry.host = text.strip() or "127.0.0.1"
        self.changed.emit(self.entry.id)

    def _on_scheme(self, value: str) -> None:
        self.entry.scheme = value
        self.changed.emit(self.entry.id)

    def _on_test(self) -> None:
        self.test_btn.setEnabled(False)
        self.test_btn.setText("检测中")
        self.state_label.setText("检测端口…")
        self._probe = ProbeWorker(self.entry.host, self.entry.port, self.entry.scheme, self)
        self._probe.done.connect(self._on_probe_done)
        self._probe.start()

    def _on_probe_done(self, ok: bool, detail: str) -> None:
        self.test_btn.setEnabled(True)
        self.test_btn.setText("测端口")
        self.state_label.setText(detail)
        self.state_label.setStyleSheet(f"color: {theme.OK if ok else theme.ERR}; font-size: 12px;")
        self.dot.set_state("running" if ok else "error")
        self._running = ok

    # ------------------------------------------------------------------
    def refresh_state(self) -> None:
        if self.entry.is_cli:
            # 命令行工具跑在独立终端里，进程名对不上，不做自动探测
            if self._cli_launched:
                self.dot.set_state("starting")
                self.state_label.setStyleSheet(f"color: {theme.OK}; font-size: 12px;")
                self.state_label.setText("终端程序中 · 关窗口即停止")
            else:
                self.dot.set_state("idle")
                self.state_label.setStyleSheet(f"color: {theme.TEXT_DIM}; font-size: 12px;")
                self.state_label.setText("未启动 · 终端程序")
            self.launch_btn.setVisible(True)
            self.stop_btn.setVisible(False)
            self._restyle()
            return

        pids = find_pids(self.entry.exe_name) if self.entry.exe_name else []
        running = bool(pids)
        self._running = running
        self.setProperty("active", "false")
        if running:
            self.dot.set_state("running")
            self.state_label.setStyleSheet(f"color: {theme.OK}; font-size: 12px;")
            self.state_label.setText(f"运行中 · pid {pids[0]}")
            self.launch_btn.setVisible(False)
            self.stop_btn.setVisible(True)
        else:
            self.dot.set_state("idle")
            self.state_label.setStyleSheet(f"color: {theme.TEXT_DIM}; font-size: 12px;")
            self.state_label.setText("未启动")
            self.launch_btn.setVisible(True)
            self.stop_btn.setVisible(False)
        self._restyle()

    def flash(self, text: str, ok: bool = True) -> None:
        if ok and self.entry.is_cli:
            self._cli_launched = True
        self.state_label.setText(text)
        self.state_label.setStyleSheet(
            f"color: {theme.OK if ok else theme.ERR}; font-size: 12px;"
        )

    def reload(self, entry: AppEntry) -> None:
        self.entry = entry
        self.name_label.setText(entry.name)
        self._refresh_path()
        self.icon_label.setPixmap(app_icon(entry).pixmap(QSize(42, 42)))
        for box, value in ((self.host_edit, entry.host), (self.port_spin, entry.port)):
            box.blockSignals(True)
            if isinstance(box, QSpinBox):
                box.setValue(int(value))
            else:
                box.setText(str(value))
            box.blockSignals(False)
        self.scheme_box.blockSignals(True)
        self.scheme_box.setCurrentText(entry.scheme)
        self.scheme_box.blockSignals(False)
        self.enable_box.blockSignals(True)
        self.enable_box.setChecked(entry.enabled)
        self.enable_box.blockSignals(False)
        self.setProperty("disabled", "false" if entry.enabled else "true")
        self._restyle()
        self.refresh_state()

    def _restyle(self) -> None:
        self.style().unpolish(self)
        self.style().polish(self)
        self.update()

    # ------------------------------------------------------------------
    def _context_menu_at_button(self) -> None:
        pos = self.more_btn.mapToGlobal(self.more_btn.rect().bottomLeft())
        self._show_menu(pos)

    def _context_menu(self, pos) -> None:
        self._show_menu(self.mapToGlobal(pos))

    def _show_menu(self, global_pos) -> None:
        menu = QMenu(self)
        act_edit = menu.addAction("编辑…")
        act_open_dir = menu.addAction("打开所在目录")
        act_copy = menu.addAction("复制路径")
        menu.addSeparator()
        act_del = menu.addAction("删除")

        act_edit.triggered.connect(lambda: self.edit_requested.emit(self.entry.id))
        act_del.triggered.connect(lambda: self.delete_requested.emit(self.entry.id))
        act_copy.triggered.connect(self._copy_path)
        act_open_dir.triggered.connect(self._open_dir)
        act_open_dir.setEnabled(bool(self.entry.resolved_exe))
        menu.exec(global_pos)

    def _copy_path(self) -> None:
        from PyQt6.QtWidgets import QApplication

        QApplication.clipboard().setText(self.entry.resolved_exe)

    def _open_dir(self) -> None:
        import subprocess

        folder = Path(self.entry.resolved_exe).parent
        if folder.exists():
            subprocess.Popen(["explorer", str(folder)])