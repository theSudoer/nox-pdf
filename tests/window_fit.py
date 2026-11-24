"""Window auto-sizing: opening a document sizes the window around its first page.

Run: .venv/Scripts/python tests/window_fit.py <outdir>
Uses the offscreen platform by default; set QT_QPA_PLATFORM=windows to try it on the real screen.
"""
import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
os.environ["NOXPDF_PROFILE"] = "NoxPDF-test"

import pymupdf
from PySide6.QtWidgets import QApplication

from noxpdf import theme
from noxpdf.mainwindow import MainWindow

outdir = sys.argv[1] if len(sys.argv) > 1 else os.path.join(os.path.dirname(__file__), "out")
os.makedirs(outdir, exist_ok=True)
app = QApplication(sys.argv)
theme.apply(app)
results = []


def check(name, cond, extra=""):
    results.append((name, bool(cond)))
    print(("PASS " if cond else "FAIL ") + name + (f"  [{extra}]" if extra else ""))


def pump(n=40):
    for _ in range(n):
        app.processEvents()


def make(path, w, h, pages=3):
    d = pymupdf.open()
    for i in range(pages):
        d.new_page(width=w, height=h).insert_text((40, 60), f"Page {i + 1}", fontsize=24)
    d.save(path)
    return path


docs = {
    "portrait A4": make(os.path.join(outdir, "fit_a4.pdf"), 595, 842),
    "landscape": make(os.path.join(outdir, "fit_land.pdf"), 842, 595),
    "slide 16:9": make(os.path.join(outdir, "fit_slide.pdf"), 960, 540, 1),
}
avail = app.primaryScreen().availableGeometry()
print(f"screen available: {avail.width()}x{avail.height()}")

for label, path in docs.items():
    win = MainWindow()
    win.a_autosize.setChecked(True)
    win.resize(1360, 880)
    win.show()
    pump()
    win.open_path(path)
    pump(80)
    v = win.viewer()
    fg = win.frameGeometry()
    page = v.mapFromScene(v.pages[0].sceneBoundingRect()).boundingRect()
    vp = v.viewport().rect()
    check(f"{label}: window on screen", avail.contains(fg) or avail.intersected(fg) == fg,
          f"{fg.width()}x{fg.height()} at {fg.x()},{fg.y()}")
    if v.fit_mode == "page":
        check(f"{label}: whole first page visible", vp.contains(page), f"page {page.width()}x{page.height()} "
              f"in viewport {vp.width()}x{vp.height()}")
        spare = (vp.width() - page.width(), vp.height() - page.height())
        # either the width or the height is used up (no big empty canvas on every side)
        check(f"{label}: page fills the canvas", min(spare) < 60, f"spare {spare}")
    else:
        check(f"{label}: page fills the width", vp.width() - page.width() < 60)
    hs = v.horizontalScrollBar()
    check(f"{label}: no horizontal scrollbar", not hs.isVisible(),
          f"range {hs.minimum()}..{hs.maximum()}")
    check(f"{label}: toolbar not cut off", win.toolbar.width() >= win.toolbar.sizeHint().width() - 2
          or win.width() >= avail.width() * 0.9)
    win.grab().save(os.path.join(outdir, f"fit_{label.split()[0]}.png"))
    # a second document must not resize the window again
    before = win.size()
    win.open_path(docs["slide 16:9"] if label != "slide 16:9" else docs["portrait A4"])
    pump(40)
    check(f"{label}: second tab keeps the size", win.size() == before)
    for t in list(win.tabs):
        t.d.set_dirty(False)
    win.close()

failed = [n for n, ok in results if not ok]
print(f"\n{len(results) - len(failed)}/{len(results)} passed")
sys.exit(1 if failed else 0)
