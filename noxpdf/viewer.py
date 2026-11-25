"""Continuous-scroll PDF canvas with lazy rendering, text selection and editing helpers."""
import bisect
import math
import re

import pymupdf
from PySide6.QtCore import QPointF, QRectF, Qt, QTimer, QUrl, Signal
from PySide6.QtGui import (QColor, QDesktopServices, QFont, QFontMetricsF, QGuiApplication, QImage,
                           QPainter, QPainterPath, QPen, QPixmap, QTextCursor)
from PySide6.QtWidgets import (QFrame, QGraphicsItem, QGraphicsPathItem, QGraphicsRectItem, QGraphicsScene,
                               QGraphicsView, QMenu, QMessageBox, QPlainTextEdit)

from . import fonts, theme
from .settings import ZOOM_UNIT, ToolSettings  # noqa: F401  (re-exported)

SAFE_LINK_SCHEMES = {"http", "https", "mailto"}

GAP = 14.0
MAX_BASE_PX = 9_000_000      # largest full-page pixmap; above that, render a sharp detail tile of the visible area
ANNOT_SKIP = {pymupdf.PDF_ANNOT_WIDGET, pymupdf.PDF_ANNOT_LINK, pymupdf.PDF_ANNOT_POPUP}
ANNOT_MOVABLE = {pymupdf.PDF_ANNOT_FREE_TEXT, pymupdf.PDF_ANNOT_SQUARE, pymupdf.PDF_ANNOT_CIRCLE,
                 pymupdf.PDF_ANNOT_TEXT, pymupdf.PDF_ANNOT_STAMP}


def to_qpixmap(pix: pymupdf.Pixmap) -> QPixmap:
    img = QImage(pix.samples_mv, pix.width, pix.height, pix.stride, QImage.Format_RGB888)
    return QPixmap.fromImage(img)


def rgb(c: QColor):
    return (c.redF(), c.greenF(), c.blueF())


class Hit:
    __slots__ = ("pno", "disp", "pdf")

    def __init__(self, pno, disp, pdf):
        self.pno, self.disp, self.pdf = pno, disp, pdf


class PageItem(QGraphicsItem):
    def __init__(self, pno, w, h, rot, derot):
        super().__init__()
        self.pno, self.w, self.h = pno, w, h
        self.rot, self.derot = rot, derot
        self.pix = None
        self.pix_scale = 0.0
        self.detail = None        # (QPixmap, QRectF, scale)
        self.stale = False
        self.field_items = []
        self.setCacheMode(QGraphicsItem.NoCache)

    def boundingRect(self):
        return QRectF(-2, -2, self.w + 5, self.h + 6)

    def paint(self, p, opt, widget=None):
        p.fillRect(QRectF(1, 2, self.w + 1, self.h + 2), QColor(0, 0, 0, 110))
        p.fillRect(QRectF(0, 0, self.w, self.h), Qt.white)
        if self.pix is not None:
            p.drawPixmap(QRectF(0, 0, self.w, self.h), self.pix, QRectF(self.pix.rect()))
        if self.detail is not None:
            pm, r, _s = self.detail
            p.drawPixmap(r, pm, QRectF(pm.rect()))


class InlineEditor(QPlainTextEdit):
    committed = Signal(str)
    cancelled = Signal()

    def __init__(self, parent, text, single, color: QColor, family="Arial", bold=False, italic=False):
        super().__init__(parent)
        self.single = single
        self.min_w = 40
        self._done = False
        self.nav = 0            # +1 / -1 when closed with Tab / Shift+Tab (form filling)
        self.maxlen = 0
        self.auto_next = False  # comb boxes jump to the next field once full
        f = QFont(family)
        f.setBold(bold)
        f.setItalic(italic)
        self.setFont(f)
        self.setPlainText(text)
        self.setFrameShape(QFrame.NoFrame)
        self.setVerticalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        self.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        self.setLineWrapMode(QPlainTextEdit.NoWrap)
        self.document().setDocumentMargin(1)
        self.setStyleSheet(
            f"QPlainTextEdit {{ background: #ffffff; color: {color.name()}; border: 1px solid {theme.ACCENT};"
            f" border-radius: 2px; padding: 0; selection-background-color: #a9bcff; selection-color: #000; }}")
        self.textChanged.connect(self.fit)
        self.textChanged.connect(self._limit)

    def _limit(self):
        if not self.maxlen:
            return
        t = self.toPlainText()
        if len(t) > self.maxlen:
            self.blockSignals(True)
            self.setPlainText(t[:self.maxlen])
            self.moveCursor(QTextCursor.End)
            self.blockSignals(False)
            t = t[:self.maxlen]
        if self.auto_next and len(t) == self.maxlen:
            self.nav = 1
            QTimer.singleShot(0, lambda: self.finish(True))

    def event(self, e):
        if e.type() == e.Type.KeyPress and e.key() in (Qt.Key_Tab, Qt.Key_Backtab) and self.single:
            self.nav = -1 if (e.key() == Qt.Key_Backtab or e.modifiers() & Qt.ShiftModifier) else 1
            self.finish(True)
            return True
        return super().event(e)

    def set_px(self, px):
        f = self.font()
        f.setPixelSize(max(4, round(px)))
        self.setFont(f)
        self.fit()

    def fit(self):
        fm = QFontMetricsF(self.font())
        lines = self.toPlainText().split("\n") or [""]
        w = max(fm.horizontalAdvance(l) for l in lines) + fm.averageCharWidth() * 2 + 8
        h = fm.lineSpacing() * len(lines) + 6
        self.resize(max(int(w), self.min_w), int(h))

    def keyPressEvent(self, e):
        if e.key() == Qt.Key_Escape:
            self.finish(False)
            return
        if e.key() in (Qt.Key_Return, Qt.Key_Enter) and (self.single or e.modifiers() & Qt.ControlModifier):
            self.finish(True)
            return
        super().keyPressEvent(e)

    def focusOutEvent(self, e):
        super().focusOutEvent(e)
        if e.reason() not in (Qt.PopupFocusReason, Qt.ActiveWindowFocusReason):
            self.finish(True)

    def finish(self, ok):
        if self._done:
            return
        self._done = True
        if ok:
            self.committed.emit(self.toPlainText())
        else:
            self.cancelled.emit()


