"""Main window: menus, toolbar, tabs, home screen and all document-level commands."""
import os

from PySide6.QtCore import QPoint, QSize, Qt, QThread, QTimer, QUrl, Signal
from PySide6.QtGui import (QAction, QActionGroup, QColor, QDesktopServices, QIcon, QKeySequence, QPainter, QPixmap)
from PySide6.QtWidgets import (QApplication, QColorDialog, QComboBox, QDialog, QFileDialog, QFrame, QHBoxLayout,
                               QInputDialog, QLabel, QLineEdit, QMainWindow, QMenu, QMessageBox, QProgressDialog,
                               QPushButton, QSizePolicy, QStackedWidget, QTabBar, QToolBar, QToolButton, QVBoxLayout,
                               QWidget)

from . import dialogs, theme
from .icons import icon
from .paths import APP_NAME, settings
from .lazy import Lazy
from .settings import ZOOM_UNIT, ToolSettings

pymupdf = Lazy("pymupdf")
convert = Lazy("noxpdf.convert")

PDF_FILTER = "PDF (*.pdf)"
TOOLS = [
    # name, label, icon, shortcut
    ("select", "Select", "select", "V"),
    ("hand", "Hand (hold Space anywhere)", "hand", "H"),
    None,
    ("edit_text", "Edit text", "edit_text", "E"),
    ("add_text", "Add text", "add_text", "T"),
    None,
    ("highlight", "Highlight", "highlight", "K"),
    ("underline", "Underline", "underline", "U"),
    ("strike", "Strikethrough", "strike", "X"),
    None,
    ("draw", "Draw", "draw", "D"),
    ("rect", "Rectangle", "rect", "R"),
    ("ellipse", "Ellipse", "ellipse", "O"),
    ("arrow", "Arrow", "arrow", "A"),
    None,
    ("note", "Sticky note", "note", "N"),
    ("image", "Image", "image", "I"),
    ("sign", "Sign", "sign", "S"),
    None,
    ("erase", "Erase / white-out (removes content under it)", "erase", "W"),
    ("redact", "Redact (permanently blacks out content)", "redact", "B"),
]
SWATCHES = ["#ffd84d", "#ff4d4d", "#ff9f43", "#3ddc84", "#3aa0ff", "#a66bff", "#111111", "#ffffff"]


class Task(QThread):
    ok = Signal(object)
    fail = Signal(str)

    def __init__(self, fn, *a, **kw):
        super().__init__()
        self.fn, self.a, self.kw = fn, a, kw

    def run(self):
        try:
            self.ok.emit(self.fn(*self.a, **self.kw))
        except Exception as ex:
            msg = str(ex) or ex.__class__.__name__
            self.fail.emit(msg)


