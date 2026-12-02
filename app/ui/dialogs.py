"""对话框：编辑应用、选择预设、全局设置。"""
from __future__ import annotations

import os
from pathlib import Path

from PyQt6.QtCore import Qt
from PyQt6.QtWidgets import (
    QButtonGroup,
    QCheckBox,
    QComboBox,
    QDialog,
    QDialogButtonBox,
    QFileDialog,
    QFormLayout,
    QFrame,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QListWidget,
    QListWidgetItem,
    QPushButton,
    QSpinBox,
    QVBoxLayout,
    QWidget,
)

from ..config import AppEntry, Settings
from ..presets import PRESETS, detect, kind_of
from . import theme
from .widgets import NoWheelSpinBox


class AppEditorDialog(QDialog):
    def __init__(self, entry: AppEntry, parent=None, is_new: bool = False):
        super().__init__(parent)
        self.entry = entry
        self.setWindowTitle("新建应用" if is_new else f"编辑 · {entry.name}")
        self.setMinimumWidth(600)
        self._build()

    def _build(self) -> None:
        root = QVBoxLayout(self)
        root.setContentsMargins(22, 20, 22, 18)
        root.setSpacing(14)

        form = QFormLayout()
        form.setLabelAlignment(Qt.AlignmentFlag.AlignRight)
        form.setHorizontalSpacing(14)
        form.setVerticalSpacing(10)

        self.name_edit = QLineEdit(self.entry.name)
        form.addRow("名称", self.name_edit)

        exe_row = QHBoxLayout()
        exe_row.setSpacing(8)
        self.exe_edit = QLineEdit(self.entry.exe)
        self.exe_edit.setPlaceholderText(r"例如 %LOCALAPPDATA%\Programs\xxx\xxx.exe")
        browse = QPushButton("浏览…")
        browse.clicked.connect(self._browse)
        exe_row.addWidget(self.exe_edit, 1)
        exe_row.addWidget(browse)
        wrap = QWidget()
        wrap.setLayout(exe_row)
        exe_row.setContentsMargins(0, 0, 0, 0)
        form.addRow("可执行文件", wrap)

        self.kind_box = QComboBox()
        self.kind_box.addItem("Electron 应用", "electron")
        self.kind_box.addItem("命令行工具", "cli")
        self.kind_box.addItem("其他 / 自定义", "custom")
        idx = {"electron": 0, "cli": 1, "custom": 2}.get(self.entry.kind, 2)
        self.kind_box.setCurrentIndex(idx)
        form.addRow("类型", self.kind_box)

        port_row = QHBoxLayout()
        port_row.setSpacing(8)
        port_row.addWidget(QLabel("地址"))
        self.host_edit = QLineEdit(self.entry.host)
        self.host_edit.setPlaceholderText("127.0.0.1")
        self.host_edit.setFixedWidth(170)
        self.host_edit.setToolTip("本机代理填 127.0.0.1；局域网代理填对方的 IP")
        self.port_spin = NoWheelSpinBox()
        self.port_spin.setRange(1, 65535)
        self.port_spin.setValue(int(self.entry.port))
        self.scheme_box = QComboBox()
        self.scheme_box.addItems(["http", "socks5"])
        self.scheme_box.setCurrentText(self.entry.scheme)
        self.scheme_box.setFixedWidth(100)
        port_row.addWidget(self.host_edit)
        port_row.addWidget(QLabel(":"))
        port_row.addWidget(self.port_spin)
        port_row.addSpacing(10)
        port_row.addWidget(QLabel("协议"))
        port_row.addWidget(self.scheme_box)
        port_row.addStretch(1)
        pw = QWidget()
        pw.setLayout(port_row)
        port_row.setContentsMargins(0, 0, 0, 0)
        form.addRow("代理", pw)

        self.args_edit = QLineEdit(self.entry.extra_args)
        self.args_edit.setPlaceholderText("追加到命令行的参数，可留空")
        form.addRow("额外参数", self.args_edit)

        wd_row = QHBoxLayout()
        wd_row.setSpacing(8)
        self.workdir_edit = QLineEdit(self.entry.workdir)
        self.workdir_edit.setPlaceholderText("留空 = 可执行文件所在目录")
        wd_browse = QPushButton("选择…")
        wd_browse.clicked.connect(self._browse_dir)
        wd_row.addWidget(self.workdir_edit, 1)
        wd_row.addWidget(wd_browse)
        wdw = QWidget()
        wdw.setLayout(wd_row)
        wd_row.setContentsMargins(0, 0, 0, 0)
        form.addRow("工作目录", wdw)

        self.noproxy_edit = QLineEdit(self.entry.no_proxy)
        self.noproxy_edit.setPlaceholderText("留空则使用全局 NO_PROXY")
        form.addRow("NO_PROXY", self.noproxy_edit)

        self.env_edit = QLineEdit("; ".join(f"{k}={v}" for k, v in (self.entry.env_extra or {}).items()))
        self.env_edit.setPlaceholderText("额外环境变量，用 ; 分隔，例如 OPENAI_BASE_URL=https://xxx")
        form.addRow("环境变量", self.env_edit)

        root.addLayout(form)

        divider = QFrame()
        divider.setObjectName("Divider")
        divider.setFixedHeight(1)
        root.addWidget(divider)

        self.env_box = QCheckBox("注入 HTTP_PROXY / HTTPS_PROXY / ALL_PROXY 环境变量")
        self.env_box.setChecked(self.entry.proxy_env)
        root.addWidget(self.env_box)

        self.chromium_box = QCheckBox("追加 Chromium 参数  --proxy-server（Electron / Chromium 系程序）")
        self.chromium_box.setChecked(self.entry.chromium_args)
        root.addWidget(self.chromium_box)

        self.enabled_box = QCheckBox("启用（参与“全部启动”）")
        self.enabled_box.setChecked(self.entry.enabled)
        root.addWidget(self.enabled_box)

        hint = QLabel(
            "提示：Electron 程序通常只读环境变量；若启动后仍不走代理，再勾选 Chromium 参数。\n"
            "命令行工具（codex / claude / gemini）环境变量即可生效。"
        )
        hint.setObjectName("Hint")
        hint.setWordWrap(True)
        root.addWidget(hint)

        buttons = QDialogButtonBox(
            QDialogButtonBox.StandardButton.Ok | QDialogButtonBox.StandardButton.Cancel
        )
        buttons.button(QDialogButtonBox.StandardButton.Ok).setText("保存")
        buttons.button(QDialogButtonBox.StandardButton.Ok).setObjectName("Primary")
        buttons.button(QDialogButtonBox.StandardButton.Cancel).setText("取消")
        buttons.accepted.connect(self._on_ok)
        buttons.rejected.connect(self.reject)
        root.addWidget(buttons)

    # ------------------------------------------------------------------
    def _browse(self) -> None:
        path, _ = QFileDialog.getOpenFileName(
            self,
            "选择可执行文件",
            str(Path.home()),
            "可执行文件 (*.exe *.cmd *.bat *.ps1);;所有文件 (*)",
        )
        if path:
            self.exe_edit.setText(path)
            if not self.name_edit.text().strip() or self.name_edit.text() == "新建应用":
                self.name_edit.setText(Path(path).stem)
            self.kind_box.setCurrentIndex({"electron": 0, "cli": 1, "custom": 2}[kind_of(path)])

    def _browse_dir(self) -> None:
        path = QFileDialog.getExistingDirectory(self, "选择工作目录", str(Path.home()))
        if path:
            self.workdir_edit.setText(path)

    def _parse_env(self) -> dict[str, str]:
        out: dict[str, str] = {}
        raw = self.env_edit.text().strip()
        if not raw:
            return out
        for chunk in raw.split(";"):
            if "=" in chunk:
                k, v = chunk.split("=", 1)
                k = k.strip()
                if k:
                    out[k] = v.strip()
        return out

    def _on_ok(self) -> None:
        self.entry.name = self.name_edit.text().strip() or "未命名"
        self.entry.exe = self.exe_edit.text().strip()
        self.entry.kind = self.kind_box.currentData()
        self.entry.host = self.host_edit.text().strip() or "127.0.0.1"
        self.entry.port = self.port_spin.value()
        self.entry.scheme = self.scheme_box.currentText()
        self.entry.extra_args = self.args_edit.text().strip()
        self.entry.workdir = self.workdir_edit.text().strip()
        self.entry.no_proxy = self.noproxy_edit.text().strip()
        self.entry.env_extra = self._parse_env()
        self.entry.proxy_env = self.env_box.isChecked()
        self.entry.chromium_args = self.chromium_box.isChecked()
        self.entry.enabled = self.enabled_box.isChecked()
        self.accept()


