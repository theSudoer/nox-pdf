"""Mouse tools for the viewer. Each tool translates mouse input into viewer operations."""
import pymupdf
from PySide6.QtCore import QLineF, QPointF, QRectF, Qt
from PySide6.QtGui import QColor, QImage, QPainterPath, QPen
from PySide6.QtWidgets import QGraphicsEllipseItem, QGraphicsLineItem, QGraphicsPathItem, QGraphicsRectItem

from . import theme
from .viewer import ANNOT_MOVABLE


def _drop(item):
    try:
        if item is not None and item.scene() is not None:
            item.scene().removeItem(item)
    except RuntimeError:
        pass


class Tool:
    name = ""
    cursor = Qt.ArrowCursor

    def __init__(self, v, **kw):
        self.v = v
        self.pno = None

    def activate(self): pass
    def deactivate(self): self.cancel()
    def press(self, hit, e): pass
    def move(self, e): pass
    def release(self, e): pass
    def double(self, hit, e): pass
    def key(self, e): return False
    def cancel(self): pass

    def hover(self, hit):
        pass

    def local(self, e):
        return self.v.hit(e.position(), pno=self.pno)

    @property
    def color(self) -> QColor:
        return self.v.settings.color(self.name)


class HandTool(Tool):
    name = "hand"
    cursor = Qt.OpenHandCursor


class _TextDragMixin:
    """Shared reading-order text selection by dragging."""

    def begin_text(self, hit, e):
        v = self.v
        self.start = e.position()
        self.anchor = None
        if hit and v.words(hit.pno):
            idx = v.word_at(hit.pno, hit.pdf, nearest=True)
            if idx is not None:
                self.anchor = (hit.pno, idx)
        if e.modifiers() & Qt.ShiftModifier and v.sel and self.anchor:
            a = v.sel[0]
            v.set_selection(a, self.anchor)
            self.anchor = a
        else:
            v.clear_selection()
        return self.anchor is not None

    def drag_text(self, e):
        v = self.v
        if not self.anchor or (e.position() - self.start).manhattanLength() < 4:
            return
        p = v.page_at_scene(v.mapToScene(e.position().toPoint()), clamp=True)
        if p is None:
            return
        h = v.hit(e.position(), pno=p)
        idx = v.word_at(p, h.pdf, nearest=True)
        if idx is not None:
            v.set_selection(self.anchor, (p, idx))


class SelectTool(_TextDragMixin, Tool):
    name = "select"

    def __init__(self, v, **kw):
        super().__init__(v)
        self.mode = None
        self.link = None

    def press(self, hit, e):
        v = self.v
        self.mode = None
        self.link = None
        self.start = e.position()
        if not hit:
            v.clear_selection()
            v.clear_annot_selection()
            return
        w = v.widget_at(hit.pno, hit.pdf)
        if w is not None and w.field_type != pymupdf.PDF_WIDGET_TYPE_BUTTON:
            v.clear_selection()
            v.clear_annot_selection()
            v.edit_widget(hit.pno, w)
            return
        an = v.annot_at(hit.pno, hit.pdf)
        if an:
            v.clear_selection()
            v.select_annot(hit.pno, *an)
            if an[2] in ANNOT_MOVABLE:
                self.mode = "move"
                self.pno = hit.pno
                self.d0 = hit.disp
                self.f0 = v._annot_frame.pos()
            return
        v.clear_annot_selection()
        self.link = v.link_at(hit.pno, hit.pdf)
        self.mode = "text"
        self.begin_text(hit, e)

    def move(self, e):
        v = self.v
        if self.mode == "move" and v._annot_frame is not None:
            v._annot_frame.setPos(self.f0 + (self.local(e).disp - self.d0))
        elif self.mode == "text":
            self.drag_text(e)

    def release(self, e):
        v = self.v
        if self.mode == "move" and v.annot_sel:
            d = self.local(e).disp - self.d0
            if abs(d.x()) + abs(d.y()) > 1:
                pno, xref, _t = v.annot_sel
                v.move_annot(pno, xref, d)
        elif self.mode == "text" and self.link and (e.position() - self.start).manhattanLength() < 4:
            v.follow_link(self.link)
        self.mode = None

    def double(self, hit, e):
        v = self.v
        if not hit:
            return
        an = v.annot_at(hit.pno, hit.pdf)
        if an and an[2] in (pymupdf.PDF_ANNOT_FREE_TEXT, pymupdf.PDF_ANNOT_TEXT):
            v.edit_annot_text(hit.pno, an[0], an[2])
            return
        idx = v.word_at(hit.pno, hit.pdf, nearest=False)
        if idx is not None:
            v.set_selection((hit.pno, idx), (hit.pno, idx))

    def hover(self, hit):
        k = self.v.hover_kind(hit)
        cur = {"link": Qt.PointingHandCursor, "move": Qt.SizeAllCursor, "text": Qt.IBeamCursor}.get(k, Qt.ArrowCursor)
        self.v.viewport().setCursor(cur)