class Toast(QFrame):
    def __init__(self, parent):
        super().__init__(parent)
        self.setObjectName("card")
        lay = QHBoxLayout(self)
        lay.setContentsMargins(14, 8, 8, 8)
        self.label = QLabel()
        self.btn = QPushButton()
        self.btn.setObjectName("link")
        self.btn.setStyleSheet(f"color: {theme.ACCENT}; font-weight: 600;")
        lay.addWidget(self.label)
        lay.addWidget(self.btn)
        self._cb = None
        self.btn.clicked.connect(self._click)
        self.timer = QTimer(self, singleShot=True)
        self.timer.timeout.connect(self.hide)
        self.hide()

    def _click(self):
        if self._cb:
            self._cb()
        self.hide()

    def show_msg(self, text, action=None, cb=None, ms=3500):
        self.label.setText(text)
        self._cb = cb
        self.btn.setVisible(bool(action))
        self.btn.setText(action or "")
        self.adjustSize()
        p = self.parentWidget()
        self.move((p.width() - self.width()) // 2, p.height() - self.height() - 28)
        self.raise_()
        self.show()
        self.timer.start(ms if not action else max(ms, 6000))


class DocTab(QWidget):
    def __init__(self, d, settings, win):
        super().__init__()
        from .sidebar import ThumbPanel
        from .viewer import Viewer
        self.d = d
        lay = QHBoxLayout(self)
        lay.setContentsMargins(0, 0, 0, 0)
        lay.setSpacing(0)
        self.thumbs = ThumbPanel()
        self.viewer = Viewer(d, settings)
        lay.addWidget(self.thumbs)
        lay.addWidget(self.viewer, 1)
        self.thumbs.set_document(d)
        self.thumbs.page_clicked.connect(self.viewer.go_to)
        self.viewer.current_page_changed.connect(self.thumbs.set_current)

    def target_pages(self):
        sel = self.thumbs.selected_pages()
        return sel if len(sel) > 1 else [self.viewer.current_page]


class Home(QWidget):
    def __init__(self, win):
        super().__init__()
        self.win = win
        outer = QVBoxLayout(self)
        outer.addStretch(2)
        row = QHBoxLayout()
        row.addStretch()
        card = QFrame()
        card.setObjectName("card")
        card.setFixedWidth(520)
        cl = QVBoxLayout(card)
        cl.setContentsMargins(32, 28, 32, 28)
        cl.setSpacing(10)
        title = QLabel(APP_NAME)
        title.setObjectName("h1")
        sub = QLabel("Open a PDF - or any Word, Excel, PowerPoint, image or text file. Or just drop it here.")
        sub.setObjectName("muted")
        sub.setWordWrap(True)
        cl.addWidget(title)
        cl.addWidget(sub)
        cl.addSpacing(8)
        btns = QHBoxLayout()
        b_open = QPushButton(icon("open"), "  Open file")
        b_open.setObjectName("primary")
        b_open.clicked.connect(win.open_dialog)
        b_merge = QPushButton(icon("merge"), "  Combine files")
        b_merge.clicked.connect(win.merge_files)
        for b in (b_open, b_merge):
            b.setMinimumHeight(36)
            btns.addWidget(b)
        cl.addLayout(btns)
        cl.addSpacing(10)
        self.recent_label = QLabel("Recent")
        self.recent_label.setObjectName("muted")
        cl.addWidget(self.recent_label)
        self.recent_box = QVBoxLayout()
        self.recent_box.setSpacing(0)
        cl.addLayout(self.recent_box)
        row.addWidget(card)
        row.addStretch()
        outer.addLayout(row)
        outer.addStretch(3)

    def refresh(self, recent):
        while self.recent_box.count():
            w = self.recent_box.takeAt(0).widget()
            if w:
                w.deleteLater()
        items = [p for p in recent if os.path.exists(p)][:8]
        self.recent_label.setVisible(bool(items))
        for p in items:
            b = QPushButton(icon("file"), "  " + os.path.basename(p))
            b.setObjectName("link")
            b.setToolTip(p)
            b.clicked.connect(lambda _=False, path=p: self.win.open_path(path))
            self.recent_box.addWidget(b)


class MainWindow(QMainWindow):
    def __init__(self):
        super().__init__()
        self.setWindowTitle(APP_NAME)
        self.qs = settings()
        self.tool_settings = ToolSettings()
        self.tool_name = "select"
        self._tasks = set()
        self.setAcceptDrops(True)

        root = QWidget()
        root.setObjectName("root")
        v = QVBoxLayout(root)
        v.setContentsMargins(0, 0, 0, 0)
        v.setSpacing(0)
        self.tabbar = QTabBar()
        self.tabbar.setTabsClosable(False)
        self.tabbar.setDrawBase(False)
        self.tabbar.setMovable(True)
        self.tabbar.setDocumentMode(True)
        self.tabbar.setExpanding(False)
        self.tabbar.setElideMode(Qt.ElideMiddle)
        self.tabbar.currentChanged.connect(self._tab_changed)
        self.tabbar.tabCloseRequested.connect(self.close_tab)
        self.tabbar.tabMoved.connect(self._tab_moved)
        self.stack = QStackedWidget()
        self.home = Home(self)
        self.stack.addWidget(self.home)
        self.tabs: list[DocTab] = []
        v.addWidget(self.tabbar)
        v.addWidget(self.stack, 1)
        self.setCentralWidget(root)
        self.toast = Toast(root)

        self._build_actions()
        self._build_menus()
        self._build_toolbar()
        self.home.refresh(self.recent())
        self._update_ui()

        geo = self.qs.value("geometry")
        if geo:
            self.restoreGeometry(geo)
        else:
            self.resize(1360, 880)

    # ================================================================== helpers
    def tab(self) -> DocTab | None:
        i = self.tabbar.currentIndex()
        return self.tabs[i] if 0 <= i < len(self.tabs) else None

    def viewer(self):
        t = self.tab()
        return t.viewer if t else None

    def msg(self, text, action=None, cb=None):
        self.toast.show_msg(text, action, cb)

    def error(self, text):
        QMessageBox.warning(self, APP_NAME, text)

    def run_task(self, label, fn, *a, on_ok=None, **kw):
        prog = QProgressDialog(label, None, 0, 0, self)
        prog.setWindowTitle(APP_NAME)
        prog.setWindowModality(Qt.WindowModal)
        prog.setMinimumDuration(250)
        prog.setCancelButton(None)
        t = Task(fn, *a, **kw)
        self._tasks.add(t)

        def finish():
            prog.reset()
            prog.deleteLater()
            self._tasks.discard(t)
            t.fn = t.a = t.kw = None  # drop the document copy the worker was given
            t.wait()
            t.deleteLater()
            QApplication.restoreOverrideCursor()

        def ok(result):
            finish()
            if on_ok:
                on_ok(result)

        def fail(err):
            finish()
            self.error(err)
        t.ok.connect(ok)
        t.fail.connect(fail)
        QApplication.setOverrideCursor(Qt.BusyCursor)
        t.start()

    def recent(self):
        r = self.qs.value("recent", [])
        return [r] if isinstance(r, str) else list(r or [])

    def _add_recent(self, path):
        r = [p for p in self.recent() if os.path.normcase(p) != os.path.normcase(path)]
        r.insert(0, path)
        self.qs.setValue("recent", r[:15])
        self.home.refresh(r)
        self._fill_recent_menu()

    def _save_path(self, title, suggested, filt):
        t = self.tab()
        base = os.path.dirname(t.d.path) if t and t.d.path else self.qs.value("lastdir", os.path.expanduser("~/Documents"))
        path, _ = QFileDialog.getSaveFileName(self, title, os.path.join(base, suggested), filt)
        if path:
            self.qs.setValue("lastdir", os.path.dirname(path))
        return path

    def _stem(self):
        t = self.tab()
        return os.path.splitext(t.d.title)[0] if t else "document"

    def _done_file(self, path, text="Saved"):
        self.msg(f"{text}: {os.path.basename(path)}", "Open",
                 lambda: QDesktopServices.openUrl(QUrl.fromLocalFile(path)))

    # ================================================================== actions
    def _act(self, text, slot, shortcut=None, ic=None, doc=True, tip=None):
        a = QAction(text, self)
        if ic:
            a.setIcon(icon(ic))
        if shortcut:
            a.setShortcuts([QKeySequence(s) for s in shortcut] if isinstance(shortcut, (list, tuple)) else [QKeySequence(shortcut)])
        a.triggered.connect(lambda _=False: slot())
        if tip or shortcut:
            sc = shortcut[0] if isinstance(shortcut, (list, tuple)) else shortcut
            a.setToolTip(f"{tip or text.replace('...', '')}" + (f"  ({QKeySequence(sc).toString()})" if sc else ""))
        self.addAction(a)
        if doc:
            self.doc_actions.append(a)
        return a

    def _build_actions(self):
        self.doc_actions = []
        A = self._act
        self.a_open = A("Open...", self.open_dialog, QKeySequence.Open, "open", doc=False)
        self.a_save = A("Save", self.save, QKeySequence.Save, "save")
        self.a_save_as = A("Save as...", self.save_as, "Ctrl+Shift+S")
        self.a_close = A("Close tab", lambda: self.close_tab(self.tabbar.currentIndex()), "Ctrl+W")
        self.a_print = A("Print...", self.print_doc, QKeySequence.Print, "print")
        self.a_props = A("Document properties...", self.edit_metadata)
        self.a_quit = A("Exit", self.close, doc=False)
        self.a_undo = A("Undo", lambda: self.tab() and self.tab().d.undo(), QKeySequence.Undo, "undo")
        self.a_redo = A("Redo", lambda: self.tab() and self.tab().d.redo(), ["Ctrl+Y", "Ctrl+Shift+Z"], "redo")
        self.a_copy = A("Copy text", lambda: self.viewer() and self.viewer().copy_selection(), QKeySequence.Copy, "copy")
        self.a_selall = A("Select all text", lambda: self.viewer() and self.viewer().select_all(), QKeySequence.SelectAll)
        self.a_find = A("Find...", self.focus_search, QKeySequence.Find, "search")
        self.a_zin = A("Zoom in", lambda: self.viewer() and self.viewer().zoom_by(1.2), ["Ctrl+=", "Ctrl++"], "zoom_in")
        self.a_zout = A("Zoom out", lambda: self.viewer() and self.viewer().zoom_by(1 / 1.2), "Ctrl+-", "zoom_out")
        self.a_z100 = A("Actual size", lambda: self.viewer() and self.viewer().set_zoom(ZOOM_UNIT), "Ctrl+0")
        self.a_fitw = A("Fit width", lambda: self.viewer() and self.viewer().fit_width(), "Ctrl+1", "fit_width")
        self.a_fitp = A("Fit page", lambda: self.viewer() and self.viewer().fit_page(), "Ctrl+2", "fit_page")
        self.a_thumbs = A("Page thumbnails", self.toggle_thumbs, "F4", "sidebar")
        self.a_thumbs.setCheckable(True)
        self.a_thumbs.setChecked(self.qs.value("thumbs", "true") == "true")
        self.a_full = A("Full screen", self.toggle_full, "F11", doc=False)
        self.a_fitwin = A("Fit window to page", lambda: self.fit_window_to(), "Ctrl+3")
        self.a_autosize = A("Size window to each document", self._toggle_autosize, doc=False)
        self.a_autosize.setCheckable(True)
        self.a_autosize.setChecked(self.qs.value("autosize", "true") == "true")
        self.a_rot_r = A("Rotate right", lambda: self.rotate(90), "Ctrl+R", "rotate_cw")
        self.a_rot_l = A("Rotate left", lambda: self.rotate(-90), "Ctrl+Shift+R", "rotate_ccw")
        self.a_del_pages = A("Delete pages", self.delete_pages, None, "trash")
        self.a_dup = A("Duplicate page", self.duplicate_pages, None, "copy")
        self.a_blank = A("Insert blank page", self.insert_blank, None, "plus")
        self.a_ins_file = A("Insert pages from file...", self.insert_from_file, None, "file")
        self.a_extract = A("Extract pages to new PDF...", self.extract_pages, None, "pages")
        self.a_merge = A("Combine / merge files...", self.merge_files, None, "merge", doc=False)
        self.a_split = A("Split document...", self.split_doc, None, "split")
        self.a_compress = A("Compress / reduce size...", self.compress, None, "compress")
        self.a_protect = A("Protect with password...", self.protect, None, "lock")
        self.a_unprotect = A("Remove password", self.unprotect)
        self.a_watermark = A("Add watermark...", self.watermark)
        self.a_pagenum = A("Add page numbers...", self.page_numbers)
        self.a_flatten = A("Flatten annotations and forms", self.flatten)
        self.a_fillable = A("Make form fillable (detect boxes)", lambda: self.make_fillable(), None, "edit_text",
                            tip="Turn the empty boxes of a flat form into fields you can click and type in")
        self.a_to_word = A("To Word (.docx)...", self.export_word, None, "word")
        self.a_to_excel = A("To Excel (.xlsx)...", self.export_excel)
        self.a_to_img = A("To images (PNG / JPG)...", self.export_images, None, "image")
        self.a_to_txt = A("To plain text (.txt)...", lambda: self.export_simple("txt"))
        self.a_to_md = A("To Markdown (.md)...", lambda: self.export_simple("md"))
        self.a_from = A("Create PDF from file...", self.open_dialog, None, "convert", doc=False)

        self.tool_group = QActionGroup(self)
        self.tool_group.setExclusive(True)
        self.tool_actions = {}
        for t in TOOLS:
            if t is None:
                continue
            name, label, ic, sc = t
            a = QAction(icon(ic), label, self)
            a.setCheckable(True)
            a.setShortcut(QKeySequence(sc))
            a.setToolTip(f"{label}  ({sc})")
            a.triggered.connect(lambda _=False, n=name: self.choose_tool(n))
            self.tool_group.addAction(a)
            self.addAction(a)
            self.tool_actions[name] = a
            self.doc_actions.append(a)
        self.tool_actions["select"].setChecked(True)

    def _build_menus(self):
        mb = self.menuBar()
        m = mb.addMenu("File")
        m.addActions([self.a_open])
        self.recent_menu = m.addMenu("Open recent")
        self._fill_recent_menu()
        m.addSeparator()
        m.addActions([self.a_save, self.a_save_as])
        m.addSeparator()
        m.addActions([self.a_print, self.a_props])
        m.addSeparator()
        m.addActions([self.a_close, self.a_quit])

        m = mb.addMenu("Edit")
        m.addActions([self.a_undo, self.a_redo])
        m.addSeparator()
        m.addActions([self.a_copy, self.a_selall, self.a_find])

        m = mb.addMenu("View")
        m.addActions([self.a_zin, self.a_zout, self.a_z100, self.a_fitw, self.a_fitp])
        m.addSeparator()
        m.addActions([self.a_thumbs, self.a_full])
        m.addSeparator()
        m.addActions([self.a_fitwin, self.a_autosize])
        tm = m.addMenu("Theme")
        grp = QActionGroup(self)
        for key in theme.PALETTES:
            a = tm.addAction(self._swatch(theme.PALETTES[key]["ACCENT"]), key.capitalize())
            a.setCheckable(True)
            a.setChecked(key == theme.CURRENT)
            grp.addAction(a)
            a.triggered.connect(lambda _=False, k=key: self.set_theme(k))

        m = mb.addMenu("Pages")
        m.addActions([self.a_rot_r, self.a_rot_l])
        m.addSeparator()
        m.addActions([self.a_blank, self.a_ins_file, self.a_dup, self.a_extract])
        m.addSeparator()
        m.addAction(self.a_del_pages)

        m = mb.addMenu("Tools")
        m.addActions([self.a_merge, self.a_split, self.a_compress])
        m.addSeparator()
        m.addActions([self.a_protect, self.a_unprotect])
        m.addSeparator()
        m.addActions([self.a_fillable])
        m.addSeparator()
        m.addActions([self.a_watermark, self.a_pagenum, self.a_flatten])

        m = mb.addMenu("Convert")
        lbl = m.addAction("Export this PDF")
        lbl.setEnabled(False)
        m.addActions([self.a_to_word, self.a_to_excel, self.a_to_img, self.a_to_txt, self.a_to_md])
        m.addSeparator()
        lbl = m.addAction("Make a PDF")
        lbl.setEnabled(False)
        m.addActions([self.a_from, self.a_merge])

        self.page_menu = QMenu(self)
        self.page_menu.addActions([self.a_rot_r, self.a_rot_l, self.a_dup, self.a_blank, self.a_ins_file,
                                   self.a_extract])
        self.page_menu.addSeparator()
        self.page_menu.addAction(self.a_del_pages)

    def _fill_recent_menu(self):
        self.recent_menu.clear()
        items = [p for p in self.recent() if os.path.exists(p)]
        for p in items[:10]:
            a = self.recent_menu.addAction(os.path.basename(p))
            a.setToolTip(p)
            a.triggered.connect(lambda _=False, path=p: self.open_path(path))
        self.recent_menu.setEnabled(bool(items))

    def _build_toolbar(self):
        tb = QToolBar("Main")
        tb.setMovable(False)
        tb.setIconSize(QSize(19, 19))
        tb.setToolButtonStyle(Qt.ToolButtonIconOnly)
        tb.setContextMenuPolicy(Qt.PreventContextMenu)
        self.addToolBar(Qt.TopToolBarArea, tb)
        tb.addActions([self.a_open, self.a_save, self.a_print])
        tb.addSeparator()
        tb.addActions([self.a_undo, self.a_redo])
        tb.addSeparator()
        for t in TOOLS:
            if t is None:
                tb.addSeparator()
            else:
                tb.addAction(self.tool_actions[t[0]])

        # colour + size
        self.color_btn = QToolButton()
        self.color_btn.setPopupMode(QToolButton.InstantPopup)
        self.color_btn.setToolTip("Colour")
        cm = QMenu(self.color_btn)
        for c in SWATCHES:
            a = cm.addAction(self._swatch(c), c)
            a.triggered.connect(lambda _=False, col=c: self.set_color(QColor(col)))
        cm.addSeparator()
        cm.addAction("Custom...", self.custom_color)
        self.color_btn.setMenu(cm)
        self.color_act = tb.addWidget(self.color_btn)
        self.size_btn = QToolButton()
        self.size_btn.setPopupMode(QToolButton.InstantPopup)
        self.size_btn.setToolButtonStyle(Qt.ToolButtonTextOnly)
        self.size_btn.setMinimumWidth(44)
        self.size_btn.setMenu(QMenu(self.size_btn))
        self.size_btn.menu().aboutToShow.connect(self._fill_size_menu)
        self.size_act = tb.addWidget(self.size_btn)

        spacer = QWidget()
        spacer.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Preferred)
        tb.addWidget(spacer)

        tb.addAction(self.a_thumbs)
        tb.addAction(self.a_zout)
        self.zoom_box = QComboBox()
        self.zoom_box.setEditable(True)
        self.zoom_box.setFixedWidth(84)
        for z in (50, 75, 100, 125, 150, 200, 300, 400):
            self.zoom_box.addItem(f"{z}%", z)
        self.zoom_box.addItem("Fit width", "w")
        self.zoom_box.addItem("Fit page", "p")
        self.zoom_box.activated.connect(self._zoom_chosen)
        self.zoom_box.lineEdit().returnPressed.connect(self._zoom_typed)
        tb.addWidget(self.zoom_box)
        tb.addAction(self.a_zin)
        tb.addSeparator()
        self.page_edit = QLineEdit()
        self.page_edit.setFixedWidth(46)
        self.page_edit.setAlignment(Qt.AlignCenter)
        self.page_edit.returnPressed.connect(self._page_typed)
        self.page_total = QLabel(" / 0 ")
        self.page_total.setObjectName("muted")
        tb.addWidget(self.page_edit)
        tb.addWidget(self.page_total)
        tb.addSeparator()
        self.search = QLineEdit()
        self.search.setPlaceholderText("Find")
        self.search.setClearButtonEnabled(True)
        self.search.addAction(icon("search"), QLineEdit.LeadingPosition)
        self.search.setFixedWidth(170)
        self.search.returnPressed.connect(self._search)
        self.search.textChanged.connect(lambda t: (not t) and self._search_clear())
        tb.addWidget(self.search)
        self.search_count = QLabel("")
        self.search_count.setObjectName("muted")
        tb.addWidget(self.search_count)
        self.toolbar = tb
        self._update_style_buttons()

    @staticmethod
    def _swatch(c, size=16):
        pm = QPixmap(size * 2, size * 2)
        pm.fill(Qt.transparent)
        p = QPainter(pm)
        p.setRenderHint(QPainter.Antialiasing)
        p.setBrush(QColor(c))
        p.setPen(QColor(theme.BORDER) if QColor(c).lightness() < 60 else Qt.NoPen)
        p.drawEllipse(4, 4, size * 2 - 8, size * 2 - 8)
        p.end()
        pm.setDevicePixelRatio(2)
        return QIcon(pm)

    # ================================================================== tools
    def choose_tool(self, name):
        t = self.tab()
        kw = {}
        if name == "image":
            path, _ = QFileDialog.getOpenFileName(self, "Choose image", self.qs.value("lastdir", ""),
                                                  "Images (*.png *.jpg *.jpeg *.bmp *.gif *.webp *.tif *.tiff)")
            if not path:
                self.tool_actions[self.tool_name].setChecked(True)
                return
            kw = {"path": path}
            self.msg("Click to place, or drag to size the image")
        elif name == "sign":
            path = self._pick_signature()
            if not path:
                self.tool_actions[self.tool_name].setChecked(True)
                return
            kw = {"path": path, "default_width": 150}
            self.msg("Click to place your signature, or drag to size it")
        elif name in ("highlight", "underline", "strike") and t and t.viewer.sel:
            t.viewer.markup_selection(name, self.tool_settings.color(name))
        self.tool_name = name
        self.tool_actions[name].setChecked(True)
        if t:
            t.viewer.set_tool(name, **kw)
        self._update_style_buttons()

    def _pick_signature(self):
        sigs = dialogs.saved_signatures()
        m = QMenu(self)
        for p in reversed(sigs):
            a = m.addAction(QIcon(p), "")
            a.setData(p)
        m.setStyleSheet("QMenu { icon-size: 160px 50px; } QMenu::item { padding: 6px 12px; }")
        if sigs:
            m.addSeparator()
        new = m.addAction(icon("plus"), "New signature...")
        clear = m.addAction("Delete saved signatures") if sigs else None
        btn = self.toolbar.widgetForAction(self.tool_actions["sign"])
        pos = btn.mapToGlobal(QPoint(0, btn.height())) if btn else self.cursor().pos()
        chosen = m.exec(pos) if sigs else new
        if chosen is None:
            return None
        if chosen is new:
            return dialogs.create_signature(self)
        if clear is not None and chosen is clear:
            if QMessageBox.question(self, APP_NAME, "Delete all saved signatures?") == QMessageBox.Yes:
                for p in sigs:
                    os.remove(p)
            return None
        return chosen.data()

    def set_color(self, c: QColor):
        v = self.viewer()
        if v and v.annot_sel and v.recolor_selected_annot(c):
            return
        self.tool_settings.set_color(self.tool_name, c)
        self._update_style_buttons()

    def custom_color(self):
        c = QColorDialog.getColor(self.tool_settings.color(self.tool_name), self, "Colour",
                                  QColorDialog.DontUseNativeDialog)
        if c.isValid():
            self.set_color(c)

    def _fill_size_menu(self):
        m = self.size_btn.menu()
        m.clear()
        ts = self.tool_settings
        if self.tool_name in ("add_text",):
            for s in (8, 9, 10, 11, 12, 14, 16, 18, 20, 24, 28, 36, 48, 72):
                a = m.addAction(f"{s} pt")
                a.setCheckable(True)
                a.setChecked(s == ts.font_size)
                a.triggered.connect(lambda _=False, v=s: (setattr(ts, "font_size", v), self._update_style_buttons()))
        else:
            for s in (0.5, 1, 1.5, 2, 3, 4, 6, 8, 12):
                a = m.addAction(f"{s:g} pt line")
                a.setCheckable(True)
                a.setChecked(s == ts.width)
                a.triggered.connect(lambda _=False, v=s: (setattr(ts, "width", float(v)), self._update_style_buttons()))

    def _update_style_buttons(self):
        n = self.tool_name
        has_doc = bool(getattr(self, "tabs", None))
        g = self.tool_settings.group(n)
        self.color_btn.setIcon(self._swatch(self.tool_settings.color(n).name()))
        self.color_act.setVisible(has_doc and (g in self.tool_settings.colors or n == "select"))
        if n == "add_text":
            self.size_btn.setText(f"{self.tool_settings.font_size}pt")
        elif n in ("draw", "rect", "ellipse", "arrow"):
            self.size_btn.setText(f"{self.tool_settings.width:g}pt")
        self.size_act.setVisible(has_doc and n in ("add_text", "draw", "rect", "ellipse", "arrow"))

    # ================================================================== documents
    def open_dialog(self):
        paths, _ = QFileDialog.getOpenFileNames(self, "Open", self.qs.value("lastdir", ""), convert.OPEN_FILTER)
        if paths:
            self.qs.setValue("lastdir", os.path.dirname(paths[0]))
        self.open_paths(paths)

    def open_paths(self, paths):
        for p in paths:
            self.open_path(p)

    def open_path(self, path):
        path = os.path.abspath(path)
        if not os.path.exists(path):
            self.error(f"File not found:\n{path}")
            return
        for i, t in enumerate(self.tabs):
            if t.d.path and os.path.normcase(t.d.path) == os.path.normcase(path):
                self.tabbar.setCurrentIndex(i)
                return
        k = convert.kind(path)
        if k == "pdf" or k is None:
            try:
                with open(path, "rb") as f:
                    data = f.read()
            except OSError as ex:
                self.error(str(ex))
                return
            if k is None and not data.startswith(b"%PDF"):
                self.run_task(f"Converting {os.path.basename(path)}...", convert.to_pdf_bytes, path,
                              on_ok=lambda b: self.add_doc(b, None, os.path.splitext(os.path.basename(path))[0] + ".pdf", True))
                return
            if self.add_doc(data, path):
                self._add_recent(path)
        else:
            name = os.path.splitext(os.path.basename(path))[0] + ".pdf"
            self.run_task(f"Converting {os.path.basename(path)} to PDF...", convert.to_pdf_bytes, path,
                          on_ok=lambda b: self.add_doc(b, None, name, True))

    def add_doc(self, data, path=None, title=None, dirty=False):
        from .document import Document, PasswordRequired
        pw = None
        for attempt in range(4):
            try:
                d = Document(data, path, title, pw)
                break
            except PasswordRequired:
                pw, ok = QInputDialog.getText(self, "Password", f"{os.path.basename(path or title or '')} is protected.\n"
                                              + ("Wrong password, try again:" if attempt else "Password:"),
                                              QLineEdit.Password)
                if not ok:
                    return False
            except Exception as ex:
                self.error(f"Could not open the file:\n{ex}")
                return False
        else:
            return False
        if dirty:
            d.set_dirty(True)
        tab = DocTab(d, self.tool_settings, self)
        tab.thumbs.setVisible(self.a_thumbs.isChecked())
        first = not self.tabs
        v = tab.viewer
        v.message.connect(self.msg)
        v.zoom_changed.connect(lambda z, t=tab: t is self.tab() and self._show_zoom(z))
        v.current_page_changed.connect(lambda p, t=tab: t is self.tab() and self._show_page(p))
        v.request_tool.connect(self.choose_tool)
        d.dirty_changed.connect(lambda _x, t=tab: self._retitle(t))
        d.history_changed.connect(self._update_ui)
        d.changed.connect(lambda _p, t=tab: t is self.tab() and self._show_page(t.viewer.current_page))
        tab.thumbs.delete_requested.connect(self.delete_pages)
        tab.thumbs.context_requested.connect(lambda pos: self.page_menu.exec(pos))
        self.tabs.append(tab)
        self.stack.addWidget(tab)
        idx = self.tabbar.addTab(d.title)
        xb = QToolButton()
        xb.setIcon(icon("x"))
        xb.setIconSize(QSize(13, 13))
        xb.setAutoRaise(True)
        xb.setStyleSheet("QToolButton { padding: 2px; border-radius: 4px; }")
        xb.clicked.connect(lambda _=False, t=tab: t in self.tabs and self.close_tab(self.tabs.index(t)))
        self.tabbar.setTabButton(idx, QTabBar.RightSide, xb)
        self.tabbar.setTabToolTip(idx, path or d.title)
        self._retitle(tab)
        self.tabbar.setCurrentIndex(idx)
        if self.tool_name not in ("image", "sign"):
            v.set_tool(self.tool_name)
        else:
            self.choose_tool("select")
        v.setFocus()
        if first and self.a_autosize.isChecked():
            QTimer.singleShot(0, lambda t=tab: self.fit_window_to(t))
        QTimer.singleShot(250, lambda t=tab: self._suggest_form(t))
        return True

    # ================================================================== window sizing
    def fit_window_to(self, tab=None):
        """Size the window around the document's first page, so the page sits in it without
        wasted canvas. Portrait pages get a tall, narrower window, landscape pages a wide one.
        Leaves a maximized or full-screen window alone."""
        tab = tab or self.tab()
        if not tab or tab not in self.tabs or tab is not self.tab():
            return
        if self.windowState() & (Qt.WindowMaximized | Qt.WindowFullScreen | Qt.WindowMinimized):
            return
        from .viewer import GAP
        v = tab.viewer
        if not v.pages:
            return
        scr = self.screen() or QApplication.primaryScreen()
        avail = scr.availableGeometry()
        frame_w = self.frameGeometry().width() - self.width()
        frame_h = self.frameGeometry().height() - self.height()
        # everything around the page canvas: menus, toolbar, tabs, thumbnails, scrollbar
        sb = v.verticalScrollBar().sizeHint().width()
        chrome_w = self.width() - v.viewport().width() + (0 if v.verticalScrollBar().isVisible() else sb)
        chrome_h = self.height() - v.viewport().height()
        max_w = avail.width() * 0.94 - frame_w
        max_h = avail.height() * 0.96 - frame_h
        # page size including the gap around it, which scales with the zoom
        pw, ph = v.pages[0].w + 2 * GAP, v.pages[0].h + 2 * GAP
        room_w, room_h = max_w - chrome_w, max_h - chrome_h
        z = min(room_w / pw, room_h / ph, 1.25 * ZOOM_UNIT)
        if z < 0.7 * ZOOM_UNIT:
            # Small screen: a whole page would be too small to read. Go as large as the
            # screen allows and read the page by scrolling at a comfortable width.
            z = min(room_w / pw, ZOOM_UNIT)
            w, h = pw * z + chrome_w, max_h
            mode = "width"
        else:
            w, h = pw * z + chrome_w, ph * z + chrome_h
            mode = "page"
        # never narrower than the toolbar, so no tool gets pushed into the overflow menu
        w = max(w, self.toolbar.sizeHint().width() + frame_w, 720)
        w, h = int(min(w, max_w)), int(min(max(h, 560), max_h))
        # keep the window centred where it was, then pull it fully onto the screen
        c = self.frameGeometry().center()
        x = min(max(c.x() - (w + frame_w) // 2, avail.left()), avail.right() + 1 - (w + frame_w))
        y = min(max(c.y() - (h + frame_h) // 2, avail.top()), avail.bottom() + 1 - (h + frame_h))
        self.move(x, y)
        self.resize(w, h)
        v.fit_mode = mode
        v._apply_fit()
        v.go_to(0)

    # ================================================================== flat forms
    def _suggest_form(self, tab):
        """Offer to make a flat form fillable when it has empty boxes but no fields."""
        if tab not in self.tabs or tab.d.page_count > 40:
            return
        from . import formdetect
        doc = tab.d.doc
        if formdetect.has_fields(doc):
            return
        try:
            n = sum(len(formdetect.detect(doc[i])[0]) for i in range(min(doc.page_count, 12)))
        except Exception:
            return
        if n >= 3:
            self.toast.show_msg(f"This looks like a form with {n} boxes to fill in", "Make fillable",
                                lambda: self.make_fillable(tab), ms=15000)

    def make_fillable(self, tab=None):
        tab = tab or self.tab()
        if not tab or tab not in self.tabs:
            return
        from . import formdetect
        with tab.d.edit(None):
            n = formdetect.apply(tab.d.doc)
        if n:
            self.choose_tool("select")
            self.msg(f"Added {n} fields. Click a box to type, Tab jumps to the next one")
        else:
            self.msg("No empty boxes found to turn into fields")

    def _retitle(self, tab):
        if tab not in self.tabs:
            return
        i = self.tabs.index(tab)
        self.tabbar.setTabText(i, ("● " if tab.d.dirty else "") + tab.d.title)
        if tab is self.tab():
            self.setWindowTitle(f"{tab.d.title} - {APP_NAME}")

    def _tab_moved(self, frm, to):
        self.tabs.insert(to, self.tabs.pop(frm))

    def _tab_changed(self, i):
        t = self.tab()
        if t:
            self.stack.setCurrentWidget(t)
            if self.tool_name in ("image", "sign"):
                self.choose_tool("select")
            elif t.viewer.tool.name != self.tool_name:
                t.viewer.set_tool(self.tool_name)
            self.setWindowTitle(f"{t.d.title} - {APP_NAME}")
            self._show_zoom(t.viewer.zoom)
            self._show_page(t.viewer.current_page)
            t.viewer.setFocus()
            self.search_count.setText("")
        else:
            self.stack.setCurrentWidget(self.home)
            self.setWindowTitle(APP_NAME)
        self._update_ui()

    def _update_ui(self):
        t = self.tab()
        for a in self.doc_actions:
            a.setEnabled(t is not None)
        self.a_undo.setEnabled(bool(t and t.d.can_undo()))
        self.a_redo.setEnabled(bool(t and t.d.can_redo()))
        for w in (self.zoom_box, self.page_edit, self.search):
            w.setEnabled(t is not None)
        if t is None:
            self.page_edit.setText("")
            self.page_total.setText("")
            self.zoom_box.setEditText("")
        self._update_style_buttons()
        self.tabbar.setVisible(bool(self.tabs))

    def _show_zoom(self, z):
        self.zoom_box.setEditText(f"{round(z / ZOOM_UNIT * 100)}%")

    def _show_page(self, p):
        t = self.tab()
        if not t:
            return
        self.page_edit.setText(str(p + 1))
        self.page_total.setText(f" / {t.d.page_count} ")

    def _zoom_chosen(self, i):
        v = self.viewer()
        if not v:
            return
        data = self.zoom_box.itemData(i)
        if data == "w":
            v.fit_width()
        elif data == "p":
            v.fit_page()
        else:
            v.set_zoom(data / 100 * ZOOM_UNIT)
        v.setFocus()

    def _zoom_typed(self):
        v = self.viewer()
        try:
            z = float(self.zoom_box.currentText().strip().rstrip("%"))
            v.set_zoom(z / 100 * ZOOM_UNIT)
        except (ValueError, AttributeError):
            pass
        if v:
            v.setFocus()

    def _page_typed(self):
        v = self.viewer()
        try:
            v.go_to(int(self.page_edit.text()) - 1)
            v.setFocus()
        except (ValueError, AttributeError):
            pass

    def focus_search(self):
        v = self.viewer()
        if v and v.sel:
            t = v.selected_text()
            if t and "\n" not in t and len(t) < 80:
                self.search.setText(t)
        self.search.setFocus()
        self.search.selectAll()

    def _search(self):
        v = self.viewer()
        if not v:
            return
        term = self.search.text().strip()
        if getattr(v, "_last_term", None) == term and v.hits:
            back = QApplication.keyboardModifiers() & Qt.ShiftModifier
            v.next_hit(-1 if back else 1)
        else:
            v._last_term = term
            QApplication.setOverrideCursor(Qt.WaitCursor)
            try:
                v.search(term)
            finally:
                QApplication.restoreOverrideCursor()
        self.search_count.setText(f" {v.hit_idx + 1}/{len(v.hits)} " if v.hits else (" no matches " if term else ""))

    def _search_clear(self):
        v = self.viewer()
        if v:
            v._last_term = None
            v.search("")
        self.search_count.setText("")

    def toggle_thumbs(self):
        on = self.a_thumbs.isChecked()
        self.qs.setValue("thumbs", "true" if on else "false")
        for t in self.tabs:
            t.thumbs.setVisible(on)

    def _toggle_autosize(self):
        on = self.a_autosize.isChecked()
        self.qs.setValue("autosize", "true" if on else "false")
        if on and len(self.tabs) == 1:
            self.fit_window_to()

    def set_theme(self, key):
        self.qs.setValue("theme", key)
        self.msg(f"{key.capitalize()} theme applies next time Nox PDF starts")

    def toggle_full(self):
        if self.isFullScreen():
            self.showNormal()
        else:
            self.showFullScreen()

    # ================================================================== save / close
    def save(self, tab=None):
        tab = tab or self.tab()
        if not tab:
            return False
        if not tab.d.path:
            return self.save_as(tab)
        try:
            tab.viewer.close_editor(True)
            tab.d.save()
        except Exception as ex:
            self.error(f"Could not save:\n{ex}")
            return False
        self.msg(f"Saved {tab.d.title}")
        return True

    def save_as(self, tab=None):
        tab = tab or self.tab()
        if not tab:
            return False
        path = self._save_path("Save as", tab.d.title if tab.d.title.lower().endswith(".pdf") else tab.d.title + ".pdf",
                               PDF_FILTER)
        if not path:
            return False
        try:
            tab.viewer.close_editor(True)
            tab.d.save(path)
        except Exception as ex:
            self.error(f"Could not save:\n{ex}")
            return False
        self._retitle(tab)
        self.tabbar.setTabToolTip(self.tabs.index(tab), path)
        self._add_recent(path)
        self.msg(f"Saved {tab.d.title}")
        return True

    def _confirm_close(self, tab):
        tab.viewer.close_editor(True)  # text still in an open editor counts as a change
        if not tab.d.dirty:
            return True
        self.tabbar.setCurrentIndex(self.tabs.index(tab))
        r = QMessageBox.question(self, APP_NAME, f"Save changes to {tab.d.title}?",
                                 QMessageBox.Save | QMessageBox.Discard | QMessageBox.Cancel, QMessageBox.Save)
        if r == QMessageBox.Save:
            return self.save(tab)
        return r == QMessageBox.Discard

    def close_tab(self, i):
        if not (0 <= i < len(self.tabs)):
            return
        tab = self.tabs[i]
        if not self._confirm_close(tab):
            return
        self.tabs.pop(i)
        self.tabbar.removeTab(i)
        self.stack.removeWidget(tab)
        tab.d.close()
        tab.deleteLater()
        self._tab_changed(self.tabbar.currentIndex())

    def closeEvent(self, e):
        for tab in list(self.tabs):
            if not self._confirm_close(tab):
                e.ignore()
                return
        self.qs.setValue("geometry", self.saveGeometry())
        e.accept()

    # ================================================================== drag & drop
    def dragEnterEvent(self, e):
        if e.mimeData().hasUrls():
            e.acceptProposedAction()

    def dropEvent(self, e):
        self.open_paths([u.toLocalFile() for u in e.mimeData().urls() if u.isLocalFile()])

    def resizeEvent(self, e):
        super().resizeEvent(e)
        if self.toast.isVisible():
            p = self.toast.parentWidget()
            self.toast.move((p.width() - self.toast.width()) // 2, p.height() - self.toast.height() - 28)

    # ================================================================== print
    def print_doc(self):
        t = self.tab()
        if not t:
            return
        t.viewer.close_editor(True)
        from PySide6.QtPrintSupport import QPrintDialog, QPrinter
        printer = QPrinter(QPrinter.HighResolution)
        printer.setDocName(t.d.title)
        dlg = QPrintDialog(printer, self)
        dlg.setMinMax(1, t.d.page_count)
        dlg.setFromTo(1, t.d.page_count)
        if dlg.exec() != QDialog.Accepted:
            return
        a, b = printer.fromPage(), printer.toPage()
        pages = range(a - 1, b) if a and b else range(t.d.page_count)
        dpi = min(printer.resolution(), 300)
        QApplication.setOverrideCursor(Qt.WaitCursor)
        try:
            from .viewer import to_qpixmap
            painter = QPainter(printer)
            for n, pno in enumerate(pages):
                if n:
                    printer.newPage()
                pm = to_qpixmap(t.d.doc[pno].get_pixmap(dpi=dpi, alpha=False))
                area = painter.viewport()
                s = min(area.width() / pm.width(), area.height() / pm.height())
                w, h = int(pm.width() * s), int(pm.height() * s)
                painter.drawPixmap((area.width() - w) // 2, (area.height() - h) // 2, w, h, pm)
            painter.end()
        finally:
            QApplication.restoreOverrideCursor()
        self.msg("Sent to printer")

    # ================================================================== page operations
    def rotate(self, delta):
        t = self.tab()
        if not t:
            return
        pages = t.target_pages()
        with t.d.edit(None):
            for p in pages:
                pg = t.d.doc[p]
                pg.set_rotation((pg.rotation + delta) % 360)

    def delete_pages(self):
        t = self.tab()
        if not t:
            return
        pages = t.target_pages()
        if len(pages) >= t.d.page_count:
            self.error("A PDF needs at least one page.")
            return
        if len(pages) > 1 and QMessageBox.question(self, APP_NAME, f"Delete {len(pages)} pages?") != QMessageBox.Yes:
            return
        with t.d.edit(None):
            t.d.doc.delete_pages(pages)

    def duplicate_pages(self):
        t = self.tab()
        if not t:
            return
        with t.d.edit(None):
            for p in sorted(t.target_pages(), reverse=True):
                t.d.doc.fullcopy_page(p, p + 1)

    def insert_blank(self):
        t = self.tab()
        if not t:
            return
        p = t.viewer.current_page
        r = t.d.doc[p].rect
        with t.d.edit(None):
            t.d.doc.new_page(p + 1, width=r.width, height=r.height)
        t.viewer.go_to(p + 1)

    def insert_from_file(self):
        t = self.tab()
        if not t:
            return
        path, _ = QFileDialog.getOpenFileName(self, "Insert pages from", self.qs.value("lastdir", ""), convert.OPEN_FILTER)
        if not path:
            return
        at = t.viewer.current_page + 1

        def done(data):
            src = pymupdf.open(stream=data, filetype="pdf")
            with t.d.edit(None):
                t.d.doc.insert_pdf(src, start_at=at)
            src.close()
            t.viewer.go_to(at)
        self.run_task("Preparing pages...", convert.to_pdf_bytes, path, on_ok=done)

    def extract_pages(self):
        t = self.tab()
        if not t:
            return
        sel = t.thumbs.selected_pages()
        default = ", ".join(str(p + 1) for p in sel) if len(sel) > 1 else str(t.viewer.current_page + 1)
        dlg = dialogs.FormDialog(self, "Extract pages", [("r", "Pages", dialogs.line(default, "e.g. 1-3, 7"))],
                                 "Extract", note="The extracted pages open as a new document.")
        if dlg.exec() != QDialog.Accepted:
            return
        try:
            pages = dialogs.parse_ranges(dlg.values()["r"], t.d.page_count)
        except ValueError as ex:
            self.error(str(ex))
            return
        new = pymupdf.open()
        for p in pages:
            new.insert_pdf(t.d.doc, from_page=p, to_page=p)
        self.add_doc(new.tobytes(garbage=3, deflate=True), None, f"{self._stem()} (extract).pdf", True)

    # ================================================================== tools menu
    def merge_files(self):
        dlg = dialogs.FileListDialog(self, "Combine files into one PDF", convert.OPEN_FILTER)
        t = self.tab()
        if t and t.d.path and not t.d.dirty:
            dlg.add_paths([t.d.path])
        if dlg.exec() != QDialog.Accepted or not dlg.paths():
            return
        self.run_task("Combining files...", convert.combine, dlg.paths(),
                      on_ok=lambda b: self.add_doc(b, None, "Combined.pdf", True))

    def split_doc(self):
        t = self.tab()
        if not t:
            return
        t.viewer.close_editor(True)
        mode = dialogs.combo([("Every N pages", "n"), ("One file per page", "each"), ("Custom ranges", "ranges")])
        n = dialogs.spin(1, 9999, 1)
        rng = dialogs.line("", "e.g. 1-3; 4-10; 11-")
        dlg = dialogs.FormDialog(self, "Split document", [("mode", "Split", mode), ("n", "N pages", n),
                                                          ("ranges", "Ranges", rng)], "Split",
                                 note="Custom ranges: separate the output files with ';'.")
        if dlg.exec() != QDialog.Accepted:
            return
        v = dlg.values()
        total = t.d.page_count
        try:
            if v["mode"] == "each":
                groups = [[i] for i in range(total)]
            elif v["mode"] == "n":
                groups = [list(range(i, min(i + v["n"], total))) for i in range(0, total, v["n"])]
            else:
                groups = [dialogs.parse_ranges(g, total) for g in v["ranges"].split(";") if g.strip()]
        except ValueError as ex:
            self.error(str(ex))
            return
        folder = QFileDialog.getExistingDirectory(self, "Save the parts in",
                                                  os.path.dirname(t.d.path) if t.d.path else "")
        if not folder:
            return
        data, stem = t.d.to_bytes(), self._stem()

        def work():
            src = pymupdf.open(stream=data, filetype="pdf")
            out = []
            for i, g in enumerate(groups, 1):
                new = pymupdf.open()
                for p in g:
                    new.insert_pdf(src, from_page=p, to_page=p)
                path = os.path.join(folder, f"{stem}_part{i}.pdf")
                new.save(path, garbage=3, deflate=True)
                out.append(path)
            return out
        self.run_task("Splitting...", work, on_ok=lambda files: self.msg(
            f"Created {len(files)} files", "Show folder", lambda: QDesktopServices.openUrl(QUrl.fromLocalFile(folder))))

    def compress(self):
        t = self.tab()
        if not t:
            return
        t.viewer.close_editor(True)
        level = dialogs.combo([("Balanced - images to 150 dpi", 150), ("Small - images to 96 dpi", 96),
                               ("Smallest - images to 72 dpi", 72), ("Lossless only - clean up", 0)])
        dlg = dialogs.FormDialog(self, "Compress PDF", [("dpi", "Level", level)], "Compress")
        if dlg.exec() != QDialog.Accepted:
            return
        out = self._save_path("Save compressed PDF", f"{self._stem()}_compressed.pdf", PDF_FILTER)
        if not out:
            return
        dpi = dlg.values()["dpi"]
        data = t.d.to_bytes()

        def work():
            d = pymupdf.open(stream=data, filetype="pdf")
            if dpi:
                q = {150: 75, 96: 65, 72: 55}[dpi]
                d.rewrite_images(dpi_threshold=dpi + 20, dpi_target=dpi, quality=q)
            try:
                d.subset_fonts()
            except Exception:
                pass
            d.save(out, garbage=4, deflate=True, deflate_images=True, deflate_fonts=True, use_objstms=1)
            d.close()
            return len(data), os.path.getsize(out)

        def ok(r):
            before, after = r
            pct = 100 - after * 100 // max(before, 1)
            self.msg(f"{before / 1e6:.1f} MB → {after / 1e6:.1f} MB ({pct}% smaller)", "Open",
                     lambda: QDesktopServices.openUrl(QUrl.fromLocalFile(out)))
        self.run_task("Compressing...", work, on_ok=ok)

    def protect(self):
        t = self.tab()
        if not t:
            return
        dlg = dialogs.FormDialog(self, "Protect with password",
                                 [("pw", "Password", dialogs.line(password=True)),
                                  ("pw2", "Confirm", dialogs.line(password=True))], "Protect",
                                 note="AES-256 encryption is applied when you save.")
        if dlg.exec() != QDialog.Accepted:
            return
        v = dlg.values()
        if not v["pw"] or v["pw"] != v["pw2"]:
            self.error("The passwords are empty or don't match.")
            return
        t.d.user_pw = t.d.owner_pw = v["pw"]
        t.d.set_dirty(True)
        self.msg("Password set - save to apply it", "Save now", self.save)

    def unprotect(self):
        t = self.tab()
        if not t:
            return
        if not (t.d.user_pw or t.d.owner_pw):
            self.msg("This document has no password")
            return
        t.d.user_pw = t.d.owner_pw = None
        t.d.set_dirty(True)
        self.msg("Password removed - save to apply", "Save now", self.save)

    def watermark(self):
        t = self.tab()
        if not t:
            return
        dlg = dialogs.FormDialog(self, "Add watermark", [
            ("text", "Text", dialogs.line("CONFIDENTIAL")),
            ("size", "Size", dialogs.spin(8, 300, 60, " pt")),
            ("op", "Opacity", dialogs.spin(5, 100, 18, " %")),
            ("angle", "Angle", dialogs.combo([("Diagonal", 45), ("Horizontal", 0), ("Vertical", 90)])),
            ("color", "Colour", dialogs.combo([("Grey", "#808080"), ("Red", "#d22"), ("Blue", "#2255cc"), ("Black", "#000")])),
            ("pages", "Pages", dialogs.line("", "all")),
        ], "Add")
        if dlg.exec() != QDialog.Accepted:
            return
        v = dlg.values()
        if not v["text"].strip():
            return
        try:
            pages = dialogs.parse_ranges(v["pages"], t.d.page_count)
        except ValueError as ex:
            self.error(str(ex))
            return
        c = QColor(v["color"])
        col = (c.redF(), c.greenF(), c.blueF())
        with t.d.edit(pages):
            for p in pages:
                page = t.d.doc[p]
                fs = v["size"]
                w = pymupdf.get_text_length(v["text"], "hebo", fs)
                box = page.rect * page.derotation_matrix
                ctr = pymupdf.Point((box.x0 + box.x1) / 2, (box.y0 + box.y1) / 2)
                start = pymupdf.Point(ctr.x - w / 2, ctr.y + fs * 0.35)
                angle = v["angle"] + page.rotation
                page.insert_text(start, v["text"], fontsize=fs, fontname="hebo", color=col,
                                 fill_opacity=v["op"] / 100, stroke_opacity=v["op"] / 100,
                                 morph=(ctr, pymupdf.Matrix(-angle) if angle else pymupdf.Identity))

    def page_numbers(self):
        t = self.tab()
        if not t:
            return
        dlg = dialogs.FormDialog(self, "Add page numbers", [
            ("pos", "Position", dialogs.combo([("Bottom centre", "bc"), ("Bottom right", "br"), ("Bottom left", "bl"),
                                               ("Top right", "tr"), ("Top centre", "tc")])),
            ("fmt", "Format", dialogs.combo(["{n}", "{n} / {total}", "Page {n}", "Page {n} of {total}", "- {n} -"])),
            ("size", "Size", dialogs.spin(6, 36, 10, " pt")),
            ("start", "Start at", dialogs.spin(0, 99999, 1)),
            ("pages", "Pages", dialogs.line("", "all")),
        ], "Add")
        if dlg.exec() != QDialog.Accepted:
            return
        v = dlg.values()
        try:
            pages = dialogs.parse_ranges(v["pages"], t.d.page_count)
        except ValueError as ex:
            self.error(str(ex))
            return
        total = len(pages) + v["start"] - 1
        fs = v["size"]
        with t.d.edit(pages):
            for k, p in enumerate(pages):
                page = t.d.doc[p]
                text = v["fmt"].format(n=k + v["start"], total=total)
                tw = pymupdf.get_text_length(text, "helv", fs)
                W, H = page.rect.width, page.rect.height
                m = 28
                x = {"c": (W - tw) / 2, "r": W - m - tw, "l": m}[v["pos"][1]]
                y = H - m + fs * 0.3 if v["pos"][0] == "b" else m + fs * 0.7
                pt = pymupdf.Point(x, y) * page.derotation_matrix
                page.insert_text(pt, text, fontsize=fs, fontname="helv", color=(0.15, 0.15, 0.15),
                                 rotate=page.rotation)

    def flatten(self):
        t = self.tab()
        if not t:
            return
        if QMessageBox.question(self, APP_NAME, "Flatten makes all annotations and form fields part of the page. "
                                "They will no longer be editable. Continue?") != QMessageBox.Yes:
            return
        with t.d.edit(None):
            t.d.doc.bake(annots=True, widgets=True)
        self.msg("Flattened")

    def edit_metadata(self):
        t = self.tab()
        if not t:
            return
        md = t.d.doc.metadata or {}
        keys = [("title", "Title"), ("author", "Author"), ("subject", "Subject"), ("keywords", "Keywords")]
        info = f"{t.d.page_count} pages · PDF {md.get('format', '')} · " \
               f"{'encrypted' if (t.d.user_pw or t.d.owner_pw) else 'not encrypted'}"
        if md.get("producer"):
            info += f"\nProduced by: {md['producer']}"
        dlg = dialogs.FormDialog(self, "Document properties", [(k, l, dialogs.line(md.get(k, "") or "")) for k, l in keys],
                                 "Apply", note=info)
        if dlg.exec() != QDialog.Accepted:
            return
        v = dlg.values()
        if all(v[k] == (md.get(k) or "") for k, _ in keys):
            return
        with t.d.edit([]):
            md.update(v)
            t.d.doc.set_metadata(md)

    # ================================================================== exports
    def export_word(self):
        t = self.tab()
        if not t:
            return
        t.viewer.close_editor(True)
        out = self._save_path("Export to Word", f"{self._stem()}.docx", "Word document (*.docx)")
        if out:
            self.run_task("Converting to Word...", convert.pdf_to_docx, t.d.to_bytes(), out,
                          on_ok=lambda p: self._done_file(out, "Exported"))

    def export_excel(self):
        t = self.tab()
        if not t:
            return
        t.viewer.close_editor(True)
        out = self._save_path("Export to Excel", f"{self._stem()}.xlsx", "Excel workbook (*.xlsx)")
        if not out:
            return

        def ok(n):
            self._done_file(out, f"Exported {n} table{'s' if n != 1 else ''}" if n else "No tables found - exported text")
        self.run_task("Extracting tables...", convert.pdf_to_xlsx, t.d.to_bytes(), out, on_ok=ok)

    def export_images(self):
        t = self.tab()
        if not t:
            return
        t.viewer.close_editor(True)
        dlg = dialogs.FormDialog(self, "Export pages as images", [
            ("fmt", "Format", dialogs.combo([("PNG", "png"), ("JPG", "jpg")])),
            ("dpi", "Resolution", dialogs.spin(36, 600, 150, " dpi")),
            ("pages", "Pages", dialogs.line("", "all")),
        ], "Export")
        if dlg.exec() != QDialog.Accepted:
            return
        v = dlg.values()
        try:
            pages = dialogs.parse_ranges(v["pages"], t.d.page_count)
        except ValueError as ex:
            self.error(str(ex))
            return
        folder = QFileDialog.getExistingDirectory(self, "Save images in", os.path.dirname(t.d.path) if t.d.path else "")
        if not folder:
            return
        self.run_task("Exporting images...", convert.pdf_to_images, t.d.to_bytes(), folder, self._stem(), v["fmt"],
                      v["dpi"], pages, on_ok=lambda files: self.msg(
                          f"Saved {len(files)} images", "Show folder",
                          lambda: QDesktopServices.openUrl(QUrl.fromLocalFile(folder))))

    def export_simple(self, ext):
        t = self.tab()
        if not t:
            return
        t.viewer.close_editor(True)
        names = {"txt": "Text (*.txt)", "md": "Markdown (*.md)"}
        out = self._save_path("Export", f"{self._stem()}.{ext}", names[ext])
        if not out:
            return
        fn = {"txt": convert.pdf_to_text, "md": convert.pdf_to_markdown}[ext]
        self.run_task("Exporting...", fn, t.d.to_bytes(), out, on_ok=lambda p: self._done_file(out, "Exported"))