class PresetPickerDialog(QDialog):
    """内置软件列表 + 自定义入口。"""

    def __init__(self, existing_names: set[str], parent=None):
        super().__init__(parent)
        self.setWindowTitle("添加应用")
        self.setMinimumSize(560, 460)
        self.chosen: dict | None = None
        self.existing = {n.lower() for n in existing_names}
        self._build()

    def _build(self) -> None:
        root = QVBoxLayout(self)
        root.setContentsMargins(20, 18, 20, 16)
        root.setSpacing(12)

        title = QLabel("选择内置软件，或添加自定义程序")
        title.setObjectName("SectionTitle")
        root.addWidget(title)

        self.list = QListWidget()
        self.list.setStyleSheet(
            f"QListWidget {{ background: {theme.SURFACE}; border: 1px solid {theme.BORDER};"
            f" border-radius: 10px; padding: 6px; }}"
            f"QListWidget::item {{ padding: 9px 10px; border-radius: 8px; }}"
            f"QListWidget::item:selected {{ background: {theme.ACCENT}; color: #fff; }}"
            f"QListWidget::item:hover {{ background: {theme.SURFACE_2}; }}"
        )
        self.list.itemDoubleClicked.connect(lambda _i: self._accept_preset())
        root.addWidget(self.list, 1)

        for preset in PRESETS:
            path = detect(preset)
            status = "已检测到" if path else "未安装 / 需手动指定"
            item = QListWidgetItem(f"{preset['name']}    ·    {status}")
            item.setData(Qt.ItemDataRole.UserRole, preset["key"])
            if preset["name"].lower() in self.existing:
                item.setText(item.text() + "    · 已在列表中")
            item.setToolTip(path or "路径未知")
            self.list.addItem(item)
        if self.list.count():
            self.list.setCurrentRow(0)

        row = QHBoxLayout()
        custom = QPushButton("自定义程序…")
        custom.clicked.connect(self._accept_custom)
        cancel = QPushButton("取消")
        cancel.clicked.connect(self.reject)
        ok = QPushButton("添加选中")
        ok.setObjectName("Primary")
        ok.clicked.connect(self._accept_preset)
        row.addWidget(custom)
        row.addStretch(1)
        row.addWidget(cancel)
        row.addWidget(ok)
        root.addLayout(row)

    def _accept_preset(self) -> None:
        item = self.list.currentItem()
        if not item:
            return
        key = item.data(Qt.ItemDataRole.UserRole)
        preset = next(p for p in PRESETS if p["key"] == key)
        self.chosen = {
            "name": preset["name"],
            "exe": detect(preset) or preset["paths"][0],
            "kind": preset["kind"],
            "note": preset.get("note", ""),
        }
        self.accept()

    def _accept_custom(self) -> None:
        self.chosen = {"name": "新建应用", "exe": "", "kind": "custom", "note": ""}
        self.accept()


