"""Dark theme: palette, stylesheet and Windows dark title bar."""
import ctypes
import sys

from PySide6.QtGui import QColor, QPalette

PALETTES = {
    "graphite": dict(BG="#1b1c1f", SURFACE="#222327", SURFACE2="#2b2d32", HOVER="#33353b", BORDER="#34363c",
                     TEXT="#e4e5e7", MUTED="#8d919a", ACCENT="#6c8cff", ACCENT_DIM="#3d4f8f", CANVAS="#141518"),
    "midnight": dict(BG="#0f1117", SURFACE="#151823", SURFACE2="#1d2130", HOVER="#252a3b", BORDER="#262b3a",
                     TEXT="#e3e6f0", MUTED="#8288a0", ACCENT="#9b87ff", ACCENT_DIM="#463c86", CANVAS="#0a0c11"),
    "ember":    dict(BG="#1c1a19", SURFACE="#242120", SURFACE2="#2e2a28", HOVER="#38332f", BORDER="#3a3431",
                     TEXT="#ece6e2", MUTED="#9a908a", ACCENT="#ff5f4f", ACCENT_DIM="#7a2e27", CANVAS="#141211"),
    "oled":     dict(BG="#000000", SURFACE="#0b0b0c", SURFACE2="#161618", HOVER="#1f1f22", BORDER="#232326",
                     TEXT="#ededee", MUTED="#7d7d85", ACCENT="#2dd4bf", ACCENT_DIM="#14574f", CANVAS="#050505"),
}
CURRENT = "graphite"
DANGER = "#ff6b6b"
BG = SURFACE = SURFACE2 = HOVER = BORDER = TEXT = MUTED = ACCENT = ACCENT_DIM = CANVAS = ""


def set_palette(name):
    """Switch palette. Must run before any widget is created."""
    global CURRENT
    CURRENT = name if name in PALETTES else "graphite"
    globals().update(PALETTES[CURRENT])


set_palette(CURRENT)


def build_qss():
    from PySide6.QtGui import QColor as _C
    accent_hover = _C(ACCENT).lighter(115).name()
    return f"""
* {{ font-size: 13px; color: {TEXT}; }}
QMainWindow, QDialog, QWidget#root {{ background: {BG}; }}
QToolTip {{ background: {SURFACE2}; color: {TEXT}; border: 1px solid {BORDER}; padding: 4px 6px; border-radius: 4px; }}

QMenuBar {{ background: {BG}; border: none; padding: 2px 4px; }}
QMenuBar::item {{ background: transparent; padding: 4px 10px; border-radius: 4px; color: {MUTED}; }}
QMenuBar::item:selected {{ background: {HOVER}; color: {TEXT}; }}
QMenu {{ background: {SURFACE}; border: 1px solid {BORDER}; padding: 4px; border-radius: 6px; }}
QMenu::item {{ padding: 6px 28px 6px 12px; border-radius: 4px; }}
QMenu::item:selected {{ background: {HOVER}; }}
QMenu::item:disabled {{ color: {MUTED}; }}
QMenu::separator {{ height: 1px; background: {BORDER}; margin: 4px 6px; }}
QMenu::icon {{ padding-left: 8px; }}

QToolBar {{ background: {SURFACE}; border: none; border-bottom: 1px solid {BORDER}; padding: 4px 6px; spacing: 2px; }}
QToolBar::separator {{ background: {BORDER}; width: 1px; margin: 6px 6px; }}
QToolButton {{ background: transparent; border: 1px solid transparent; border-radius: 6px; padding: 5px; }}
QToolButton:hover {{ background: {HOVER}; }}
QToolButton:pressed {{ background: {SURFACE2}; }}
QToolButton:checked {{ background: {ACCENT_DIM}; border: 1px solid {ACCENT}; }}
QToolButton::menu-indicator {{ image: none; }}
QToolButton#qt_toolbar_ext_button {{ padding: 2px; }}

QTabBar {{ background: {BG}; }}
QTabBar::tab {{ background: transparent; color: {MUTED}; padding: 7px 14px; margin: 4px 2px 0 2px; border-top-left-radius: 6px; border-top-right-radius: 6px; max-width: 260px; }}
QTabBar::tab:selected {{ background: {SURFACE}; color: {TEXT}; }}
QTabBar::tab:hover:!selected {{ background: {SURFACE2}; color: {TEXT}; }}
QTabBar::close-button {{ subcontrol-position: right; }}

QLineEdit, QSpinBox, QDoubleSpinBox, QComboBox, QPlainTextEdit, QTextEdit {{
    background: {BG}; border: 1px solid {BORDER}; border-radius: 6px; padding: 4px 8px; selection-background-color: {ACCENT_DIM};
}}
QLineEdit:focus, QSpinBox:focus, QComboBox:focus, QPlainTextEdit:focus, QTextEdit:focus {{ border: 1px solid {ACCENT}; }}
QSpinBox::up-button, QSpinBox::down-button {{ width: 0; border: none; }}
QComboBox::drop-down {{ border: none; width: 18px; }}
QComboBox QAbstractItemView {{ background: {SURFACE}; border: 1px solid {BORDER}; selection-background-color: {HOVER}; outline: none; }}

QPushButton {{ background: {SURFACE2}; border: 1px solid {BORDER}; border-radius: 6px; padding: 6px 14px; }}
QPushButton:hover {{ background: {HOVER}; }}
QPushButton:default, QPushButton#primary {{ background: {ACCENT}; border: 1px solid {ACCENT}; color: #0e1220; font-weight: 600; }}
QPushButton:default:hover, QPushButton#primary:hover {{ background: {accent_hover}; }}
QPushButton:disabled {{ color: {MUTED}; }}

QCheckBox, QRadioButton {{ spacing: 8px; }}
QGroupBox {{ border: 1px solid {BORDER}; border-radius: 8px; margin-top: 14px; padding: 10px; }}
QGroupBox::title {{ subcontrol-origin: margin; left: 10px; color: {MUTED}; }}

QListWidget, QTreeWidget {{ background: {BG}; border: 1px solid {BORDER}; border-radius: 6px; outline: none; }}
QListWidget::item {{ border-radius: 4px; padding: 4px; }}
QListWidget::item:selected {{ background: {ACCENT_DIM}; }}
QListWidget::item:hover:!selected {{ background: {SURFACE2}; }}
QListWidget#thumbs {{ background: {SURFACE}; border: none; border-right: 1px solid {BORDER}; border-radius: 0; }}
QListWidget#thumbs::item {{ background: transparent; }}
QListWidget#thumbs::item:selected {{ background: transparent; }}

QScrollBar:vertical {{ background: transparent; width: 11px; margin: 0; }}
QScrollBar:horizontal {{ background: transparent; height: 11px; margin: 0; }}
QScrollBar::handle {{ background: #3c3f46; border-radius: 4px; min-height: 30px; min-width: 30px; margin: 2px; }}
QScrollBar::handle:hover {{ background: #50535b; }}
QScrollBar::add-line, QScrollBar::sub-line, QScrollBar::add-page, QScrollBar::sub-page {{ background: none; border: none; height: 0; width: 0; }}

QSplitter::handle {{ background: {BORDER}; }}
QProgressBar {{ background: {BG}; border: 1px solid {BORDER}; border-radius: 4px; height: 6px; text-align: center; }}
QProgressBar::chunk {{ background: {ACCENT}; border-radius: 3px; }}
QLabel#muted {{ color: {MUTED}; }}
QLabel#h1 {{ font-size: 26px; font-weight: 600; }}
QLabel#toast {{ background: {SURFACE2}; border: 1px solid {BORDER}; border-radius: 8px; padding: 8px 14px; }}
QFrame#card {{ background: {SURFACE}; border: 1px solid {BORDER}; border-radius: 10px; }}
QPushButton#link {{ background: transparent; border: none; text-align: left; padding: 6px 8px; color: {TEXT}; }}
QPushButton#link:hover {{ background: {SURFACE2}; }}
"""