class MarkupTool(_TextDragMixin, Tool):
    cursor = Qt.IBeamCursor

    def __init__(self, v, kind="highlight", **kw):
        super().__init__(v)
        self.name = kind
        self.mode = None
        self.rubber = None

    def press(self, hit, e):
        self.mode = None
        if not hit:
            return
        self.pno = hit.pno
        if self.begin_text(hit, e):
            self.mode = "text"
        elif self.name == "highlight":
            self.mode = "area"
            self.p0 = hit.disp
            self.rubber = QGraphicsRectItem(QRectF(self.p0, self.p0), self.v.pages[hit.pno])
            c = QColor(self.color)
            c.setAlpha(110)
            self.rubber.setBrush(c)
            self.rubber.setPen(Qt.NoPen)
            self.rubber.setZValue(6)

    def move(self, e):
        if self.mode == "text":
            self.drag_text(e)
        elif self.mode == "area" and self.rubber:
            self.rubber.setRect(QRectF(self.p0, self.local(e).disp).normalized())

    def release(self, e):
        v = self.v
        if self.mode == "text" and v.sel:
            v.markup_selection(self.name, self.color)
        elif self.mode == "area" and self.rubber:
            r = self.rubber.rect()
            _drop(self.rubber)
            self.rubber = None
            if r.width() > 3 and r.height() > 3:
                v.markup_selection("highlight", self.color, {self.pno: [v.disp_rect_to_pdf(self.pno, r)]})
        self.mode = None

    def cancel(self):
        _drop(self.rubber)
        self.rubber = None
        self.mode = None


class InkTool(Tool):
    name = "draw"
    cursor = Qt.CrossCursor

    def __init__(self, v, **kw):
        super().__init__(v)
        self.item = None

    def press(self, hit, e):
        if not hit:
            return
        self.pno = hit.pno
        self.pts = [hit.disp]
        self.path = QPainterPath(hit.disp)
        self.item = QGraphicsPathItem(self.path, self.v.pages[hit.pno])
        pen = QPen(self.color, self.v.settings.width, Qt.SolidLine, Qt.RoundCap, Qt.RoundJoin)
        self.item.setPen(pen)
        self.item.setZValue(6)

    def move(self, e):
        if not self.item:
            return
        p = self.local(e).disp
        if (p - self.pts[-1]).manhattanLength() * self.v.zoom < 1.5:
            return
        self.pts.append(p)
        self.path.lineTo(p)
        self.item.setPath(self.path)

    def release(self, e):
        if not self.item:
            return
        _drop(self.item)
        self.item = None
        if len(self.pts) == 1:
            self.pts.append(self.pts[0] + QPointF(0.5, 0.5))
        self.v.add_ink(self.pno, self.pts, self.color, self.v.settings.width)

    def cancel(self):
        _drop(self.item)
        self.item = None


