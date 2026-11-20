"""Page thumbnails: navigation, drag-to-reorder, multi-select page operations."""
import pymupdf
from PySide6.QtCore import QPoint, QRectF, QSize, Qt, QTimer, Signal
from PySide6.QtGui import QColor, QPainter, QPen
from PySide6.QtWidgets import QAbstractItemView, QListWidget, QListWidgetItem, QStyle, QStyledItemDelegate

from . import theme
from .viewer import to_qpixmap

THUMB_W = 132


class _Delegate(QStyledItemDelegate):
    def __init__(self, panel):
        super().__init__(panel)
        self.panel = panel

    def sizeHint(self, opt, idx):
        aspect = idx.data(Qt.UserRole + 1) or 1.3
        return QSize(THUMB_W + 30, int(THUMB_W * aspect) + 38)

    def paint(self, p, opt, idx):
        p.save()
        p.setRenderHint(QPainter.Antialiasing)
        p.setRenderHint(QPainter.SmoothPixmapTransform)
        r = opt.rect
        aspect = idx.data(Qt.UserRole + 1) or 1.3
        w, h = THUMB_W, THUMB_W * aspect
        x, y = r.center().x() - w / 2, r.top() + 8
        sel = bool(opt.state & QStyle.State_Selected)
        hover = bool(opt.state & QStyle.State_MouseOver)
        if sel or hover:
            bg = QColor(theme.ACCENT_DIM if sel else theme.SURFACE2)
            p.setPen(Qt.NoPen)
            p.setBrush(bg)
            p.drawRoundedRect(QRectF(x - 8, y - 5, w + 16, h + 30), 6, 6)
        target = QRectF(x, y, w, h)
        pm = self.panel.thumb(idx.row())
        if pm is not None:
            p.drawPixmap(target, pm, QRectF(pm.rect()))
        else:
            p.fillRect(target, QColor("#e9eaee"))
        p.setPen(QPen(QColor(theme.ACCENT) if sel else QColor(theme.BORDER), 2 if sel else 1))
        p.setBrush(Qt.NoBrush)
        p.drawRect(target)
        p.setPen(QColor(theme.TEXT if sel else theme.MUTED))
        p.drawText(QRectF(r.left(), y + h + 4, r.width(), 18), Qt.AlignCenter, str(idx.row() + 1))
        p.restore()


class ThumbPanel(QListWidget):
    page_clicked = Signal(int)
    delete_requested = Signal()
    context_requested = Signal(object)  # global pos

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setObjectName("thumbs")
        self.d = None
        self._cache = {}
        self._sync = False
        self.setItemDelegate(_Delegate(self))
        self.setSelectionMode(QAbstractItemView.ExtendedSelection)
        self.setDragDropMode(QAbstractItemView.InternalMove)
        self.setDefaultDropAction(Qt.MoveAction)
        self.setVerticalScrollMode(QAbstractItemView.ScrollPerPixel)
        self.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        self.setMouseTracking(True)
        self.setFixedWidth(THUMB_W + 50)
        self.setSpacing(2)
        self._timer = QTimer(self, singleShot=True)
        self._timer.timeout.connect(self._render_some)
        self.verticalScrollBar().valueChanged.connect(lambda *_: self._timer.start(30))
        self.currentRowChanged.connect(self._row_changed)
        self.setContextMenuPolicy(Qt.CustomContextMenu)
        self.customContextMenuRequested.connect(lambda pos: self.context_requested.emit(self.mapToGlobal(pos)))

    def set_document(self, d):
        if self.d is not None:
            try:
                self.d.changed.disconnect(self._on_changed)
            except (RuntimeError, TypeError):
                pass
        self.d = d
        d.changed.connect(self._on_changed)
        self.rebuild()

    def rebuild(self):
        self._sync = True
        cur = max(self.currentRow(), 0)
        self.clear()
        self._cache.clear()
        doc = self.d.doc
        for i in range(doc.page_count):
            r = doc[i].rect
            it = QListWidgetItem()
            it.setData(Qt.UserRole, i)
            it.setData(Qt.UserRole + 1, r.height / max(r.width, 1))
            self.addItem(it)
        if self.count():
            self.setCurrentRow(min(cur, self.count() - 1))
        self._sync = False
        self._timer.start(0)

    def _on_changed(self, pages):
        if pages is None:
            if self.count() != self.d.doc.page_count:
                self.rebuild()
                return
            for i in range(self.count()):
                r = self.d.doc[i].rect
                self.item(i).setData(Qt.UserRole + 1, r.height / max(r.width, 1))
            self._cache.clear()
        else:
            for p in pages:
                self._cache.pop(p, None)
        self.viewport().update()
        self._timer.start(50)

    def thumb(self, row):
        pm = self._cache.get(row)
        if pm is None:
            self._timer.start(10)
        return pm

    def _visible_rows(self):
        vp = self.viewport().rect()
        first = self.indexAt(QPoint(5, 5)).row()
        last = self.indexAt(QPoint(5, vp.height() - 5)).row()
        if first < 0:
            first = 0
        if last < 0:
            last = self.count() - 1
        return range(max(0, first - 2), min(self.count(), last + 3))

    def _render_some(self):
        if not self.d or not self.isVisible():
            return
        doc = self.d.doc
        dpr = self.devicePixelRatioF()
        for row in self._visible_rows():
            if row in self._cache or row >= doc.page_count:
                continue
            page = doc[row]
            s = THUMB_W * dpr / max(page.rect.width, 1)
            try:
                self._cache[row] = to_qpixmap(page.get_pixmap(matrix=pymupdf.Matrix(s, s), alpha=False))
            except Exception:
                self._cache[row] = None
            self.viewport().update()
            self._timer.start(0)
            return

    def showEvent(self, e):
        super().showEvent(e)
        self._timer.start(0)

    def resizeEvent(self, e):
        super().resizeEvent(e)
        self._timer.start(30)

    def _row_changed(self, row):
        if not self._sync and row >= 0:
            self.page_clicked.emit(row)

    def set_current(self, pno):
        if pno == self.currentRow() or pno >= self.count():
            return
        self._sync = True
        self.clearSelection()
        self.setCurrentRow(pno)
        self.scrollToItem(self.item(pno), QAbstractItemView.EnsureVisible)
        self._sync = False

    def selected_pages(self):
        rows = sorted(self.row(it) for it in self.selectedItems())
        return rows or ([self.currentRow()] if self.currentRow() >= 0 else [])

    def dropEvent(self, e):
        super().dropEvent(e)
        order = [self.item(i).data(Qt.UserRole) for i in range(self.count())]
        if order != list(range(len(order))) and sorted(order) == list(range(self.d.doc.page_count)):
            with self.d.edit(None):
                self.d.doc.select(order)
        else:
            self.rebuild()

    def keyPressEvent(self, e):
        if e.key() == Qt.Key_Delete:
            self.delete_requested.emit()
            return
        super().keyPressEvent(e)
