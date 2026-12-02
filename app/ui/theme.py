"""主题：暗色 / 亮色两套调色板 + QSS 生成。

模块级颜色常量（theme.OK、theme.TEXT ...）会在 set_theme() 时被就地更新，
所以控件里直接引用 theme.XXX 就能跟随主题变化，无需重启。
"""
from __future__ import annotations

import winreg

DARK = dict(
    BG="#0e1117", SURFACE="#161b24", SURFACE_2="#1c2230",
    CARD_ACTIVE="#171d2b", CARD_DISABLED="#13161d",
    BORDER="#252d3c", BORDER_HOVER="#3a4761",
    TEXT="#e6ecf5", TEXT_DIM="#8b97ab", TEXT_FAINT="#5c6779",
    ACCENT="#4f8cff", ACCENT_HOVER="#639bff", ACCENT_PRESSED="#3f7aeb",
    ACCENT_FG="#ffffff",
    BTN_HOVER="#232c3d", BTN_PRESSED="#1a2130",
    BTN_DISABLED_BG="#14171f", BTN_DISABLED_BORDER="#1e242f",
    DANGER_BORDER="#4a2a30", DANGER_TEXT="#ff8a8f", DANGER_HOVER_BG="#2a1a1e",
    OK="#2ecc8f", WARN="#f5a524", ERR="#f2555a",
    LOG_BG="#0b0e13", LOG_TEXT="#9fb0c7",
    SCROLL="#252d3c", SCROLL_HOVER="#3a4761",
    LIST_HOVER="#1c2230", TOOLTIP_BG="#1c2230",
)

LIGHT = dict(
    BG="#e9eef7", SURFACE="#ffffff", SURFACE_2="#f1f5fb",
    CARD_ACTIVE="#e8f1ff", CARD_DISABLED="#f4f7fb",
    BORDER="#d5ddec", BORDER_HOVER="#aebdd4",
    TEXT="#16202f", TEXT_DIM="#5a6879", TEXT_FAINT="#8e9bb0",
    ACCENT="#2f6df6", ACCENT_HOVER="#4a82ff", ACCENT_PRESSED="#2559d0",
    ACCENT_FG="#ffffff",
    BTN_HOVER="#e4ebf7", BTN_PRESSED="#d6e0f1",
    BTN_DISABLED_BG="#f5f7fb", BTN_DISABLED_BORDER="#e6ebf3",
    DANGER_BORDER="#f0c3c5", DANGER_TEXT="#c13238", DANGER_HOVER_BG="#fdecea",
    OK="#0f9d63", WARN="#b07208", ERR="#d0343a",
    LOG_BG="#fbfcff", LOG_TEXT="#39445a",
    SCROLL="#ced7e4", SCROLL_HOVER="#aebccf",
    LIST_HOVER="#eef2f8", TOOLTIP_BG="#ffffff",
)

PALETTES = {"dark": DARK, "light": LIGHT}
MODES = ("dark", "light", "system")

FONT_FAMILY = '"Microsoft YaHei UI", "Microsoft YaHei", "Segoe UI", sans-serif'
MONO = '"Cascadia Mono", "Consolas", monospace'

_current = "dark"
globals().update(DARK)


# --------------------------------------------------------------------------
# 主题切换
# --------------------------------------------------------------------------
def detect_system() -> str:
    """读 Windows「应用模式」设置，默认按暗色处理。"""
    try:
        key = r"Software\Microsoft\Windows\CurrentVersion\Themes\Personalize"
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, key) as h:
            light, _ = winreg.QueryValueEx(h, "AppsUseLightTheme")
            return "light" if light else "dark"
    except Exception:  # noqa: BLE001
        return "dark"


def resolve(mode: str) -> str:
    """把 dark / light / system 解析成具体主题。"""
    if mode in PALETTES:
        return mode
    return detect_system()


def set_theme(mode: str) -> str:
    """切换主题，返回实际生效的主题名。"""
    global _current
    name = resolve(mode)
    _current = name
    globals().update(PALETTES[name])
    return name


def current() -> str:
    return _current


def state_color(state: str) -> str:
    return {
        "running": OK,
        "starting": ACCENT,
        "error": ERR,
        "idle": TEXT_FAINT,
    }.get(state, TEXT_FAINT)