class ShapeTool(Tool):
    cursor = Qt.CrossCursor

    def __init__(self, v, kind="rect", **kw):
        super().__init__(v)
        self.name = kind
        self.item = None

    def press(self, hit, e):
        if not hit:
            return
        self.pno = hit.pno
        self.p0 = hit.disp
        parent = self.v.pages[hit.pno]
        if self.name == "arrow":
            self.item = QGraphicsLineItem(QLineF(self.p0, self.p0), parent)
        elif self.name == "ellipse":
            self.item = QGraphicsEllipseItem(QRectF(self.p0, self.p0), parent)
        else:
            self.item = QGraphicsRectItem(QRectF(self.p0, self.p0), parent)
        self.item.setPen(QPen(self.color, self.v.settings.width))
        self.item.setZValue(6)

    def move(self, e):
        if not self.item:
            return
        p = self.local(e).disp
        if self.name == "arrow":
            self.item.setLine(QLineF(self.p0, p))
        else:
            self.item.setRect(QRectF(self.p0, p).normalized())

    def release(self, e):
        if not self.item:
            return
        _drop(self.item)
        self.item = None
        p1 = self.local(e).disp
        if (p1 - self.p0).manhattanLength() < 4:
            return
        self.v.add_shape(self.name, self.pno, self.p0, p1, self.color, self.v.settings.width)

    def cancel(self):
        _drop(self.item)
        self.item = None


class AddTextTool(Tool):
    name = "add_text"
    cursor = Qt.IBeamCursor

    def press(self, hit, e):
        v = self.v
        if not hit:
            return
        an = v.annot_at(hit.pno, hit.pdf)
        if an and an[2] == pymupdf.PDF_ANNOT_FREE_TEXT:
            v.edit_annot_text(hit.pno, an[0], an[2])
            return
        fs = v.settings.font_size
        color = QColor(self.color)
        pno, pt = hit.pno, QPointF(hit.disp)
        rect = QRectF(pt.x(), pt.y() - fs * 0.15, 60, fs * 1.3)
        v.open_editor(pno, rect, "", False, color, "Arial", fs,
                      lambda text: v.add_freetext(pno, pt, text, color, fs))


class NoteTool(Tool):
    name = "note"
    cursor = Qt.PointingHandCursor

    def press(self, hit, e):
        if not hit:
            return
        from .dialogs import text_prompt
        text = text_prompt(self.v, "Add note", "")
        if text:
            self.v.add_note(hit.pno, hit.pdf, text, self.color)


class PlaceImageTool(Tool):
    """Drag (or click) to place an image or signature."""
    cursor = Qt.CrossCursor

    def __init__(self, v, path=None, data=None, default_width=None, name="image", **kw):
        super().__init__(v)
        self.name = name
        self.path, self.data = path, data
        img = QImage(path) if path else QImage.fromData(data)
        self.aspect = (img.height() / img.width()) if not img.isNull() and img.width() else 0.5
        self.nat_w = default_width or (img.width() * 0.75 if not img.isNull() else 150)
        self.item = None

    def press(self, hit, e):
        if not hit:
            return
        self.pno = hit.pno
        self.p0 = hit.disp
        self.item = QGraphicsRectItem(QRectF(self.p0, self.p0), self.v.pages[hit.pno])
        pen = QPen(QColor(theme.ACCENT), 0, Qt.DashLine)
        pen.setCosmetic(True)
        self.item.setPen(pen)
        self.item.setZValue(6)

    def move(self, e):
        if self.item:
            self.item.setRect(QRectF(self.p0, self.local(e).disp).normalized())

    def release(self, e):
        if not self.item:
            return
        r = self.item.rect()
        _drop(self.item)
        self.item = None
        it = self.v.pages[self.pno]
        if r.width() < 6 or r.height() < 6:
            w = min(self.nat_w, it.w * 0.5)
            h = w * self.aspect
            r = QRectF(self.p0.x() - w / 2, self.p0.y() - h / 2, w, h)
            r.moveLeft(max(0, min(r.left(), it.w - w)))
            r.moveTop(max(0, min(r.top(), it.h - h)))
        self.v.insert_image(self.pno, r, self.path, self.data)
        self.v.request_tool.emit("select")

    def cancel(self):
        _drop(self.item)
        self.item = None


