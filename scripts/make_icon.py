"""Draw the app icon with Qt and save assets/icon.png + assets/icon.ico."""
import os, sys
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
from PySide6.QtCore import QPointF, QRectF, Qt
from PySide6.QtGui import QColor, QGuiApplication, QImage, QLinearGradient, QPainter, QPainterPath, QPen
from PIL import Image

app = QGuiApplication(sys.argv)
root = os.path.join(os.path.dirname(__file__), "..", "assets")
S = 512
img = QImage(S, S, QImage.Format_ARGB32_Premultiplied)
img.fill(Qt.transparent)
p = QPainter(img)
p.setRenderHint(QPainter.Antialiasing)
g = QLinearGradient(0, 0, S, S)
g.setColorAt(0, QColor("#2c2f37")); g.setColorAt(1, QColor("#16171b"))
p.setBrush(g); p.setPen(Qt.NoPen)
p.drawRoundedRect(QRectF(16, 16, S - 32, S - 32), 112, 112)
# page with folded corner
x0, y0, w, h, f = 138, 96, 236, 320, 70
page = QPainterPath(); page.moveTo(x0, y0); page.lineTo(x0 + w - f, y0); page.lineTo(x0 + w, y0 + f)
page.lineTo(x0 + w, y0 + h); page.lineTo(x0, y0 + h); page.closeSubpath()
p.setBrush(QColor("#eef0f4")); p.drawPath(page)
fold = QPainterPath(); fold.moveTo(x0 + w - f, y0); fold.lineTo(x0 + w - f, y0 + f); fold.lineTo(x0 + w, y0 + f); fold.closeSubpath()
p.setBrush(QColor("#b9bfcc")); p.drawPath(fold)
# text lines
p.setBrush(QColor("#c4c9d4"))
for i, lw in enumerate((150, 170, 120)):
    p.drawRoundedRect(QRectF(x0 + 34, y0 + 120 + i * 40, lw, 14), 7, 7)
# accent highlight bar + pen stroke
p.setBrush(QColor("#6c8cff"))
p.drawRoundedRect(QRectF(x0 + 30, y0 + 72, 130, 24), 8, 8)
p.setPen(QPen(QColor("#6c8cff"), 22, Qt.SolidLine, Qt.RoundCap, Qt.RoundJoin))
path = QPainterPath(QPointF(300, 410)); path.cubicTo(330, 360, 360, 430, 400, 370)
p.setBrush(Qt.NoBrush); p.drawPath(path)
p.end()
png = os.path.join(root, "icon.png")
img.save(png)
Image.open(png).save(os.path.join(root, "icon.ico"), sizes=[(16, 16), (24, 24), (32, 32), (48, 48), (64, 64), (128, 128), (256, 256)])
print("icon written")
