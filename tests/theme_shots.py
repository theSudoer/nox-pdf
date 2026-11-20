"""Render the app in one palette: python tests/theme_shots.py <palette> <sample.pdf> <out.png>"""
import os, sys
sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
os.environ["QT_QPA_PLATFORM"] = "offscreen"
os.environ["NOXPDF_PROFILE"] = "NoxPDF-test"
os.environ["QT_QPA_FONTDIR"] = os.path.join(os.environ.get("WINDIR", r"C:\Windows"), "Fonts")
from noxpdf import theme
theme.set_palette(sys.argv[1])
from PySide6.QtWidgets import QApplication
from PySide6.QtGui import QColor
app = QApplication(sys.argv)
theme.apply(app)
from noxpdf.mainwindow import MainWindow
w = MainWindow(); w.resize(1440, 860); w.show()
w.open_path(sys.argv[2])
v = w.viewer()
for _ in range(80): app.processEvents()
ws = v.words(0)
i0 = next(i for i, x in enumerate(ws) if x[4] == "quick"); i1 = next(i for i, x in enumerate(ws) if x[4] == "fox")
v.set_selection((0, i0), (0, i1))
w.tool_actions["highlight"].setChecked(True); w.tool_name = "highlight"; w._update_style_buttons()
v.go_to(0)
for _ in range(80): app.processEvents()
w.grab().save(sys.argv[3])
w.tab().d.set_dirty(False)
