"""Small dialogs: prompts, forms, signature pad, merge list."""
import os
import re
import time

from PySide6.QtCore import QBuffer, QByteArray, QIODevice, QPointF, QRectF, Qt
from PySide6.QtGui import QColor, QFont, QFontDatabase, QImage, QPainter, QPainterPath, QPen
from PySide6.QtWidgets import (QAbstractItemView, QCheckBox, QComboBox, QDialog, QDialogButtonBox,
                               QDoubleSpinBox, QFileDialog, QFormLayout, QHBoxLayout, QLabel, QLineEdit,
                               QListWidget, QListWidgetItem, QPlainTextEdit, QPushButton, QSpinBox,
                               QTabWidget, QVBoxLayout, QWidget)

from .paths import signatures_dir


def _buttons(dlg, ok_text="OK"):
    bb = QDialogButtonBox(QDialogButtonBox.Ok | QDialogButtonBox.Cancel)
    bb.button(QDialogButtonBox.Ok).setText(ok_text)
    bb.button(QDialogButtonBox.Ok).setDefault(True)
    bb.accepted.connect(dlg.accept)
    bb.rejected.connect(dlg.reject)
    return bb


def _dark(dlg):
    from .theme import dark_titlebar
    dark_titlebar(dlg)


def text_prompt(parent, title, text="", label=None):
    d = QDialog(parent)
    d.setWindowTitle(title)
    lay = QVBoxLayout(d)
    if label:
        lay.addWidget(QLabel(label))
    ed = QPlainTextEdit(text)
    ed.setMinimumSize(360, 140)
    lay.addWidget(ed)
    lay.addWidget(_buttons(d))
    _dark(d)
    ed.setFocus()
    return ed.toPlainText() if d.exec() == QDialog.Accepted else None


class FormDialog(QDialog):
    """Build a simple form: fields = [(key, label, widget), ...]."""

    def __init__(self, parent, title, fields, ok_text="OK", note=None):
        super().__init__(parent)
        self.setWindowTitle(title)
        self.setMinimumWidth(380)
        lay = QVBoxLayout(self)
        lay.setSpacing(12)
        if note:
            n = QLabel(note)
            n.setObjectName("muted")
            n.setWordWrap(True)
            lay.addWidget(n)
        form = QFormLayout()
        form.setLabelAlignment(Qt.AlignRight)
        form.setSpacing(10)
        self.fields = {}
        for key, label, w in fields:
            form.addRow(label, w)
            self.fields[key] = w
        lay.addLayout(form)
        lay.addWidget(_buttons(self, ok_text))
        _dark(self)

    def values(self):
        out = {}
        for k, w in self.fields.items():
            if isinstance(w, QLineEdit):
                out[k] = w.text()
            elif isinstance(w, (QSpinBox, QDoubleSpinBox)):
                out[k] = w.value()
            elif isinstance(w, QComboBox):
                out[k] = w.currentData() if w.currentData() is not None else w.currentText()
            elif isinstance(w, QCheckBox):
                out[k] = w.isChecked()
            elif isinstance(w, QPlainTextEdit):
                out[k] = w.toPlainText()
        return out


def spin(lo, hi, val, suffix="", dbl=False, step=1):
    s = QDoubleSpinBox() if dbl else QSpinBox()
    s.setRange(lo, hi)
    s.setValue(val)
    if suffix:
        s.setSuffix(suffix)
    s.setSingleStep(step)
    return s


def combo(items):
    c = QComboBox()
    for it in items:
        if isinstance(it, tuple):
            c.addItem(it[0], it[1])
        else:
            c.addItem(it, it)
    return c


def line(text="", placeholder="", password=False):
    e = QLineEdit(text)
    e.setPlaceholderText(placeholder)
    if password:
        e.setEchoMode(QLineEdit.Password)
    return e


def parse_ranges(text, n):
    """'1-3, 5, 8-' -> [0,1,2,4,7..n-1] (1-based input)."""
    out = []
    text = (text or "").strip()
    if not text:
        return list(range(n))
    for part in re.split(r"[,;\s]+", text):
        if not part:
            continue
        m = re.fullmatch(r"(\d*)\s*-\s*(\d*)", part)
        if m:
            a = int(m.group(1)) if m.group(1) else 1
            b = int(m.group(2)) if m.group(2) else n
        elif part.isdigit():
            a = b = int(part)
        else:
            raise ValueError(f"Bad page range: {part}")
        if not (1 <= a <= n and 1 <= b <= n):
            raise ValueError(f"Pages must be between 1 and {n}: {part}")
        out.extend(range(a - 1, b) if a <= b else range(a - 1, b - 2, -1))
    return out