class SettingsDialog(QDialog):
    def __init__(self, settings: Settings, parent=None, theme_preview=None):
        super().__init__(parent)
        self.settings = settings
        self._preview = theme_preview
        self._original_theme = settings.theme
        self._theme = settings.theme if settings.theme in ("dark", "light", "system") else "dark"
        self.setWindowTitle("全局设置")
        self.setMinimumWidth(520)
        self._build()

    # ------------------------------------------------------------------
    def _build(self) -> None:
        root = QVBoxLayout(self)
        root.setContentsMargins(22, 20, 22, 18)
        root.setSpacing(14)

        # --- 外观 ---
        appear = QHBoxLayout()
        appear.setSpacing(8)
        lbl = QLabel("外观")
        lbl.setFixedWidth(84)
        appear.addWidget(lbl)
        self._theme_buttons: dict[str, QPushButton] = {}
        group = QButtonGroup(self)
        group.setExclusive(True)
        for key, text in (("dark", "暗色"), ("light", "亮色"), ("system", "跟随系统")):
            btn = QPushButton(text)
            btn.setObjectName("Seg")
            btn.setCheckable(True)
            btn.setCursor(Qt.CursorShape.PointingHandCursor)
            btn.setChecked(self._theme == key)
            btn.clicked.connect(lambda _c=False, k=key: self._pick_theme(k))
            group.addButton(btn)
            self._theme_buttons[key] = btn
            appear.addWidget(btn)
        appear.addStretch(1)
        root.addLayout(appear)

        divider0 = QFrame()
        divider0.setObjectName("Divider")
        divider0.setFixedHeight(1)
        root.addWidget(divider0)

        form = QFormLayout()
        form.setLabelAlignment(Qt.AlignmentFlag.AlignRight)
        form.setHorizontalSpacing(14)
        form.setVerticalSpacing(10)

        self.port_spin = NoWheelSpinBox()
        self.port_spin.setRange(1, 65535)
        self.port_spin.setValue(self.settings.default_port)
        self.scheme_box = QComboBox()
        self.scheme_box.addItems(["http", "socks5"])
        self.scheme_box.setCurrentText(self.settings.default_scheme)
        self.scheme_box.setFixedWidth(100)
        row = QHBoxLayout()
        row.setContentsMargins(0, 0, 0, 0)
        self.default_host_edit = QLineEdit(self.settings.default_host)
        self.default_host_edit.setPlaceholderText("127.0.0.1")
        self.default_host_edit.setFixedWidth(150)
        row.addWidget(self.default_host_edit)
        row.addWidget(self.port_spin)
        row.addWidget(self.scheme_box)
        row.addStretch(1)
        rw = QWidget()
        rw.setLayout(row)
        form.addRow("默认代理", rw)

        self.noproxy_edit = QLineEdit(self.settings.no_proxy)
        form.addRow("全局 NO_PROXY", self.noproxy_edit)

        self.poll_spin = QSpinBox()
        self.poll_spin.setRange(500, 30000)
        self.poll_spin.setSingleStep(500)
        self.poll_spin.setValue(self.settings.poll_interval_ms)
        self.poll_spin.setSuffix(" ms")
        form.addRow("状态刷新间隔", self.poll_spin)
        root.addLayout(form)

        divider = QFrame()
        divider.setObjectName("Divider")
        divider.setFixedHeight(1)
        root.addWidget(divider)

        self.kill_box = QCheckBox("启动前结束该软件的同名旧进程（否则环境变量不生效）")
        self.kill_box.setChecked(self.settings.kill_before_start)
        root.addWidget(self.kill_box)

        self.tray_box = QCheckBox("关闭窗口时最小化到托盘（不退出程序）")
        self.tray_box.setChecked(self.settings.close_to_tray)
        root.addWidget(self.tray_box)
        tray_tip = QLabel("取消勾选后，点窗口右上角的 × 会直接退出程序，不再残留托盘图标。")
        tray_tip.setObjectName("Hint")
        tray_tip.setWordWrap(True)
        root.addWidget(tray_tip)

        self.sysproxy_box = QCheckBox("启动软件时，同时把 Windows 系统代理指向默认端口")
        self.sysproxy_box.setChecked(self.settings.set_system_proxy)
        root.addWidget(self.sysproxy_box)
        tip = QLabel("说明：系统代理只影响读取系统代理设置的程序（浏览器等），不会像 TUN 那样接管全部流量。")
        tip.setObjectName("Hint")
        tip.setWordWrap(True)
        root.addWidget(tip)

        buttons = QDialogButtonBox(
            QDialogButtonBox.StandardButton.Ok | QDialogButtonBox.StandardButton.Cancel
        )
        buttons.button(QDialogButtonBox.StandardButton.Ok).setText("保存")
        buttons.button(QDialogButtonBox.StandardButton.Ok).setObjectName("Primary")
        buttons.button(QDialogButtonBox.StandardButton.Cancel).setText("取消")
        buttons.accepted.connect(self._on_ok)
        buttons.rejected.connect(self.reject)
        root.addWidget(buttons)

    def _pick_theme(self, key: str) -> None:
        self._theme = key
        for k, btn in self._theme_buttons.items():
            btn.setChecked(k == key)
        if self._preview:
            self._preview(key)

    def reject(self) -> None:
        # 取消时把预览过的外观还原
        if self._preview:
            self._preview(self._original_theme)
        super().reject()

    def _on_ok(self) -> None:
        self.settings.theme = self._theme
        self.settings.default_host = self.default_host_edit.text().strip() or "127.0.0.1"
        self.settings.default_port = self.port_spin.value()
        self.settings.default_scheme = self.scheme_box.currentText()
        self.settings.no_proxy = self.noproxy_edit.text().strip()
        self.settings.poll_interval_ms = self.poll_spin.value()
        self.settings.kill_before_start = self.kill_box.isChecked()
        self.settings.close_to_tray = self.tray_box.isChecked()
        self.settings.set_system_proxy = self.sysproxy_box.isChecked()
        self.accept()