# --------------------------------------------------------------------------
# QSS
# --------------------------------------------------------------------------
TEMPLATE = """
* {{
    font-family: {FONT_FAMILY};
    font-size: 13px;
    color: {TEXT};
    outline: none;
}}

QWidget#Root {{
    background: {BG};
}}

QScrollArea, QScrollArea > QWidget > QWidget {{
    background: transparent;
    border: none;
}}

QScrollBar:vertical {{
    background: transparent;
    width: 10px;
    margin: 2px;
}}
QScrollBar::handle:vertical {{
    background: {SCROLL};
    border-radius: 4px;
    min-height: 40px;
}}
QScrollBar::handle:vertical:hover {{
    background: {SCROLL_HOVER};
}}
QScrollBar::add-line:vertical, QScrollBar::sub-line:vertical,
QScrollBar::add-page:vertical, QScrollBar::sub-page:vertical {{
    background: none;
    height: 0;
}}
QScrollBar:horizontal {{
    background: transparent;
    height: 10px;
    margin: 2px;
}}
QScrollBar::handle:horizontal {{
    background: {SCROLL};
    border-radius: 4px;
    min-width: 40px;
}}

/* ---------- 卡片 ---------- */
QFrame#Card {{
    background: {SURFACE};
    border: 1px solid {BORDER};
    border-radius: 14px;
}}
QFrame#Card[active="true"] {{
    border: 1px solid {ACCENT};
    background: {CARD_ACTIVE};
}}
QFrame#Card[disabled="true"] {{
    background: {CARD_DISABLED};
}}

QLabel#AppName {{
    font-size: 15px;
    font-weight: 600;
    color: {TEXT};
}}
QLabel#AppPath {{
    font-size: 11px;
    color: {TEXT_FAINT};
}}
QLabel#Hint {{
    font-size: 11px;
    color: {TEXT_DIM};
}}
QLabel#SectionTitle {{
    font-size: 18px;
    font-weight: 700;
    color: {TEXT};
}}
QLabel#SectionSub {{
    font-size: 12px;
    color: {TEXT_DIM};
}}
QLabel#StatusText {{
    font-size: 12px;
    color: {TEXT_DIM};
}}
QLabel#PortBadge {{
    background: {SURFACE_2};
    border: 1px solid {BORDER};
    border-radius: 9px;
    padding: 2px 8px;
    font-family: {MONO};
    font-size: 11px;
    color: {TEXT_DIM};
}}

/* ---------- 按钮 ---------- */
QPushButton {{
    background: {SURFACE_2};
    border: 1px solid {BORDER};
    border-radius: 9px;
    padding: 6px 14px;
    color: {TEXT};
}}
QPushButton:hover {{
    background: {BTN_HOVER};
    border-color: {BORDER_HOVER};
}}
QPushButton:pressed {{
    background: {BTN_PRESSED};
}}
QPushButton:disabled {{
    color: {TEXT_FAINT};
    background: {BTN_DISABLED_BG};
    border-color: {BTN_DISABLED_BORDER};
}}

QPushButton#Primary {{
    background: {ACCENT};
    border: 1px solid {ACCENT};
    color: {ACCENT_FG};
    font-weight: 600;
}}
QPushButton#Primary:hover {{
    background: {ACCENT_HOVER};
    border-color: {ACCENT_HOVER};
}}
QPushButton#Primary:pressed {{
    background: {ACCENT_PRESSED};
}}
QPushButton#Primary:disabled {{
    background: {BTN_DISABLED_BG};
    border-color: {BTN_DISABLED_BORDER};
    color: {TEXT_FAINT};
}}
QPushButton#Danger {{
    background: transparent;
    border: 1px solid {DANGER_BORDER};
    color: {DANGER_TEXT};
}}
QPushButton#Danger:hover {{
    background: {DANGER_HOVER_BG};
    border-color: {ERR};
}}
QPushButton#Ghost {{
    background: transparent;
    border: 1px solid transparent;
    color: {TEXT};
    padding: 4px 8px;
}}
QPushButton#Ghost:hover {{
    background: {SURFACE_2};
    color: {TEXT};
    border-color: {BORDER};
}}
QPushButton#IconBtn {{
    background: transparent;
    border: 1px solid transparent;
    padding: 4px;
    border-radius: 8px;
    color: {TEXT_DIM};
    font-size: 15px;
}}
QPushButton#IconBtn:hover {{
    background: {SURFACE_2};
    color: {TEXT};
}}
QPushButton#Seg {{
    background: {SURFACE_2};
    border: 1px solid {BORDER};
    border-radius: 8px;
    padding: 5px 14px;
    color: {TEXT_DIM};
}}
QPushButton#Seg:checked {{
    background: {ACCENT};
    border-color: {ACCENT};
    color: {ACCENT_FG};
    font-weight: 600;
}}

/* ---------- 输入 ---------- */
QLineEdit, QSpinBox, QComboBox, QPlainTextEdit, QTextEdit {{
    background: {SURFACE_2};
    border: 1px solid {BORDER};
    border-radius: 8px;
    padding: 6px 10px;
    selection-background-color: {ACCENT};
    selection-color: {ACCENT_FG};
}}
QLineEdit:focus, QSpinBox:focus, QComboBox:focus, QPlainTextEdit:focus {{
    border-color: {ACCENT};
}}
QLineEdit:disabled, QSpinBox:disabled, QComboBox:disabled {{
    color: {TEXT_FAINT};
}}
QSpinBox {{
    padding: 6px 8px;
}}
QSpinBox::up-button, QSpinBox::down-button {{
    width: 0px;
    height: 0px;
    border: none;
    background: transparent;
}}
QSpinBox::up-arrow, QSpinBox::down-arrow {{
    width: 0px;
    height: 0px;
    image: none;
    border: none;
}}
QComboBox::drop-down {{
    border: none;
    width: 20px;
}}
QComboBox::down-arrow {{
    image: none;
    border-left: 4px solid transparent;
    border-right: 4px solid transparent;
    border-top: 5px solid {TEXT_DIM};
    margin-right: 6px;
}}
QComboBox QAbstractItemView {{
    background: {SURFACE};
    border: 1px solid {BORDER};
    border-radius: 8px;
    selection-background-color: {ACCENT};
    selection-color: {ACCENT_FG};
    padding: 4px;
}}

QCheckBox {{
    spacing: 7px;
    color: {TEXT};
}}
QCheckBox::indicator {{
    width: 16px;
    height: 16px;
    border-radius: 5px;
    border: 1px solid {BORDER_HOVER};
    background: {SURFACE_2};
}}
QCheckBox::indicator:checked {{
    background: {ACCENT};
    border-color: {ACCENT};
}}
QCheckBox::indicator:hover {{
    border-color: {ACCENT};
}}

QToolTip {{
    background: {TOOLTIP_BG};
    color: {TEXT};
    border: 1px solid {BORDER_HOVER};
    border-radius: 6px;
    padding: 4px 8px;
}}

QHeaderView::section {{
    background: {SURFACE_2};
}}

QPlainTextEdit#Log {{
    background: {LOG_BG};
    border: 1px solid {BORDER};
    border-radius: 10px;
    font-family: {MONO};
    font-size: 12px;
    color: {LOG_TEXT};
    padding: 8px;
}}

QListWidget {{
    background: {SURFACE};
    border: 1px solid {BORDER};
    border-radius: 10px;
    padding: 6px;
    color: {TEXT};
}}
QListWidget::item {{
    padding: 9px 10px;
    border-radius: 8px;
    color: {TEXT};
}}
QListWidget::item:selected {{
    background: {ACCENT};
    color: {ACCENT_FG};
}}
QListWidget::item:hover {{
    background: {LIST_HOVER};
}}

QMenu {{
    background: {SURFACE};
    border: 1px solid {BORDER};
    border-radius: 10px;
    padding: 6px;
}}
QMenu::item {{
    padding: 6px 22px 6px 12px;
    border-radius: 6px;
    color: {TEXT};
}}
QMenu::item:selected {{
    background: {ACCENT};
    color: {ACCENT_FG};
}}
QMenu::separator {{
    height: 1px;
    background: {BORDER};
    margin: 5px 8px;
}}

QDialog {{
    background: {BG};
}}

QFrame#Divider {{
    background: {BORDER};
    max-height: 1px;
    border: none;
}}

QFrame#Header {{
    background: {SURFACE};
    border: 1px solid {BORDER};
    border-radius: 14px;
}}

QMessageBox {{
    background: {SURFACE};
}}
"""


def build_qss() -> str:
    palette = dict(PALETTES[_current])
    palette["FONT_FAMILY"] = FONT_FAMILY
    palette["MONO"] = MONO
    return TEMPLATE.format(**palette)


# 兼容旧引用
def __getattr__(name: str):
    if name == "QSS":
        return build_qss()
    raise AttributeError(name)