def apply(app):
    app.setStyle("Fusion")
    from PySide6.QtGui import QFont
    app.setFont(QFont("Segoe UI"))  # set once here: a font-family in QSS triggers a slow font scan
    p = QPalette()
    for role, col in [
        (QPalette.Window, BG), (QPalette.WindowText, TEXT), (QPalette.Base, BG),
        (QPalette.AlternateBase, SURFACE), (QPalette.Text, TEXT), (QPalette.Button, SURFACE2),
        (QPalette.ButtonText, TEXT), (QPalette.Highlight, ACCENT), (QPalette.HighlightedText, "#0e1220"),
        (QPalette.ToolTipBase, SURFACE2), (QPalette.ToolTipText, TEXT), (QPalette.PlaceholderText, MUTED),
        (QPalette.Link, ACCENT),
    ]:
        p.setColor(role, QColor(col))
    p.setColor(QPalette.Disabled, QPalette.Text, QColor(MUTED))
    p.setColor(QPalette.Disabled, QPalette.ButtonText, QColor(MUTED))
    p.setColor(QPalette.Disabled, QPalette.WindowText, QColor(MUTED))
    app.setPalette(p)
    app.setStyleSheet(build_qss())


def dark_titlebar(widget):
    """Ask DWM for a dark title bar (Windows 10 1809+/11)."""
    if sys.platform != "win32":
        return
    try:
        hwnd = int(widget.winId())
        val = ctypes.c_int(1)
        for attr in (20, 19):  # DWMWA_USE_IMMERSIVE_DARK_MODE (new, old)
            if ctypes.windll.dwmapi.DwmSetWindowAttribute(hwnd, attr, ctypes.byref(val), 4) == 0:
                break
        # Caption colour to match the menu bar (Windows 11 only, ignored elsewhere)
        c = QColor(BG)
        col = ctypes.c_int(c.red() | (c.green() << 8) | (c.blue() << 16))  # COLORREF is BGR
        ctypes.windll.dwmapi.DwmSetWindowAttribute(hwnd, 35, ctypes.byref(col), 4)
    except Exception:
        pass
