"""Light-weight shared settings (no PDF engine import)."""
from PySide6.QtCore import QObject, Signal
from PySide6.QtGui import QColor

ZOOM_UNIT = 96 / 72  # "100 %" means real size on a 96-dpi screen


class ToolSettings(QObject):
    changed = Signal()
    DEFAULT_COLORS = {"highlight": "#ffd84d", "underline": "#3aa0ff", "strike": "#ff4d4d", "draw": "#ff4d4d",
                      "shape": "#ff4d4d", "text": "#111111", "note": "#ffd84d"}
    GROUP = {"rect": "shape", "ellipse": "shape", "arrow": "shape", "add_text": "text", "edit_text": "text"}

    def __init__(self):
        super().__init__()
        self.colors = {k: QColor(v) for k, v in self.DEFAULT_COLORS.items()}
        self.width = 2.0
        self.font_size = 12

    def group(self, tool):
        return self.GROUP.get(tool, tool)

    def color(self, tool) -> QColor:
        return self.colors.get(self.group(tool), QColor("#ff4d4d"))

    def set_color(self, tool, c: QColor):
        g = self.group(tool)
        if g in self.colors:
            self.colors[g] = QColor(c)
            self.changed.emit()