# ------------------------------------------------------------------ signatures
class SignaturePad(QWidget):
    def __init__(self):
        super().__init__()
        self.setMinimumSize(480, 180)
        self.strokes = []
        self.color = QColor("#10131a")
        self.setCursor(Qt.CrossCursor)

    def clear(self):
        self.strokes = []
        self.update()

    def mousePressEvent(self, e):
        self.strokes.append([e.position()])
        self.update()

    def mouseMoveEvent(self, e):
        if self.strokes and e.buttons() & Qt.LeftButton:
            self.strokes[-1].append(e.position())
            self.update()

    def _path(self):
        path = QPainterPath()
        for s in self.strokes:
            path.moveTo(s[0])
            if len(s) == 1:
                path.lineTo(s[0] + QPointF(0.1, 0.1))
            # quadratic smoothing through midpoints
            for i in range(1, len(s)):
                mid = (s[i - 1] + s[i]) / 2
                path.quadTo(s[i - 1], mid)
            path.lineTo(s[-1])
        return path

    def paintEvent(self, e):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        p.fillRect(self.rect(), QColor("#f4f5f7"))
        p.setPen(QPen(QColor("#c9ccd3"), 1, Qt.DashLine))
        y = self.height() * 0.75
        p.drawLine(20, int(y), self.width() - 20, int(y))
        p.setPen(QPen(self.color, 2.6, Qt.SolidLine, Qt.RoundCap, Qt.RoundJoin))
        p.drawPath(self._path())

    def render_image(self):
        if not self.strokes:
            return None
        path = self._path()
        b = path.boundingRect().adjusted(-4, -4, 4, 4)
        scale = 3
        img = QImage(int(b.width() * scale), int(b.height() * scale), QImage.Format_ARGB32_Premultiplied)
        img.fill(Qt.transparent)
        p = QPainter(img)
        p.setRenderHint(QPainter.Antialiasing)
        p.scale(scale, scale)
        p.translate(-b.topLeft())
        p.setPen(QPen(self.color, 2.6, Qt.SolidLine, Qt.RoundCap, Qt.RoundJoin))
        p.drawPath(path)
        p.end()
        return img


SCRIPT_FONTS = ["Segoe Script", "Ink Free", "Lucida Handwriting", "Brush Script MT", "Segoe Print", "Mistral"]


class SignatureDialog(QDialog):
    def __init__(self, parent=None):
        super().__init__(parent)
        self.setWindowTitle("New signature")
        lay = QVBoxLayout(self)
        self.tabs = QTabWidget()
        # draw
        self.pad = SignaturePad()
        dw = QWidget()
        dl = QVBoxLayout(dw)
        dl.addWidget(self.pad)
        clr = QPushButton("Clear")
        clr.clicked.connect(self.pad.clear)
        dl.addWidget(clr, 0, Qt.AlignRight)
        self.tabs.addTab(dw, "Draw")
        # type
        tw = QWidget()
        tl = QFormLayout(tw)
        self.name = QLineEdit()
        self.name.setPlaceholderText("Your name")
        fams = set(QFontDatabase.families())
        self.font = QComboBox()
        for f in SCRIPT_FONTS:
            if f in fams:
                self.font.addItem(f)
        if not self.font.count():
            self.font.addItem("Georgia")
        self.preview = QLabel()
        self.preview.setMinimumHeight(110)
        self.preview.setAlignment(Qt.AlignCenter)
        self.preview.setStyleSheet("background:#f4f5f7; border-radius:6px; color:#10131a;")
        self.name.textChanged.connect(self._preview)
        self.font.currentTextChanged.connect(self._preview)
        tl.addRow("Name", self.name)
        tl.addRow("Style", self.font)
        tl.addRow(self.preview)
        self.tabs.addTab(tw, "Type")
        lay.addWidget(self.tabs)
        row = QHBoxLayout()
        row.addWidget(QLabel("Ink"))
        self.ink = combo([("Black", "#10131a"), ("Blue", "#1a3fb0")])
        self.ink.currentIndexChanged.connect(self._ink)
        row.addWidget(self.ink)
        row.addStretch()
        lay.addLayout(row)
        lay.addWidget(_buttons(self, "Save signature"))
        _dark(self)

    def _ink(self):
        self.pad.color = QColor(self.ink.currentData())
        self.pad.update()
        self.preview.setStyleSheet(f"background:#f4f5f7; border-radius:6px; color:{self.ink.currentData()};")
        self._preview()

    def _preview(self):
        f = QFont(self.font.currentText(), 30)
        self.preview.setFont(f)
        self.preview.setText(self.name.text())

    def _typed_image(self):
        text = self.name.text().strip()
        if not text:
            return None
        f = QFont(self.font.currentText())
        f.setPixelSize(140)
        from PySide6.QtGui import QFontMetrics
        fm = QFontMetrics(f)
        w, h = fm.horizontalAdvance(text) + 40, fm.height() + 20
        img = QImage(w, h, QImage.Format_ARGB32_Premultiplied)
        img.fill(Qt.transparent)
        p = QPainter(img)
        p.setRenderHint(QPainter.Antialiasing)
        p.setRenderHint(QPainter.TextAntialiasing)
        p.setFont(f)
        p.setPen(QColor(self.ink.currentData()))
        p.drawText(QRectF(0, 0, w, h), Qt.AlignCenter, text)
        p.end()
        return img

    def image(self):
        return self.pad.render_image() if self.tabs.currentIndex() == 0 else self._typed_image()


