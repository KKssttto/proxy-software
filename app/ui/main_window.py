"""主窗口。"""
from __future__ import annotations

import datetime as dt
from pathlib import Path

from PyQt6.QtCore import QSize, Qt, QTimer, pyqtSignal
from PyQt6.QtGui import QAction, QColor, QIcon, QPainter, QPixmap
from PyQt6.QtWidgets import (
    QApplication,
    QFrame,
    QGridLayout,
    QHBoxLayout,
    QLabel,
    QMainWindow,
    QMenu,
    QMessageBox,
    QPlainTextEdit,
    QPushButton,
    QScrollArea,
    QSizePolicy,
    QSystemTrayIcon,
    QVBoxLayout,
    QWidget,
)

from .. import launcher, probe
from ..config import AppEntry, Config
from ..winproc import find_pids
from . import theme
from .dialogs import AppEditorDialog, PresetPickerDialog, SettingsDialog
from .widgets import AppCard

APP_TITLE = "Proxy Software"


def _asset_root() -> Path:
    """源码运行用项目根，PyInstaller 打包后用解包目录。"""
    import sys

    if getattr(sys, "_MEIPASS", None):
        return Path(sys._MEIPASS)  # noqa: SLF001
    return Path(__file__).resolve().parents[2]


ICON_PATH = _asset_root() / "assets" / "app.ico"


def _make_app_icon() -> QIcon:
    if ICON_PATH.exists():
        ico = QIcon(str(ICON_PATH))
        if not ico.isNull():
            return ico

    pm = QPixmap(256, 256)
    pm.fill(Qt.GlobalColor.transparent)
    p = QPainter(pm)
    p.setRenderHint(QPainter.RenderHint.Antialiasing)
    p.setBrush(QColor(theme.ACCENT))
    p.setPen(Qt.PenStyle.NoPen)
    p.drawRoundedRect(16, 16, 224, 224, 56, 56)
    p.setBrush(QColor("#ffffff"))
    p.drawEllipse(78, 78, 100, 100)
    p.setBrush(QColor(theme.ACCENT))
    p.drawEllipse(106, 106, 44, 44)
    p.end()
    return QIcon(pm)


