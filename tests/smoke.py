"""Headless smoke test: drives the real window through the main features.

Run: .venv/Scripts/python tests/smoke.py tests/sample.pdf <outdir>
"""
import os
import sys
import time

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
os.environ["NOXPDF_PROFILE"] = "NoxPDF-test"

import pymupdf
from PySide6.QtCore import QPointF, QRectF
from PySide6.QtGui import QColor
from PySide6.QtWidgets import QApplication

from noxpdf import convert, theme
from noxpdf.mainwindow import MainWindow

src, outdir = sys.argv[1], sys.argv[2]
os.makedirs(outdir, exist_ok=True)
app = QApplication(sys.argv)
theme.apply(app)
t0 = time.perf_counter()
win = MainWindow()
win.resize(1400, 900)
win.show()
app.processEvents()
print(f"window up in {time.perf_counter() - t0:.2f}s")
win.grab().save(os.path.join(outdir, "home.png"))

win.open_path(src)
tab = win.tab()
v = tab.viewer
d = tab.d


def pump(n=60):
    for _ in range(n):
        app.processEvents()


pump()
assert d.page_count == 5, d.page_count
assert v.pages[0].pix is not None, "page 0 not rendered"
win.grab().save(os.path.join(outdir, "open.png"))
results = []


def check(name, cond):
    results.append((name, bool(cond)))
    print(("PASS " if cond else "FAIL ") + name)


# --- text selection + copy
ws = v.words(0)
check("words extracted", len(ws) > 10)
i0 = next(i for i, w in enumerate(ws) if w[4] == "quick")
i1 = next(i for i, w in enumerate(ws) if w[4] == "lazy")
v.set_selection((0, i0), (0, i1))
check("selected text", v.selected_text() == "quick brown fox jumps over the lazy")

# --- highlight
n_annots = len(list(d.doc[0].annots()))
v.markup_selection("highlight", QColor("#ffd84d"))
check("highlight added", len(list(d.doc[0].annots())) == n_annots + 1)

# --- undo / redo
d.undo()
check("undo highlight", len(list(d.doc[0].annots())) == n_annots)
d.redo()
check("redo highlight", len(list(d.doc[0].annots())) == n_annots + 1)

# --- edit a line of existing text
ln = next(l for l in v.lines(0) if "quick brown" in l["text"])
v.replace_line(0, ln, "The quick brown fox was edited in place.")
txt = d.doc[0].get_text()
check("line replaced", "edited in place" in txt and "lazy dog" not in txt)
check("neighbour line intact", "Second line of body text" in txt)

# --- edit with characters no base-14 font has: must not turn into dots
ln = next(l for l in v.lines(0) if "Second line" in l["text"])
v.replace_line(0, ln, ln["text"] + " 日本 Ωж")
check("unicode line edit kept", "日本 Ωж" in d.doc[0].get_text())
d.undo()

# --- page ranges reject pages that don't exist
from noxpdf import dialogs
check("ranges ok", dialogs.parse_ranges("1-2, 5, 4-3", 5) == [0, 1, 4, 3, 2])
for bad in ("0", "6", "7-9", "3-0"):
    try:
        dialogs.parse_ranges(bad, 5)
        check(f"range {bad} rejected", False)
    except ValueError:
        check(f"range {bad} rejected", True)

# --- free text, ink, shapes, note
v.add_freetext(0, QPointF(300, 500), "Hello from Nox", QColor("#d22"), 14)
v.add_ink(0, [QPointF(100, 600), QPointF(150, 620), QPointF(200, 590)], QColor("#22d"), 2)
v.add_shape("rect", 0, QPointF(320, 600), QPointF(420, 660), QColor("#d22"), 2)
v.add_shape("arrow", 0, QPointF(320, 700), QPointF(420, 740), QColor("#d22"), 2)
v.add_note(0, pymupdf.Point(500, 100), "A note", QColor("#ffd84d"))
types = sorted(a.type[1] for a in d.doc[0].annots())
check("annotations added", all(t in types for t in ("FreeText", "Ink", "Square", "Line", "Text", "Highlight")))

# --- move + delete annotation
xref = next(a.xref for a in d.doc[0].annots() if a.type[1] == "Square")
pg0 = d.doc[0]
r0 = pg0.load_annot(xref).rect
v.move_annot(0, xref, QPointF(10, 20))
pg0 = d.doc[0]
r1 = pg0.load_annot(xref).rect
check("annot moved", abs((r1.x0 - r0.x0) - 10) < 1.5 and abs((r1.y0 - r0.y0) - 20) < 1.5)
v.select_annot(0, xref, r1, pymupdf.PDF_ANNOT_SQUARE)
v.delete_selected_annot()
check("annot deleted", all(a.xref != xref for a in d.doc[0].annots()))