def png_bytes(img: QImage) -> bytes:
    ba = QByteArray()
    buf = QBuffer(ba)
    buf.open(QIODevice.WriteOnly)
    img.save(buf, "PNG")
    return bytes(ba)


def saved_signatures():
    d = signatures_dir()
    return sorted((os.path.join(d, f) for f in os.listdir(d) if f.lower().endswith(".png")), key=os.path.getmtime)


def create_signature(parent):
    dlg = SignatureDialog(parent)
    if dlg.exec() != QDialog.Accepted:
        return None
    img = dlg.image()
    if img is None or img.isNull():
        return None
    path = os.path.join(signatures_dir(), f"sig_{int(time.time() * 1000)}.png")
    img.save(path, "PNG")
    return path


# ------------------------------------------------------------------ merge list
class FileListDialog(QDialog):
    """Ordered list of files, used for Merge / Combine."""

    def __init__(self, parent, title, filters, ok_text="Combine"):
        super().__init__(parent)
        self.setWindowTitle(title)
        self.resize(560, 420)
        self.filters = filters
        lay = QVBoxLayout(self)
        hint = QLabel("Drag to reorder. PDFs, Word, Excel, PowerPoint, images and more are accepted.")
        hint.setObjectName("muted")
        lay.addWidget(hint)
        self.list = QListWidget()
        self.list.setDragDropMode(QAbstractItemView.InternalMove)
        self.list.setSelectionMode(QAbstractItemView.ExtendedSelection)
        lay.addWidget(self.list, 1)
        row = QHBoxLayout()
        for text, fn in (("Add files...", self.add), ("Remove", self.remove), ("Up", lambda: self.shift(-1)),
                         ("Down", lambda: self.shift(1))):
            b = QPushButton(text)
            b.clicked.connect(fn)
            row.addWidget(b)
        row.addStretch()
        lay.addLayout(row)
        lay.addWidget(_buttons(self, ok_text))
        _dark(self)

    def add_paths(self, paths):
        for p in paths:
            it = QListWidgetItem(os.path.basename(p))
            it.setData(Qt.UserRole, p)
            it.setToolTip(p)
            self.list.addItem(it)

    def add(self):
        paths, _ = QFileDialog.getOpenFileNames(self, "Add files", "", self.filters)
        self.add_paths(paths)

    def remove(self):
        for it in self.list.selectedItems():
            self.list.takeItem(self.list.row(it))

    def shift(self, d):
        r = self.list.currentRow()
        if r < 0 or not (0 <= r + d < self.list.count()):
            return
        it = self.list.takeItem(r)
        self.list.insertItem(r + d, it)
        self.list.setCurrentRow(r + d)

    def paths(self):
        return [self.list.item(i).data(Qt.UserRole) for i in range(self.list.count())]