class MainWindow(QMainWindow):
    def __init__(self, config: Config):
        super().__init__()
        self.config = config
        self.cards: dict[str, AppCard] = {}
        self._columns = 0
        self._tray_hint_shown = False

        self.setWindowTitle(f"{APP_TITLE} · 按软件分配代理")
        self.setMinimumSize(980, 640)
        self.resize(1240, 820)
        icon = _make_app_icon()
        self.setWindowIcon(icon)

        self._build()
        self._populate()
        self.apply_theme()

        self.timer = QTimer(self)
        self.timer.timeout.connect(self.refresh_states)
        self.timer.start(self.config.settings.poll_interval_ms)
        QTimer.singleShot(300, self.refresh_states)

        # 输入 IP / 端口时合并保存，避免逐字符写盘
        self._save_timer = QTimer(self)
        self._save_timer.setSingleShot(True)
        self._save_timer.setInterval(400)
        self._save_timer.timeout.connect(self._save)

        self._theme_timer = QTimer(self)
        self._theme_timer.timeout.connect(self._watch_system_theme)
        self._theme_timer.start(4000)

        self._build_tray(icon)

    # ==================================================================
    # UI
    # ==================================================================
    def _build(self) -> None:
        root = QWidget()
        root.setObjectName("Root")
        self.setCentralWidget(root)

        outer = QVBoxLayout(root)
        outer.setContentsMargins(18, 16, 18, 12)
        outer.setSpacing(14)

        outer.addWidget(self._build_header())

        self.scroll = QScrollArea()
        self.scroll.setWidgetResizable(True)
        self.scroll.setFrameShape(QFrame.Shape.NoFrame)
        self.scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        holder = QWidget()
        holder.setObjectName("Root")
        self.grid = QGridLayout(holder)
        self.grid.setContentsMargins(2, 2, 2, 2)
        self.grid.setHorizontalSpacing(12)
        self.grid.setVerticalSpacing(12)
        self.grid.setAlignment(Qt.AlignmentFlag.AlignTop)
        self.scroll.setWidget(holder)
        outer.addWidget(self.scroll, 1)

        outer.addWidget(self._build_log())

    def _build_header(self) -> QWidget:
        bar = QFrame()
        bar.setObjectName("Header")
        lay = QHBoxLayout(bar)
        lay.setContentsMargins(18, 14, 18, 14)
        lay.setSpacing(14)

        logo = QLabel()
        logo.setPixmap(_make_app_icon().pixmap(QSize(38, 38)))
        lay.addWidget(logo)

        titles = QVBoxLayout()
        titles.setSpacing(2)
        t1 = QLabel(APP_TITLE)
        t1.setObjectName("SectionTitle")
        t2 = QLabel("指定哪个软件走哪个代理端口，不接管全局流量")
        t2.setObjectName("SectionSub")
        titles.addWidget(t1)
        titles.addWidget(t2)
        lay.addLayout(titles)
        lay.addStretch(1)

        self.port_badge = QLabel("")
        self.port_badge.setObjectName("PortBadge")
        lay.addWidget(self.port_badge)

        self.btn_all = QPushButton("全部启动")
        self.btn_all.setObjectName("Primary")
        self.btn_all.clicked.connect(self.launch_all)
        self.btn_stop_all = QPushButton("全部停止")
        self.btn_stop_all.clicked.connect(self.stop_all)
        self.btn_add = QPushButton("＋ 添加应用")
        self.btn_add.clicked.connect(self.add_app)
        self.btn_settings = QPushButton("设置")
        self.btn_settings.clicked.connect(self.open_settings)
        self.btn_log = QPushButton("日志")
        self.btn_log.setCheckable(True)
        self.btn_log.clicked.connect(self._toggle_log)

        self.btn_theme = QPushButton("☀")
        self.btn_theme.setObjectName("IconBtn")
        self.btn_theme.setFixedWidth(32)
        self.btn_theme.setToolTip("切换亮色 / 暗色")
        self.btn_theme.clicked.connect(self.toggle_theme)

        for b in (
            self.btn_all, self.btn_stop_all, self.btn_add,
            self.btn_settings, self.btn_log, self.btn_theme,
        ):
            lay.addWidget(b)
        return bar

    def toggle_theme(self) -> None:
        new = "light" if theme.current() == "dark" else "dark"
        self.config.settings.theme = new
        self._save()
        self.apply_theme()
        self.log(f"· 外观切换为{'亮色' if new == 'light' else '暗色'}")

    def _build_log(self) -> QWidget:
        self.log_box = QPlainTextEdit()
        self.log_box.setObjectName("Log")
        self.log_box.setReadOnly(True)
        self.log_box.setFixedHeight(130)
        self.log_box.setVisible(False)
        self.log_box.setPlaceholderText("日志")
        return self.log_box

    def _toggle_log(self, checked: bool) -> None:
        self.log_box.setVisible(checked)
        self.btn_log.setText("收起日志" if checked else "日志")

    # ==================================================================
    # 卡片
    # ==================================================================
    def _populate(self) -> None:
        for card in self.cards.values():
            card.setParent(None)
            card.deleteLater()
        self.cards.clear()

        for entry in self.config.apps:
            card = AppCard(entry, self)
            card.launch_requested.connect(self.launch_one)
            card.stop_requested.connect(self.stop_one)
            card.edit_requested.connect(self.edit_app)
            card.delete_requested.connect(self.delete_app)
            card.changed.connect(self._on_card_changed)
            self.cards[entry.id] = card

        self._relayout()
        self._update_badge()

    def _relayout(self) -> None:
        width = max(self.scroll.viewport().width(), 900)
        columns = 2 if width >= 1180 else 1
        if columns == self._columns and self.grid.count():
            return
        self._columns = columns

        while self.grid.count():
            item = self.grid.takeAt(0)
            if item and item.widget():
                item.widget().setParent(self.scroll.widget())

        for i, card in enumerate(self.cards.values()):
            self.grid.addWidget(card, i // columns, i % columns)
        for c in range(columns):
            self.grid.setColumnStretch(c, 1)

    def resizeEvent(self, ev) -> None:  # noqa: N802
        super().resizeEvent(ev)
        QTimer.singleShot(0, self._relayout)

    def _on_card_changed(self, _app_id: str) -> None:
        self._save_timer.start()
        self._update_badge()

    def _update_badge(self) -> None:
        enabled = [a for a in self.config.apps if a.enabled]
        targets = sorted({a.addr for a in enabled})
        if not targets:
            text = f"{len(enabled)} 个启用 · 地址 —"
        else:
            shown = ", ".join(targets[:2]) + ("…" if len(targets) > 2 else "")
            text = f"{len(enabled)} 个启用 · {shown}"
        self.port_badge.setText(text)
        self.port_badge.setToolTip("\n".join(targets) if targets else "没有启用的应用")

    # ==================================================================
    # 启动 / 停止
    # ==================================================================
    def launch_one(self, app_id: str) -> None:
        entry = self.config.get(app_id)
        if not entry:
            return
        if not entry.exists:
            self.log(f"✗ {entry.name}：路径无效 {entry.resolved_exe}", error=True)
            QMessageBox.warning(
                self,
                "路径无效",
                f"找不到可执行文件：\n{entry.resolved_exe}\n\n请右键卡片 → 编辑，重新指定路径。",
            )
            return

        check = probe.check(entry.port, entry.scheme, entry.host)
        if not check.ok:
            self.log(f"! {entry.addr} 检测：{check.detail}（仍然尝试启动）", error=True)

        result = launcher.launch(entry, self.config.settings)
        card = self.cards.get(app_id)
        self.log(("✓ " if result.ok else "✗ ") + result.message, error=not result.ok)
        if card:
            card.flash(result.message if not result.ok else f"已启动 → {launcher.proxy_url(entry)}", result.ok)

        if result.ok and not entry.is_cli:
            QTimer.singleShot(2200, lambda e=entry: self._verify_launch(e))

        if result.ok and self.config.settings.set_system_proxy:
            try:
                server = f"socks5://{entry.addr}" if entry.scheme == "socks5" else entry.addr
                launcher.set_system_proxy(server, self.config.settings.no_proxy)
                self.log(f"· 系统代理已指向 {entry.addr}")
            except Exception as exc:  # noqa: BLE001
                self.log(f"! 设置系统代理失败：{exc}", error=True)

        QTimer.singleShot(1200, self.refresh_states)

    def _verify_launch(self, entry: AppEntry) -> None:
        """启动 2 秒后确认进程真的活着，避免"点了没反应"。"""
        if entry.is_cli or not entry.exe_name:
            return
        if find_pids(entry.exe_name):
            return
        self.log(
            f"✗ {entry.name} 启动后没有存活进程：可能不接受这些命令行参数，"
            f"或被已有实例接管后自行退出",
            error=True,
        )
        card = self.cards.get(entry.id)
        if card:
            card.flash("启动后立即退出 · 看日志", False)

    def stop_one(self, app_id: str) -> None:
        entry = self.config.get(app_id)
        if not entry:
            return
        result = launcher.stop(entry)
        self.log(("✓ " if result.ok else "✗ ") + result.message, error=not result.ok)
        QTimer.singleShot(400, self.refresh_states)

    def launch_all(self) -> None:
        targets = [a for a in self.config.apps if a.enabled]
        if not targets:
            self.log("没有启用中的应用", error=True)
            return
        self.log(f"—— 全部启动（{len(targets)} 个）——")
        for entry in targets:
            if not entry.exists:
                self.log(f"✗ {entry.name}：路径无效，跳过", error=True)
                continue
            result = launcher.launch(entry, self.config.settings)
            self.log(("✓ " if result.ok else "✗ ") + result.message, error=not result.ok)
        QTimer.singleShot(1500, self.refresh_states)
        QTimer.singleShot(2600, lambda ts=list(targets): [self._verify_launch(a) for a in ts])

    def stop_all(self) -> None:
        for entry in self.config.apps:
            if entry.exe_name and find_pids(entry.exe_name):
                result = launcher.stop(entry)
                self.log(("✓ " if result.ok else "✗ ") + result.message, error=not result.ok)
        QTimer.singleShot(500, self.refresh_states)

    def refresh_states(self) -> None:
        for card in self.cards.values():
            try:
                card.refresh_state()
            except RuntimeError:
                pass

    # ---------------- 主题 ----------------
    def apply_theme(self, mode: str | None = None) -> None:
        """立即切换外观，无需重启。"""
        theme.set_theme(mode or self.config.settings.theme)
        app = QApplication.instance()
        if app is not None:
            app.setStyleSheet(theme.build_qss())
        for card in self.cards.values():
            try:
                card.refresh_state()
            except RuntimeError:
                pass
        self._update_badge()
        if hasattr(self, "btn_theme"):
            self.btn_theme.setText("☀" if theme.current() == "dark" else "☾")
        self.update()

    def _watch_system_theme(self) -> None:
        if self.config.settings.theme != "system":
            return
        if theme.detect_system() != theme.current():
            self.apply_theme("system")
            self.log(f"· 跟随系统切换为{'亮色' if theme.current() == 'light' else '暗色'}")

    # ==================================================================
    # 增删改
    # ==================================================================
    def add_app(self) -> None:
        picker = PresetPickerDialog({a.name for a in self.config.apps}, self)
        if picker.exec() != 1 or not picker.chosen:
            return
        data = picker.chosen
        entry = AppEntry(
            name=data["name"],
            exe=data["exe"],
            kind=data["kind"],
            host=self.config.settings.default_host,
            port=self.config.settings.default_port,
            scheme=self.config.settings.default_scheme,
            chromium_args=data["kind"] == "electron",
            note=data.get("note", ""),
        )
        editor = AppEditorDialog(entry, self, is_new=True)
        if editor.exec() != 1:
            return
        self.config.add(entry)
        self._save()
        self._populate()
        self.log(f"✓ 已添加 {entry.name} → {launcher.proxy_url(entry)}")

    def edit_app(self, app_id: str) -> None:
        entry = self.config.get(app_id)
        if not entry:
            return
        editor = AppEditorDialog(entry, self)
        if editor.exec() != 1:
            return
        self._save()
        card = self.cards.get(app_id)
        if card:
            card.reload(entry)
        self._update_badge()
        self.log(f"✓ 已更新 {entry.name}")

    def delete_app(self, app_id: str) -> None:
        entry = self.config.get(app_id)
        if not entry:
            return
        if QMessageBox.question(
            self,
            "删除应用",
            f"确定从列表移除「{entry.name}」吗？\n（只删除配置，不会卸载软件）",
        ) != QMessageBox.StandardButton.Yes:
            return
        self.config.remove(app_id)
        self._save()
        self._populate()
        self.log(f"· 已移除 {entry.name}")

    def open_settings(self) -> None:
        dlg = SettingsDialog(
            self.config.settings, self, theme_preview=lambda m: self.apply_theme(m)
        )
        if dlg.exec() != 1:
            self.apply_theme()  # 取消时还原预览
            return
        self._save()
        self.timer.setInterval(self.config.settings.poll_interval_ms)
        self.apply_theme()
        # 默认端口应用到端口仍是旧默认值的条目
        self.log("✓ 设置已保存")

    # ==================================================================
    # 杂项
    # ==================================================================
    def _save(self) -> None:
        try:
            self.config.save()
        except Exception as exc:  # noqa: BLE001
            self.log(f"✗ 保存配置失败：{exc}", error=True)

    def log(self, text: str, error: bool = False) -> None:
        stamp = dt.datetime.now().strftime("%H:%M:%S")
        color = theme.ERR if error else theme.LOG_TEXT
        self.log_box.appendHtml(
            f'<span style="color:{theme.TEXT_FAINT}">{stamp}</span> '
            f'<span style="color:{color}">{_escape(text)}</span>'
        )

    # ---------------- 托盘 ----------------
    def _build_tray(self, icon: QIcon) -> None:
        self.tray = QSystemTrayIcon(icon, self)
        self.tray.setToolTip(APP_TITLE)
        menu = QMenu()
        act_show = QAction("显示窗口", self)
        act_show.triggered.connect(self.activate_window)
        act_all = QAction("全部启动", self)
        act_all.triggered.connect(self.launch_all)
        act_stop = QAction("全部停止", self)
        act_stop.triggered.connect(self.stop_all)
        act_quit = QAction("退出", self)
        act_quit.triggered.connect(self._quit)
        menu.addAction(act_show)
        menu.addSeparator()
        menu.addAction(act_all)
        menu.addAction(act_stop)
        menu.addSeparator()
        menu.addAction(act_quit)
        self.tray.setContextMenu(menu)
        self.tray.activated.connect(self._on_tray_activated)
        self.tray.show()

    def _on_tray_activated(self, reason) -> None:
        if reason == QSystemTrayIcon.ActivationReason.DoubleClick:
            self.activate_window()

    def activate_window(self) -> None:
        self.showNormal()
        self.raise_()
        self.activateWindow()

    def _quit(self) -> None:
        self._save()
        self.tray.hide()
        QApplication.quit()

    def closeEvent(self, ev) -> None:  # noqa: N802
        """点 X 的行为：勾了「关闭到托盘」就隐藏，否则真正退出。

        注意 setQuitOnLastWindowClosed(False) 是托盘模式必须的，
        所以退出时必须显式调用 QApplication.quit()，否则窗口没了进程还在。
        """
        can_tray = QSystemTrayIcon.isSystemTrayAvailable()
        if self.config.settings.close_to_tray and can_tray:
            self.hide()
            if not self._tray_hint_shown:
                self._tray_hint_shown = True
                self.tray.showMessage(
                    APP_TITLE,
                    "已最小化到托盘，双击图标可重新打开。\n"
                    "想直接退出：设置 → 取消勾选「关闭窗口时最小化到托盘」。",
                    QSystemTrayIcon.MessageIcon.Information,
                    3000,
                )
            ev.ignore()
            return

        # 真正退出
        self._save()
        self._theme_timer.stop()
        self.timer.stop()
        self.tray.hide()
        self.tray.setVisible(False)
        ev.accept()
        QApplication.quit()


def _escape(text: str) -> str:
    return (
        text.replace("&", "&amp;")
        .replace("<", "&lt;")
        .replace(">", "&gt;")
    )