class EditTextTool(Tool):
    name = "edit_text"
    cursor = Qt.IBeamCursor

    def __init__(self, v, **kw):
        super().__init__(v)
        self.box = None
        self.cur = None

    def hover(self, hit):
        v = self.v
        ln = v.line_at(hit.pno, hit.pdf) if hit else None
        key = (hit.pno, tuple(ln["bbox"])) if ln else None
        if key == self.cur:
            return
        self.cur = key
        _drop(self.box)
        self.box = None
        if ln:
            r = v.pdf_rect_to_disp(hit.pno, ln["bbox"]).adjusted(-1.5, -1, 1.5, 1)
            self.box = QGraphicsRectItem(r, v.pages[hit.pno])
            pen = QPen(QColor(theme.ACCENT), 0, Qt.DashLine)
            pen.setCosmetic(True)
            self.box.setPen(pen)
            c = QColor(theme.ACCENT)
            c.setAlpha(25)
            self.box.setBrush(c)
            self.box.setZValue(6)
        v.viewport().setCursor(Qt.IBeamCursor if ln else Qt.ArrowCursor)

    def press(self, hit, e):
        v = self.v
        if not hit:
            return
        ln = v.line_at(hit.pno, hit.pdf)
        if ln:
            self.cancel()
            v.edit_line(hit.pno, ln)
        else:
            v.message.emit("Click a line of text to edit it - use Add Text for new text")

    def cancel(self):
        _drop(self.box)
        self.box = None
        self.cur = None


class AreaRedactTool(Tool):
    cursor = Qt.CrossCursor

    def __init__(self, v, kind="erase", **kw):
        super().__init__(v)
        self.name = kind
        self.item = None

    def press(self, hit, e):
        if not hit:
            return
        self.pno = hit.pno
        self.p0 = hit.disp
        self.item = QGraphicsRectItem(QRectF(self.p0, self.p0), self.v.pages[hit.pno])
        if self.name == "erase":
            self.item.setBrush(QColor(255, 255, 255, 230))
            pen = QPen(QColor(theme.ACCENT), 0, Qt.DashLine)
        else:
            self.item.setBrush(QColor(0, 0, 0, 200))
            pen = QPen(QColor(theme.DANGER), 0)
        pen.setCosmetic(True)
        self.item.setPen(pen)
        self.item.setZValue(6)

    def move(self, e):
        if self.item:
            self.item.setRect(QRectF(self.p0, self.local(e).disp).normalized())

    def release(self, e):
        if not self.item:
            return
        r = self.item.rect()
        _drop(self.item)
        self.item = None
        if r.width() < 2 or r.height() < 2:
            return
        fill = (1, 1, 1) if self.name == "erase" else (0, 0, 0)
        self.v.redact_area(self.pno, [self.v.disp_rect_to_pdf(self.pno, r)], fill)

    def cancel(self):
        _drop(self.item)
        self.item = None


def make_tool(name, v, **kw):
    if name == "hand":
        return HandTool(v)
    if name in ("highlight", "underline", "strike"):
        return MarkupTool(v, kind=name)
    if name == "draw":
        return InkTool(v)
    if name in ("rect", "ellipse", "arrow"):
        return ShapeTool(v, kind=name)
    if name == "add_text":
        return AddTextTool(v)
    if name == "note":
        return NoteTool(v)
    if name in ("image", "sign"):
        return PlaceImageTool(v, name=name, **kw)
    if name == "edit_text":
        return EditTextTool(v)
    if name in ("erase", "redact"):
        return AreaRedactTool(v, kind=name)
    return SelectTool(v)