class Viewer(QGraphicsView):
    current_page_changed = Signal(int)
    zoom_changed = Signal(float)
    selection_changed = Signal(bool)
    message = Signal(str)
    request_tool = Signal(str)

    def __init__(self, document, settings: ToolSettings, parent=None):
        super().__init__(parent)
        self.d = document
        self.settings = settings
        self.scene_ = QGraphicsScene(self)
        self.setScene(self.scene_)
        self.setBackgroundBrush(QColor(theme.CANVAS))
        self.setRenderHints(QPainter.Antialiasing | QPainter.SmoothPixmapTransform)
        self.setViewportUpdateMode(QGraphicsView.SmartViewportUpdate)
        self.setTransformationAnchor(QGraphicsView.NoAnchor)
        self.setResizeAnchor(QGraphicsView.NoAnchor)
        self.setAlignment(Qt.AlignHCenter | Qt.AlignTop)
        self.setFrameShape(QFrame.NoFrame)
        self.setMouseTracking(True)
        self.setFocusPolicy(Qt.StrongFocus)
        self.verticalScrollBar().setSingleStep(40)

        self.zoom = 1.0
        self.fit_mode = "width"
        self.pages: list[PageItem] = []
        self.tops: list[float] = []
        self._cur = -1
        self._words = {}
        self._lines = {}
        self._meta = {}
        self.sel = None
        self._sel_items = []
        self._search_items = []
        self.hits = []
        self.hit_idx = -1
        self.annot_sel = None       # (pno, xref, type)
        self._annot_frame = None
        self._ed = None
        self._ed_nav = 0
        self._pan = None
        self._space = False
        self.tool = None

        self._timer = QTimer(self, singleShot=True)
        self._timer.timeout.connect(self._render_step)
        self.verticalScrollBar().valueChanged.connect(self._on_scroll)
        self.horizontalScrollBar().valueChanged.connect(self._on_scroll)
        self.d.changed.connect(self._on_doc_changed)

        from .tools import make_tool
        self._make_tool = make_tool
        self.rebuild()
        self.set_tool("select")

    # ------------------------------------------------------------ basics
    @property
    def doc(self):
        return self.d.doc

    @property
    def current_page(self):
        return max(self._cur, 0)

    def set_tool(self, name, **kw):
        if self.tool:
            self.tool.deactivate()
        self.close_editor(True)
        self.tool = self._make_tool(name, self, **kw)
        self.tool.activate()
        self.viewport().setCursor(self.tool.cursor)

    def rebuild(self):
        cur = self._cur
        self.close_editor(True)
        self._clear_overlays()
        for it in self.pages:
            self.scene_.removeItem(it)
        self.pages, self.tops = [], []
        self._words.clear()
        self._meta.clear()
        self._lines.clear()
        y, maxw = GAP, 100.0
        for i in range(self.doc.page_count):
            pg = self.doc[i]
            r = pg.rect
            it = PageItem(i, r.width, r.height, pg.rotation_matrix, pg.derotation_matrix)
            it.setPos(-r.width / 2, y)
            self.scene_.addItem(it)
            self.pages.append(it)
            self.tops.append(y)
            y += r.height + GAP
            maxw = max(maxw, r.width)
        self.scene_.setSceneRect(-maxw / 2 - GAP, 0, maxw + GAP * 2, y)
        self._maxw = maxw
        self._cur = -1
        if self.fit_mode:
            self._apply_fit()
        if 0 <= cur < len(self.pages):
            self.go_to(cur)
        self._on_scroll()
        self._schedule(0)

    def _sizes(self):
        return [(round(self.doc[i].rect.width, 2), round(self.doc[i].rect.height, 2), self.doc[i].rotation)
                for i in range(self.doc.page_count)]

    def _on_doc_changed(self, pages):
        self.close_editor(False)
        self.clear_annot_selection()
        if pages is None:
            old = [(round(p.w, 2), round(p.h, 2)) for p in self.pages]
            new = self._sizes()
            if len(old) == len(new) and all(o == n[:2] for o, n in zip(old, new)):
                for i, it in enumerate(self.pages):
                    it.rot, it.derot = self.doc[i].rotation_matrix, self.doc[i].derotation_matrix
                    it.stale = True
                self._words.clear()
                self._meta.clear()
                self._lines.clear()
                self.clear_selection()
                self.hits = []
                self._draw_search()
            else:
                self.rebuild()
        else:
            for p in pages:
                if 0 <= p < len(self.pages):
                    self.pages[p].stale = True
                self._words.pop(p, None)
                self._meta.pop(p, None)
                self._lines.pop(p, None)
            self.clear_selection()
        if self.tool:
            self.tool.cancel()
        self._schedule(0)

    # ------------------------------------------------------------ geometry
    def visible_scene_rect(self):
        return self.mapToScene(self.viewport().rect()).boundingRect()

    def visible_pages(self):
        if not self.pages:
            return []
        r = self.visible_scene_rect()
        i = max(0, bisect.bisect_right(self.tops, r.top()) - 1)
        out = []
        while i < len(self.pages) and self.tops[i] <= r.bottom():
            if self.tops[i] + self.pages[i].h >= r.top():
                out.append(i)
            i += 1
        return out

    def page_at_scene(self, sp: QPointF, clamp=False):
        if not self.pages:
            return None
        i = max(0, bisect.bisect_right(self.tops, sp.y()) - 1)
        it = self.pages[i]
        lp = it.mapFromScene(sp)
        if 0 <= lp.x() <= it.w and 0 <= lp.y() <= it.h:
            return i
        if clamp:
            if lp.y() > it.h and i + 1 < len(self.pages) and sp.y() > (self.tops[i] + it.h + self.tops[i + 1]) / 2:
                return i + 1
            return i
        return None

    def hit(self, vpos, pno=None) -> Hit | None:
        sp = self.mapToScene(vpos.toPoint() if hasattr(vpos, "toPoint") else vpos)
        if pno is None:
            pno = self.page_at_scene(sp)
            if pno is None:
                return None
        it = self.pages[pno]
        lp = it.mapFromScene(sp)
        lp = QPointF(min(max(lp.x(), 0), it.w), min(max(lp.y(), 0), it.h))
        return Hit(pno, lp, self.disp_to_pdf(pno, lp))

    def disp_to_pdf(self, pno, p: QPointF) -> pymupdf.Point:
        return pymupdf.Point(p.x(), p.y()) * self.pages[pno].derot

    def disp_rect_to_pdf(self, pno, r: QRectF) -> pymupdf.Rect:
        return (pymupdf.Rect(r.left(), r.top(), r.right(), r.bottom()) * self.pages[pno].derot).normalize()

    def pdf_rect_to_disp(self, pno, r) -> QRectF:
        q = (pymupdf.Rect(r) * self.pages[pno].rot).normalize()
        return QRectF(q.x0, q.y0, q.width, q.height)

    # ------------------------------------------------------------ zoom / navigation
    def set_zoom(self, z, anchor=None, fit=None):
        z = max(0.08, min(z, 10.0))
        self.fit_mode = fit
        if anchor is None:
            anchor = QPointF(self.viewport().width() / 2, self.viewport().height() / 2)
        old_scene = self.mapToScene(anchor.toPoint())
        self.zoom = z
        self.setTransform(self.transform().fromScale(z, z))
        new_view = self.mapFromScene(old_scene)
        self.horizontalScrollBar().setValue(self.horizontalScrollBar().value() + new_view.x() - int(anchor.x()))
        self.verticalScrollBar().setValue(self.verticalScrollBar().value() + new_view.y() - int(anchor.y()))
        self.zoom_changed.emit(z)
        self._place_editor()
        self._schedule(40)

    def _apply_fit(self):
        if not self.pages:
            return
        # The gap around pages is in scene units, so it scales with the zoom too. Fitting
        # page + gap (with a few pixels' slack, as Qt rounds the scene edges outwards) keeps
        # the horizontal scrollbar away.
        vw, vh = self.viewport().width() - 4, self.viewport().height() - 4
        if self.fit_mode == "width":
            z = vw / (self._maxw + 2 * GAP)
        else:
            it = self.pages[self.current_page]
            z = min(vw / (it.w + 2 * GAP), vh / (it.h + 2 * GAP))
        cur = self.current_page
        self.set_zoom(z, fit=self.fit_mode)
        if self.fit_mode == "page":
            self.go_to(cur)

    def fit_width(self):
        self.fit_mode = "width"
        self._apply_fit()

    def fit_page(self):
        self.fit_mode = "page"
        self._apply_fit()

    def zoom_by(self, f, anchor=None):
        self.set_zoom(self.zoom * f, anchor)

    def go_to(self, pno, rect: QRectF | None = None):
        if not self.pages:
            return
        pno = max(0, min(pno, len(self.pages) - 1))
        it = self.pages[pno]
        if rect is None:
            target = it.mapToScene(QPointF(0, 0))
            y = self.mapFromScene(target).y() + self.verticalScrollBar().value() - int(GAP * self.zoom * 0.5)
            self.verticalScrollBar().setValue(int(y))
        else:
            self.centerOn(it.mapToScene(rect.center()))

    def resizeEvent(self, e):
        super().resizeEvent(e)
        if self.fit_mode:
            self._apply_fit()
        self._schedule(30)

    def _on_scroll(self, *_):
        if self.pages:
            r = self.visible_scene_rect()
            y = r.top() + r.height() * 0.35
            i = max(0, min(bisect.bisect_right(self.tops, y) - 1, len(self.pages) - 1))
            if i != self._cur:
                self._cur = i
                self.current_page_changed.emit(i)
        self._place_editor()
        self._schedule(20)

    # ------------------------------------------------------------ rendering
    def _schedule(self, ms=15):
        if not self._timer.isActive() or ms == 0:
            self._timer.start(ms)

    def _render_step(self):
        vis = self.visible_pages()
        if not vis:
            return
        scale = self.zoom * self.devicePixelRatioF()
        order = vis + [i for i in (vis[0] - 1, vis[-1] + 1) if 0 <= i < len(self.pages)]
        vr = self.visible_scene_rect()
        for pno in order:
            if self._render_page(pno, scale, vr, pno in vis):
                self._timer.start(0)
                return
        keep = set(range(vis[0] - 3, vis[-1] + 4))
        for i, it in enumerate(self.pages):
            if i not in keep and (it.pix is not None or it.detail is not None):
                it.pix = None
                it.detail = None
                it.update()

    def _render_page(self, pno, scale, vr, visible):
        """Render one missing piece. Returns True if something was rendered."""
        it = self.pages[pno]
        base = min(scale, math.sqrt(MAX_BASE_PX / max(it.w * it.h, 1)))
        try:
            if it.pix is None or it.stale or abs(it.pix_scale - base) > 1e-3:
                page = self.doc[pno]
                pix = page.get_pixmap(matrix=pymupdf.Matrix(base, base), alpha=False, annots=True)
                it.pix = to_qpixmap(pix)
                it.pix_scale = base
                if it.stale or not it.field_items:
                    self._draw_fields(pno)
                if it.stale:
                    it.detail = None
                it.stale = False
                it.update()
                return True
            if visible and base < scale - 1e-3:
                vis = it.mapRectFromScene(vr).intersected(QRectF(0, 0, it.w, it.h))
                if vis.isEmpty():
                    return False
                d = it.detail
                if d is None or abs(d[2] - scale) > 1e-3 or not d[1].contains(vis):
                    m = 0.25
                    area = vis.adjusted(-vis.width() * m, -vis.height() * m, vis.width() * m, vis.height() * m)
                    area = area.intersected(QRectF(0, 0, it.w, it.h))
                    page = self.doc[pno]
                    clip = pymupdf.Rect(area.left(), area.top(), area.right(), area.bottom())
                    pix = page.get_pixmap(matrix=pymupdf.Matrix(scale, scale), clip=clip, alpha=False, annots=True)
                    it.detail = (to_qpixmap(pix), area, scale)
                    it.update()
                    return True
            elif it.detail is not None and base >= scale - 1e-3:
                it.detail = None
                it.update()
        except Exception as ex:  # a broken page shouldn't kill the viewer
            it.stale = False
            it.pix = QPixmap(1, 1)
            it.pix.fill(Qt.white)
            self.message.emit(f"Page {pno + 1} could not be rendered: {ex}")
        return False

    def _draw_fields(self, pno):
        it = self.pages[pno]
        for f in it.field_items:
            if f.scene():
                self.scene_.removeItem(f)
        it.field_items = []
        for r in self.page_meta(pno)["widgets"]:
            item = QGraphicsRectItem(self.pdf_rect_to_disp(pno, r), it)
            item.setBrush(QColor(110, 150, 255, 38))
            pen = QPen(QColor(110, 150, 255, 140), 0)
            pen.setCosmetic(True)
            item.setPen(pen)
            item.setZValue(2)
            it.field_items.append(item)

    # ------------------------------------------------------------ text model
    def words(self, pno):
        w = self._words.get(pno)
        if w is None:
            try:
                w = self.doc[pno].get_text("words", sort=False)
            except Exception:
                w = []
            self._words[pno] = w
        return w

    def lines(self, pno):
        ls = self._lines.get(pno)
        if ls is None:
            ls = []
            try:
                d = self.doc[pno].get_text("dict", flags=pymupdf.TEXT_PRESERVE_WHITESPACE | pymupdf.TEXT_PRESERVE_LIGATURES)
                for b in d["blocks"]:
                    if b.get("type") != 0:
                        continue
                    for ln in b["lines"]:
                        spans = [s for s in ln["spans"] if s["text"]]
                        if not spans or not "".join(s["text"] for s in spans).strip():
                            continue
                        ls.append({"bbox": pymupdf.Rect(ln["bbox"]), "dir": ln["dir"], "spans": spans,
                                   "text": "".join(s["text"] for s in spans)})
            except Exception:
                pass
            self._lines[pno] = ls
        return ls

    def line_at(self, pno, pt):
        best = None
        for ln in self.lines(pno):
            if pt in ln["bbox"]:
                if best is None or ln["bbox"].get_area() < best["bbox"].get_area():
                    best = ln
        return best

    def word_at(self, pno, pt, nearest=True):
        best, bd = None, 1e18
        for i, w in enumerate(self.words(pno)):
            if w[0] <= pt.x <= w[2] and w[1] <= pt.y <= w[3]:
                return i
            if nearest:
                dx = max(w[0] - pt.x, 0, pt.x - w[2])
                dy = max(w[1] - pt.y, 0, pt.y - w[3])
                d = dx + dy * 4
                if d < bd:
                    best, bd = i, d
        return best

    # ------------------------------------------------------------ selection
    def set_selection(self, a, b):
        self.sel = (a, b) if a and b else None
        self._draw_selection()
        self.selection_changed.emit(self.sel is not None)

    def clear_selection(self):
        if self.sel or self._sel_items:
            self.sel = None
            self._draw_selection()
            self.selection_changed.emit(False)

    def select_all(self):
        last = None
        for p in range(len(self.pages) - 1, -1, -1):
            if self.words(p):
                last = (p, len(self.words(p)) - 1)
                break
        first = next(((p, 0) for p in range(len(self.pages)) if self.words(p)), None)
        if first and last:
            self.set_selection(first, last)

    def sel_ranges(self):
        if not self.sel:
            return {}
        a, b = self.sel
        if b < a:
            a, b = b, a
        out = {}
        for p in range(a[0], b[0] + 1):
            n = len(self.words(p))
            if not n:
                continue
            i0 = a[1] if p == a[0] else 0
            i1 = b[1] if p == b[0] else n - 1
            if i0 <= i1:
                out[p] = (i0, i1)
        return out

    def sel_line_rects(self):
        """{pno: [pymupdf.Rect per text line]} for the current selection."""
        out = {}
        for p, (i0, i1) in self.sel_ranges().items():
            ws = self.words(p)
            rects, key, cur = [], None, None
            for w in ws[i0:i1 + 1]:
                k = (w[5], w[6])
                r = pymupdf.Rect(w[:4])
                if k == key and cur is not None:
                    cur |= r
                else:
                    if cur is not None:
                        rects.append(cur)
                    cur, key = r, k
            if cur is not None:
                rects.append(cur)
            out[p] = rects
        return out

    def selected_text(self):
        parts = []
        for p, (i0, i1) in self.sel_ranges().items():
            key = None
            for w in self.words(p)[i0:i1 + 1]:
                k = (w[5], w[6])
                if key is not None:
                    parts.append(" " if k == key else "\n")
                parts.append(w[4])
                key = k
            parts.append("\n")
        return "".join(parts).strip()

    def copy_selection(self):
        t = self.selected_text()
        if t:
            QGuiApplication.clipboard().setText(t)
            self.message.emit("Copied")

    def _draw_selection(self):
        for it in self._sel_items:
            self.scene_.removeItem(it)
        self._sel_items = []
        col = QColor(theme.ACCENT)
        col.setAlpha(80)
        for p, rects in self.sel_line_rects().items():
            path = QPainterPath()
            for r in rects:
                path.addRect(self.pdf_rect_to_disp(p, r))
            item = QGraphicsPathItem(path, self.pages[p])
            item.setBrush(col)
            item.setPen(Qt.NoPen)
            item.setZValue(5)
            self._sel_items.append(item)

    # ------------------------------------------------------------ search
    def search(self, term):
        self.hits = []
        if term:
            for p in range(len(self.pages)):
                try:
                    for r in self.doc[p].search_for(term):
                        self.hits.append((p, r))
                except Exception:
                    pass
        self.hit_idx = 0 if self.hits else -1
        if self.hits:
            # start at the first hit on or after the current page
            for i, (p, _r) in enumerate(self.hits):
                if p >= self.current_page:
                    self.hit_idx = i
                    break
        self._draw_search()
        self._show_hit()
        return len(self.hits)

    def next_hit(self, step=1):
        if not self.hits:
            return
        self.hit_idx = (self.hit_idx + step) % len(self.hits)
        self._draw_search()
        self._show_hit()

    def _show_hit(self):
        if 0 <= self.hit_idx < len(self.hits):
            p, r = self.hits[self.hit_idx]
            self.centerOn(self.pages[p].mapToScene(self.pdf_rect_to_disp(p, r).center()))

    def _draw_search(self):
        for it in self._search_items:
            self.scene_.removeItem(it)
        self._search_items = []
        by_page = {}
        for i, (p, r) in enumerate(self.hits):
            by_page.setdefault(p, []).append((i, r))
        for p, lst in by_page.items():
            if p >= len(self.pages):
                continue
            for i, r in lst:
                item = QGraphicsRectItem(self.pdf_rect_to_disp(p, r), self.pages[p])
                cur = i == self.hit_idx
                item.setBrush(QColor(255, 140, 0, 120) if cur else QColor(255, 220, 0, 90))
                item.setPen(QPen(QColor(255, 120, 0), 0) if cur else Qt.NoPen)
                item.setZValue(4)
                self._search_items.append(item)

    def _clear_overlays(self):
        for lst in (self._sel_items, self._search_items):
            for it in lst:
                if it.scene():
                    self.scene_.removeItem(it)
            lst.clear()
        self.sel = None
        self.hits, self.hit_idx, self._last_term = [], -1, None
        if self._annot_frame is not None and self._annot_frame.scene():
            self.scene_.removeItem(self._annot_frame)
        self._annot_frame = None
        self.annot_sel = None

    # ------------------------------------------------------------ annotations, links, widgets
    def page_meta(self, pno):
        m = self._meta.get(pno)
        if m is None:
            page = self.doc[pno]
            m = {"links": [pymupdf.Rect(l["from"]) for l in page.get_links()],
                 "annots": [(a.rect, a.type[0]) for a in page.annots() if a.type[0] not in ANNOT_SKIP],
                 "widgets": [w.rect for w in page.widgets()]}
            self._meta[pno] = m
        return m

    def hover_kind(self, h):
        if h is None:
            return None
        m = self.page_meta(h.pno)
        pt = h.pdf
        if any(pt in r for r in m["widgets"]) or any(pt in r for r in m["links"]):
            return "link"
        for r, t in m["annots"]:
            if pt in r:
                return "move" if t in ANNOT_MOVABLE else "annot"
        if self.word_at(h.pno, pt, nearest=False) is not None:
            return "text"
        return None

    def annot_at(self, pno, pt):
        best = None
        for a in self.doc[pno].annots():
            if a.type[0] in ANNOT_SKIP:
                continue
            r = a.rect
            if pt in r + (-2, -2, 2, 2):
                if best is None or r.get_area() < best[1].get_area():
                    best = (a.xref, r, a.type[0])
        return best

    def widget_at(self, pno, pt):
        page = self.doc[pno]
        for w in page.widgets():
            if pt in w.rect:
                w._nox_page = page  # keep the parent page alive while the widget is used
                return w
        return None

    def link_at(self, pno, pt):
        for ln in self.doc[pno].get_links():
            if pt in pymupdf.Rect(ln["from"]):
                return ln
        return None

    def follow_link(self, ln):
        kind = ln.get("kind")
        if kind in (pymupdf.LINK_GOTO, pymupdf.LINK_NAMED) and ln.get("page", -1) >= 0:
            self.go_to(ln["page"])
        elif kind == pymupdf.LINK_URI and ln.get("uri"):
            uri = ln["uri"].strip()
            if uri.lower().startswith("www."):
                uri = "https://" + uri
            url = QUrl(uri, QUrl.StrictMode)
            # only web and mail links: file://, UNC paths and ms-*/search-ms: handlers can run
            # programs or leak the Windows login hash, so a document never gets to open them
            if not url.isValid() or url.scheme().lower() not in SAFE_LINK_SCHEMES:
                self.message.emit("Only web and email links are opened")
            elif QMessageBox.question(self, "Open link", f"This document wants to open:\n\n{url.toDisplayString()}\n\nOpen it?") == QMessageBox.Yes:
                QDesktopServices.openUrl(url)
        elif kind == pymupdf.LINK_GOTOR:
            self.message.emit("Links to other files are not followed")

    def select_annot(self, pno, xref, rect, atype):
        self.clear_annot_selection()
        self.annot_sel = (pno, xref, atype)
        fr = QGraphicsRectItem(self.pdf_rect_to_disp(pno, rect).adjusted(-2, -2, 2, 2), self.pages[pno])
        pen = QPen(QColor(theme.ACCENT), 0, Qt.DashLine)
        pen.setCosmetic(True)
        pen.setWidthF(1.5)
        fr.setPen(pen)
        fr.setZValue(8)
        self._annot_frame = fr

    def clear_annot_selection(self):
        if self._annot_frame is not None and self._annot_frame.scene():
            self.scene_.removeItem(self._annot_frame)
        self._annot_frame = None
        self.annot_sel = None

    def delete_selected_annot(self):
        if not self.annot_sel:
            return
        pno, xref, _t = self.annot_sel
        with self.d.edit([pno]):
            page = self.doc[pno]
            page.delete_annot(page.load_annot(xref))

    def move_annot(self, pno, xref, d_disp: QPointF):
        a = self.disp_to_pdf(pno, QPointF(0, 0))
        b = self.disp_to_pdf(pno, d_disp)
        dx, dy = b.x - a.x, b.y - a.y
        with self.d.edit([pno]):
            page = self.doc[pno]
            an = page.load_annot(xref)
            r = an.rect
            an.set_rect(pymupdf.Rect(r.x0 + dx, r.y0 + dy, r.x1 + dx, r.y1 + dy))
            an.update()

    def recolor_selected_annot(self, c: QColor):
        if not self.annot_sel:
            return False
        pno, xref, t = self.annot_sel
        with self.d.edit([pno]):
            pg = self.doc[pno]
            an = pg.load_annot(xref)
            if t == pymupdf.PDF_ANNOT_FREE_TEXT:
                an.update(text_color=rgb(c))
            else:
                an.set_colors(stroke=rgb(c))
                an.update()
        return True

    def edit_annot_text(self, pno, xref, atype):
        page = self.doc[pno]
        an = page.load_annot(xref)
        content = an.info.get("content", "")
        if atype == pymupdf.PDF_ANNOT_FREE_TEXT:
            r = self.pdf_rect_to_disp(pno, an.rect)
            fs = 12.0
            try:
                m = re.search(r"([\d.]+)\s+Tf", self.doc.xref_get_key(xref, "DA")[1])
                if m:
                    fs = float(m.group(1))
            except Exception:
                pass

            def done(text):
                if text == content:
                    return
                with self.d.edit([pno]):
                    pg = self.doc[pno]
                    a2 = pg.load_annot(xref)
                    if not text.strip():
                        pg.delete_annot(a2)
                        return
                    a2.set_info(content=text)
                    w, h = self._text_box_size(text, fs)
                    rr = a2.rect
                    a2.set_rect(pymupdf.Rect(rr.x0, rr.y0, rr.x0 + w, rr.y0 + h))
                    a2.update(fontsize=fs)
            self.open_editor(pno, r, content, False, QColor("#111"), "Arial", fs, done)
        elif atype == pymupdf.PDF_ANNOT_TEXT:
            from .dialogs import text_prompt
            text = text_prompt(self, "Note", content)
            if text is not None and text != content:
                with self.d.edit([pno]):
                    pg = self.doc[pno]
                    a2 = pg.load_annot(xref)
                    a2.set_info(content=text)
                    a2.update()

    def edit_widget(self, pno, w):
        xref = w.xref
        t = w.field_type

        def apply(val):
            with self.d.edit([pno]):
                page = self.doc[pno]
                for ww in page.widgets():
                    if ww.xref == xref:
                        if t == pymupdf.PDF_WIDGET_TYPE_TEXT and page.get_text("text", clip=ww.rect).strip():
                            # hide grey hint text ("Postcode") under a filled-in box
                            ww.fill_color = (1, 1, 1) if val else None
                        ww.field_value = val
                        ww.update()
                        break

        if t == pymupdf.PDF_WIDGET_TYPE_CHECKBOX:
            # flip the appearance state directly, keeping the form's own tick / cross drawing
            on = w.field_value not in (False, "Off", "", None)
            state = "Off" if on else (w.on_state() or "Yes")
            with self.d.edit([pno]):
                doc = self.doc
                doc.xref_set_key(xref, "AS", f"/{state}")
                par = doc.xref_get_key(xref, "Parent")
                targets = {xref} | ({int(par[1].split()[0])} if par[0] == "xref" else set())
                for tx in targets:  # field value lives on the parent; keep any copy on the widget in step
                    if tx != xref or doc.xref_get_key(xref, "V")[0] != "null" or par[0] != "xref":
                        doc.xref_set_key(tx, "V", f"/{state}")
        elif t == pymupdf.PDF_WIDGET_TYPE_RADIOBUTTON:
            apply(w.on_state())
        elif t in (pymupdf.PDF_WIDGET_TYPE_COMBOBOX, pymupdf.PDF_WIDGET_TYPE_LISTBOX):
            m = QMenu(self)
            for ch in w.choice_values or []:
                val = ch[0] if isinstance(ch, (list, tuple)) else ch
                label = ch[1] if isinstance(ch, (list, tuple)) else ch
                act = m.addAction(str(label))
                act.triggered.connect(lambda _=False, v=val: apply(v))
            r = self.pdf_rect_to_disp(pno, w.rect)
            m.exec(self.mapToGlobal(self.mapFromScene(self.pages[pno].mapToScene(r.bottomLeft()))))
        elif t == pymupdf.PDF_WIDGET_TYPE_TEXT:
            r = self.pdf_rect_to_disp(pno, w.rect)
            fs = w.text_fontsize or min(12.0, r.height() * 0.7)
            multi = bool(w.field_flags & 4096)
            maxlen = w.text_maxlen or 0
            comb = bool(w.field_flags & pymupdf.PDF_TX_FIELD_IS_COMB)
            cur = str(w.field_value or "")

            def done(text):
                nav = self._ed_nav
                if text != cur:
                    apply(text)
                if nav:
                    QTimer.singleShot(0, lambda: self.goto_field(pno, xref, nav))
            self.open_editor(pno, r, cur, not multi, QColor("#000"), "Arial", fs, done,
                             maxlen=maxlen, auto_next=comb and maxlen > 0)
            if not getattr(self, "_tab_hint", False):
                self._tab_hint = True
                self.message.emit("Tip: Tab jumps to the next box")
        elif t == pymupdf.PDF_WIDGET_TYPE_SIGNATURE:
            self.message.emit("Use the Sign tool to place a signature")

    def text_fields(self):
        """[(pno, xref)] of fillable text boxes in tab order."""
        out = []
        for p in range(self.doc.page_count):
            for w in self.doc[p].widgets():
                if w.field_type == pymupdf.PDF_WIDGET_TYPE_TEXT and not (w.field_flags & 1):  # skip read-only
                    out.append((p, w.xref))
        return out

    def goto_field(self, pno, xref, step):
        fields = self.text_fields()
        if (pno, xref) not in fields:
            return
        i = fields.index((pno, xref)) + step
        if not 0 <= i < len(fields):
            return
        p, x = fields[i]
        page = self.doc[p]
        for w in page.widgets():
            if w.xref == x:
                w._nox_page = page
                r = self.pdf_rect_to_disp(p, w.rect)
                self.ensureVisible(self.pages[p].mapRectToScene(r), 40, 120)
                self.edit_widget(p, w)
                return

    # ------------------------------------------------------------ inline editor
    def open_editor(self, pno, disp_rect: QRectF, text, single, color, family, size_pt, on_commit,
                    bold=False, italic=False, maxlen=0, auto_next=False):
        self.close_editor(True)
        ed = InlineEditor(self.viewport(), text, single, color, family, bold, italic)
        ed.maxlen, ed.auto_next = maxlen, auto_next
        self._ed = {"w": ed, "pno": pno, "rect": QRectF(disp_rect), "size": size_pt, "cb": on_commit}
        ed.committed.connect(lambda t, e=ed: self._editor_done(e, t))
        ed.cancelled.connect(lambda e=ed: self._editor_done(e, None))
        self._place_editor()
        ed.show()
        ed.setFocus()
        ed.moveCursor(QTextCursor.End)

    def _place_editor(self):
        e = self._ed
        if not e or e["pno"] >= len(self.pages):
            return
        it = self.pages[e["pno"]]
        tl = self.mapFromScene(it.mapToScene(e["rect"].topLeft()))
        ed = e["w"]
        ed.min_w = int(e["rect"].width() * self.zoom) + 8
        ed.set_px(e["size"] * self.zoom)
        ed.move(tl.x() - 3, tl.y() - 3)

    def _editor_done(self, ed, text):
        if not self._ed or self._ed["w"] is not ed:
            return
        cb = self._ed["cb"]
        self._ed = None
        self._ed_nav = ed.nav
        ed.hide()
        ed.deleteLater()
        self.setFocus()
        if text is not None:
            try:
                cb(text)
            except Exception as ex:
                self.message.emit(f"Edit failed: {ex}")

    def close_editor(self, commit=True):
        if self._ed:
            self._ed["w"].finish(commit)

    # ------------------------------------------------------------ content operations
    @staticmethod
    def _text_box_size(text, fs):
        lines = text.split("\n")
        w = max(pymupdf.get_text_length(l, "helv", fs) for l in lines) + fs * 0.8
        h = len(lines) * fs * 1.22 + fs * 0.5
        return w, h

    def add_freetext(self, pno, disp_pt: QPointF, text, color: QColor, fs):
        if not text.strip():
            return
        w, h = self._text_box_size(text, fs)
        r = self.disp_rect_to_pdf(pno, QRectF(disp_pt.x(), disp_pt.y(), w, h))
        with self.d.edit([pno]):
            page = self.doc[pno]
            page.add_freetext_annot(r, text, fontsize=fs, fontname="helv", text_color=rgb(color),
                                    rotate=page.rotation)

    def add_note(self, pno, pdf_pt, text, color):
        with self.d.edit([pno]):
            pg = self.doc[pno]
            a = pg.add_text_annot(pdf_pt, text, icon="Comment")
            a.set_colors(stroke=rgb(color))
            a.update()

    def add_ink(self, pno, disp_points, color, width):
        pts = [tuple(self.disp_to_pdf(pno, p)) for p in disp_points]
        if len(pts) < 2:
            return
        with self.d.edit([pno]):
            pg = self.doc[pno]
            a = pg.add_ink_annot([pts])
            a.set_border(width=width)
            a.set_colors(stroke=rgb(color))
            a.update()

    def add_shape(self, kind, pno, p1: QPointF, p2: QPointF, color, width):
        with self.d.edit([pno]):
            page = self.doc[pno]
            if kind == "arrow":
                a = page.add_line_annot(self.disp_to_pdf(pno, p1), self.disp_to_pdf(pno, p2))
                a.set_line_ends(pymupdf.PDF_ANNOT_LE_NONE, pymupdf.PDF_ANNOT_LE_OPEN_ARROW)
            else:
                r = self.disp_rect_to_pdf(pno, QRectF(p1, p2).normalized())
                a = page.add_rect_annot(r) if kind == "rect" else page.add_circle_annot(r)
            a.set_border(width=width)
            a.set_colors(stroke=rgb(color))
            a.update()

    def insert_image(self, pno, disp_rect: QRectF, path=None, data=None):
        r = self.disp_rect_to_pdf(pno, disp_rect)
        with self.d.edit([pno]):
            page = self.doc[pno]
            page.insert_image(r, filename=path, stream=data, keep_proportion=True, overlay=True, rotate=page.rotation)

    def redact_area(self, pno, rects_pdf, fill):
        with self.d.edit([pno]):
            page = self.doc[pno]
            for r in rects_pdf:
                page.add_redact_annot(r, fill=fill, cross_out=False)
            page.apply_redactions(images=pymupdf.PDF_REDACT_IMAGE_PIXELS,
                                  graphics=pymupdf.PDF_REDACT_LINE_ART_REMOVE_IF_COVERED,
                                  text=pymupdf.PDF_REDACT_TEXT_REMOVE)

    def markup_selection(self, kind, color: QColor, rects=None):
        rects = rects or self.sel_line_rects()
        if not rects:
            return False
        with self.d.edit(list(rects)):
            for p, rs in rects.items():
                page = self.doc[p]
                quads = [r.quad for r in rs]
                if kind == "highlight":
                    a = page.add_highlight_annot(quads=quads)
                elif kind == "underline":
                    a = page.add_underline_annot(quads=quads)
                else:
                    a = page.add_strikeout_annot(quads=quads)
                a.set_colors(stroke=rgb(color))
                a.update()
        self.clear_selection()
        return True

    def redact_selection(self):
        rects = self.sel_line_rects()
        if not rects:
            return
        with self.d.edit(list(rects)):
            for p, rs in rects.items():
                page = self.doc[p]
                for r in rs:
                    page.add_redact_annot(r, fill=(0, 0, 0), cross_out=False)
                page.apply_redactions(images=pymupdf.PDF_REDACT_IMAGE_PIXELS,
                                      graphics=pymupdf.PDF_REDACT_LINE_ART_NONE,
                                      text=pymupdf.PDF_REDACT_TEXT_REMOVE)
        self.clear_selection()

    def edit_line(self, pno, line):
        if abs(line["dir"][0] - 1) > 1e-3:
            self.message.emit("Rotated text can't be edited in place")
            return
        span = max(line["spans"], key=lambda s: len(s["text"].strip()))
        c = span["color"]
        color = QColor((c >> 16) & 255, (c >> 8) & 255, c & 255)
        disp = self.pdf_rect_to_disp(pno, line["bbox"])
        original = line["text"]
        flags = span.get("flags", 0)
        name = span.get("font", "")

        def done(text):
            if text == original:
                return
            self.replace_line(pno, line, text)
        self.open_editor(pno, disp, original, True, color, fonts.qt_family(name), span["size"], done,
                         bold=bool(flags & 16) or "bold" in name.lower(), italic=bool(flags & 2))

    def replace_line(self, pno, line, text):
        span = max(line["spans"], key=lambda s: len(s["text"].strip()))
        first = line["spans"][0]
        origin = pymupdf.Point(first["origin"])
        bbox = line["bbox"]
        c = span["color"]
        color = (((c >> 16) & 255) / 255, ((c >> 8) & 255) / 255, (c & 255) / 255)
        h = bbox.height
        band = pymupdf.Rect(bbox.x0 + 0.1, bbox.y0 + h * 0.3, bbox.x1 - 0.1, bbox.y1 - h * 0.3)
        with self.d.edit([pno]):
            page = self.doc[pno]
            page.add_redact_annot(band, cross_out=False)
            page.apply_redactions(images=pymupdf.PDF_REDACT_IMAGE_NONE, graphics=pymupdf.PDF_REDACT_LINE_ART_NONE,
                                  text=pymupdf.PDF_REDACT_TEXT_REMOVE)
            if text.strip():
                text = text.replace("\xa0", " ")  # fallback fonts often lack a no-break space glyph
                kw = fonts.resolve(self.doc, page, span, text)
                page.insert_text(origin, text, fontsize=span["size"], color=color, **kw)

    # ------------------------------------------------------------ input
    def _start_pan(self, pos):
        self._pan = (pos, self.horizontalScrollBar().value(), self.verticalScrollBar().value())
        self.viewport().setCursor(Qt.ClosedHandCursor)

    def mousePressEvent(self, e):
        self.setFocus()
        if e.button() == Qt.MiddleButton or (e.button() == Qt.LeftButton and (self._space or self.tool.name == "hand")):
            self._start_pan(e.position())
            return
        if e.button() == Qt.LeftButton:
            if self._ed:
                self.close_editor(True)
                return
            self.tool.press(self.hit(e.position()), e)
        elif e.button() == Qt.RightButton:
            self._context_menu(e)

    def mouseMoveEvent(self, e):
        if self._pan:
            start, h, v = self._pan
            d = e.position() - start
            self.horizontalScrollBar().setValue(int(h - d.x()))
            self.verticalScrollBar().setValue(int(v - d.y()))
            return
        if e.buttons() & Qt.LeftButton:
            self.tool.move(e)
        else:
            self.tool.hover(self.hit(e.position()))

    def mouseReleaseEvent(self, e):
        if self._pan:
            self._pan = None
            self.viewport().setCursor(Qt.OpenHandCursor if (self._space or self.tool.name == "hand") else self.tool.cursor)
            return
        if e.button() == Qt.LeftButton:
            self.tool.release(e)

    def mouseDoubleClickEvent(self, e):
        if e.button() == Qt.LeftButton:
            self.tool.double(self.hit(e.position()), e)

    def wheelEvent(self, e):
        if e.modifiers() & Qt.ControlModifier:
            f = 1.0015 ** e.angleDelta().y()
            self.set_zoom(self.zoom * f, e.position())
            return
        super().wheelEvent(e)

    def keyPressEvent(self, e):
        if self._ed:
            return
        if e.key() == Qt.Key_Space and not e.isAutoRepeat():
            self._space = True
            self.viewport().setCursor(Qt.OpenHandCursor)
            return
        if self.tool.key(e):
            return
        if e.key() in (Qt.Key_Delete, Qt.Key_Backspace) and self.annot_sel:
            self.delete_selected_annot()
            return
        if e.key() == Qt.Key_Escape:
            self.clear_selection()
            self.clear_annot_selection()
            self.tool.cancel()
            return
        super().keyPressEvent(e)

    def keyReleaseEvent(self, e):
        if e.key() == Qt.Key_Space and not e.isAutoRepeat():
            self._space = False
            self.viewport().setCursor(self.tool.cursor)
            return
        super().keyReleaseEvent(e)

    def _context_menu(self, e):
        h = self.hit(e.position())
        m = QMenu(self)
        if self.sel:
            m.addAction("Copy", self.copy_selection)
            m.addSeparator()
            for kind, label in (("highlight", "Highlight"), ("underline", "Underline"), ("strike", "Strikethrough")):
                m.addAction(label, lambda k=kind: self.markup_selection(k, self.settings.color(k)))
            m.addAction("Redact (black out)", self.redact_selection)
        elif h:
            an = self.annot_at(h.pno, h.pdf)
            if an:
                self.select_annot(h.pno, an[0], an[1], an[2])
                m.addAction("Delete annotation", self.delete_selected_annot)
            m.addAction("Select all text", self.select_all)
        if m.isEmpty():
            return
        m.exec(e.globalPosition().toPoint())
