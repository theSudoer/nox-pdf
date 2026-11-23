"""Drive the UI through filling a flat form: python tests/form_fill.py <flat_form.pdf> <outdir>"""
import os
import shutil
import sys

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
os.environ["QT_QPA_PLATFORM"] = "offscreen"
os.environ["NOXPDF_PROFILE"] = "NoxPDF-test"
os.environ["QT_QPA_FONTDIR"] = os.path.join(os.environ.get("WINDIR", r"C:\Windows"), "Fonts")

import pymupdf
from PySide6.QtCore import Qt
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QApplication

from noxpdf import theme

src, outdir = sys.argv[1], sys.argv[2]
os.makedirs(outdir, exist_ok=True)
work = os.path.join(outdir, "form_copy.pdf")
shutil.copy(src, work)
app = QApplication(sys.argv)
theme.apply(app)
from noxpdf.mainwindow import MainWindow  # noqa: E402

ok = []


def check(name, cond):
    ok.append(bool(cond))
    print(("PASS " if cond else "FAIL ") + name)


def pump(n=40):
    for _ in range(n):
        app.processEvents()


w = MainWindow()
w.resize(1400, 900)
w.show()
w.open_path(work)
pump()
QTest.qWait(400)
check("suggests making it fillable", w.toast.isVisible() and "form" in w.toast.label.text())
w.make_fillable()
pump()
tab = w.tab()
v, d = tab.viewer, tab.d
fields = v.text_fields()
check(f"text fields created ({len(fields)})", len(fields) >= 4)


def open_field(i):
    p, x = fields[i]
    page = d.doc[p]
    wd = next(ww for ww in page.widgets() if ww.xref == x)
    wd._nox_page = page
    v.edit_widget(p, wd)
    pump()


def type_text(t):
    QTest.keyClicks(v._ed["w"], t)
    pump()


# first field: last name, then Tab to the next one
open_field(0)
check("editor opens on click", v._ed is not None)
type_text("MORGAN")
QTest.keyClick(v._ed["w"], Qt.Key_Tab)
pump(60)
check("Tab moves to next field", v._ed is not None)
v.close_editor(False)
pump()

# date of birth: comb boxes auto-advance DD -> MM -> YYYY
dob = [i for i, (p, x) in enumerate(fields)
       if next(ww for ww in d.doc[p].widgets() if ww.xref == x).field_name.startswith("Date of birth")]
open_field(dob[0])
for chunk in ("01", "01", "2000"):
    type_text(chunk)
    pump(60)
v.close_editor(True)
pump()
vals = [next(ww for ww in d.doc[fields[i][0]].widgets() if ww.xref == fields[i][1]).field_value for i in dob]
check(f"comb auto-advance filled DOB {vals}", vals == ["01", "01", "2000"])

# tick "Male"
page0 = d.doc[0]
male = next(ww for ww in page0.widgets() if ww.field_name == "Male")
male._nox_page = page0
v.edit_widget(0, male)
pump()
page0 = d.doc[0]
check("checkbox ticked", next(ww for ww in page0.widgets() if ww.field_name == "Male").field_value not in (False, "Off"))

# postcode row: grey hint hidden once filled
pc = next((i for i, (p, x) in enumerate(fields)
           if "Postcode" in d.doc[p].get_text("text", clip=next(ww for ww in d.doc[p].widgets() if ww.xref == x).rect)), None)
if pc is not None:
    open_field(pc)
    type_text("SW1A 1AA")
    v.close_editor(True)
    pump()

out = os.path.join(outdir, "form_filled.pdf")
d.save(out)
re = pymupdf.open(out)
vals = {ww.field_name: ww.field_value for p in re for ww in p.widgets()}
check("values survive save", vals.get("Last name") == "MORGAN" and vals.get("Male") not in (False, "Off", None))
re[0].get_pixmap(dpi=110, clip=pymupdf.Rect(30, 320, 560, 600)).save(os.path.join(outdir, "form_p1.png"))
d.set_dirty(False)
print(f"{sum(ok)}/{len(ok)} passed")
sys.exit(0 if all(ok) else 1)