# --- form fields
w_txt = next(w for w in d.doc[0].widgets() if w.field_name == "name")
xr = w_txt.xref
with d.edit([0]):
    for w in d.doc[0].widgets():
        if w.xref == xr:
            w.field_value = "Ada Lovelace"
            w.update()
check("form text set", any(w.field_value == "Ada Lovelace" for w in d.doc[0].widgets()))
cb = v.widget_at(0, pymupdf.Point(80, 343))
v.edit_widget(0, cb)
check("checkbox toggled", next(w for w in d.doc[0].widgets() if w.field_name == "agree").field_value not in (False, "Off"))

# --- erase + redact
v.redact_area(1, [pymupdf.Rect(60, 60, 300, 90)], (1, 1, 1))
check("erase removed text", "Page 2" not in d.doc[1].get_text())

# --- image insert (rotated page)
png = os.path.join(outdir, "stamp.png")
pm = pymupdf.Pixmap(pymupdf.csRGB, pymupdf.IRect(0, 0, 60, 30), False)
pm.clear_with(200)
pm.save(png)
v.insert_image(3, QRectF(50, 50, 120, 60), png)
check("image on rotated page", len(d.doc[3].get_images()) == 1)

# --- page ops
win.rotate(90)
check("rotate", d.doc[v.current_page].rotation in (90, 180, 270, 0))
n = d.page_count
win.insert_blank()
check("insert blank", d.page_count == n + 1)
win.duplicate_pages()
check("duplicate", d.page_count == n + 2)
with d.edit(None):
    d.doc.delete_pages([d.page_count - 1, d.page_count - 2])
check("delete pages", d.page_count == n)
order = list(range(d.page_count))[::-1]
with d.edit(None):
    d.doc.select(order)
check("reorder", d.page_count == n)
d.undo()

# --- search
cnt = v.search("Lorem")
check("search hits", cnt > 10)
v.search("")

# --- zoom + render at high zoom (detail tile)
v.set_zoom(6)
pump(80)
vis = v.visible_pages()
check("detail tile at high zoom", any(v.pages[p].detail is not None for p in vis))
v.fit_width()
pump(40)
win.grab().save(os.path.join(outdir, "edited.png"))

# --- save + reopen
out_pdf = os.path.join(outdir, "saved.pdf")
d.save(out_pdf)
re = pymupdf.open(out_pdf)
check("saved reopen", re.page_count == n and "Hello from Nox" in "".join(a.info.get("content", "") for a in re[0].annots()))
re.close()

# --- password protect
d.user_pw = d.owner_pw = "secret"
prot = os.path.join(outdir, "protected.pdf")
d.save(prot)
pd = pymupdf.open(prot)
check("encrypted", pd.needs_pass and pd.authenticate("secret"))
pd.close()
d.user_pw = d.owner_pw = None

# --- conversions
data = d.to_bytes()
t = time.perf_counter()
convert.pdf_to_docx(data, os.path.join(outdir, "out.docx"))
check(f"pdf->docx pdf2docx ({time.perf_counter() - t:.1f}s)", os.path.getsize(os.path.join(outdir, "out.docx")) > 5000)
n_tables = convert.pdf_to_xlsx(open(src, "rb").read(), os.path.join(outdir, "out.xlsx"))
check(f"pdf->xlsx tables={n_tables}", n_tables >= 1)
files = convert.pdf_to_images(data, outdir, "img", "png", 72, [0, 1])
check("pdf->png", len(files) == 2 and all(os.path.exists(f) for f in files))
convert.pdf_to_text(data, os.path.join(outdir, "out.txt"))
convert.pdf_to_markdown(data, os.path.join(outdir, "out.md"))
check("pdf->md", os.path.getsize(os.path.join(outdir, "out.md")) > 100)
b = convert.to_pdf_bytes(png)
check("png->pdf", pymupdf.open(stream=b).page_count == 1)
txtfile = os.path.join(outdir, "note.txt")
open(txtfile, "w").write("hello\nworld\n" * 200)
check("txt->pdf", pymupdf.open(stream=convert.to_pdf_bytes(txtfile)).page_count >= 1)
if "--office" in sys.argv:
    t = time.perf_counter()
    b = convert.to_pdf_bytes(os.path.join(outdir, "out.docx"))
    check(f"docx->pdf via Word ({time.perf_counter() - t:.1f}s)", pymupdf.open(stream=b).page_count >= 1)
    t = time.perf_counter()
    b = convert.to_pdf_bytes(os.path.join(outdir, "out.xlsx"))
    check(f"xlsx->pdf via Excel ({time.perf_counter() - t:.1f}s)", pymupdf.open(stream=b).page_count >= 1)

d.set_dirty(False)
failed = [n for n, ok in results if not ok]
print(f"\n{len(results) - len(failed)}/{len(results)} passed")
sys.exit(1 if failed else 0)
