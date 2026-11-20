"""Render README art from the real app: hero screenshot, home screen, feature crops and a banner.

Run: .venv/Scripts/python scripts/make_marketing.py
"""
import os
import sys

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
sys.path.insert(0, ROOT)
os.environ["QT_QPA_PLATFORM"] = "offscreen"
os.environ["NOXPDF_PROFILE"] = "NoxPDF-test"
os.environ["QT_QPA_FONTDIR"] = os.path.join(os.environ.get("WINDIR", r"C:\Windows"), "Fonts")
OUT = os.path.join(ROOT, "assets", "readme")
os.makedirs(OUT, exist_ok=True)

import pymupdf
from PySide6.QtCore import QPointF, QRectF, Qt
from PySide6.QtGui import QColor, QFont, QImage, QPainter, QTextCursor
from PySide6.QtWidgets import QApplication

from noxpdf import theme

theme.set_palette("graphite")
app = QApplication(sys.argv)
theme.apply(app)
from noxpdf.mainwindow import MainWindow  # noqa: E402


def sample_pdf(path):
    d = pymupdf.open()
    p = d.new_page()
    p.draw_rect(pymupdf.Rect(0, 0, 612, 6), color=None, fill=(0.42, 0.55, 1))
    p.insert_text((60, 78), "SERVICE AGREEMENT", fontsize=22, fontname="hebo", color=(0.1, 0.12, 0.18))
    p.insert_text((60, 98), "Northwind Studio  ·  Contract #2026-114", fontsize=10, fontname="helv", color=(0.45, 0.47, 0.52))
    body = [
        ("1. Scope", "The Studio will design and deliver a marketing website, including copywriting, "
                     "responsive layouts and a content management setup, as described in Schedule A."),
        ("2. Timeline", "Work begins on 1 December 2026 and the final handover is due no later than "
                        "28 February 2027. Milestones are listed in the table below."),
        ("3. Payment", "Invoices are payable within 14 days. Late payments accrue interest at 2% per month."),
    ]
    y = 140
    for head, text in body:
        p.insert_text((60, y), head, fontsize=12.5, fontname="hebo", color=(0.1, 0.12, 0.18))
        r = pymupdf.Rect(60, y + 8, 552, y + 70)
        p.insert_textbox(r, text, fontsize=10.5, fontname="tiro", color=(0.18, 0.2, 0.25), lineheight=1.45)
        y += 82
    rows = [["Milestone", "Due", "Amount"], ["Discovery & wireframes", "15 Dec 2026", "£2,400"],
            ["Design system", "20 Jan 2027", "£3,800"], ["Build & launch", "28 Feb 2027", "£5,200"]]
    y0 = y + 4
    for r_i, row in enumerate(rows):
        for c_i, cell in enumerate(row):
            w = (250, 120, 122)[c_i]
            x = 60 + sum((250, 120, 122)[:c_i])
            rect = pymupdf.Rect(x, y0 + r_i * 24, x + w, y0 + (r_i + 1) * 24)
            p.draw_rect(rect, color=(0.82, 0.84, 0.88), fill=(0.95, 0.96, 0.98) if r_i == 0 else None, width=0.6)
            p.insert_text((rect.x0 + 8, rect.y1 - 8), cell, fontsize=10, fontname="hebo" if r_i == 0 else "helv",
                          color=(0.15, 0.17, 0.22))
    y = y0 + 4 * 24 + 50
    p.insert_text((60, y), "Client signature", fontsize=10, fontname="helv", color=(0.45, 0.47, 0.52))
    p.draw_line((60, y + 46), (280, y + 46), color=(0.6, 0.62, 0.66), width=0.6)
    p.insert_text((330, y), "Date", fontsize=10, fontname="helv", color=(0.45, 0.47, 0.52))
    p.draw_line((330, y + 46), (552, y + 46), color=(0.6, 0.62, 0.66), width=0.6)
    for i in range(2, 5):
        q = d.new_page()
        q.insert_text((60, 78), f"Schedule {chr(63 + i)}", fontsize=18, fontname="hebo")
        q.insert_textbox(pymupdf.Rect(60, 100, 552, 760), "Deliverables, acceptance criteria and support terms. " * 30,
                         fontsize=10.5, fontname="tiro", lineheight=1.45)
    d.save(path)
    return y


def signature_png(path):
    img = QImage(900, 260, QImage.Format_ARGB32_Premultiplied)
    img.fill(Qt.transparent)
    p = QPainter(img)
    p.setRenderHint(QPainter.Antialiasing)
    f = QFont("Segoe Script")
    f.setPixelSize(150)
    p.setFont(f)
    p.setPen(QColor("#1a3fb0"))
    p.drawText(QRectF(0, 0, 900, 260), Qt.AlignCenter, "A. Morgan")
    p.end()
    img.save(path)


def pump(n=120):
    for _ in range(n):
        app.processEvents()


WORK = os.path.join(OUT, "_work")
os.makedirs(WORK, exist_ok=True)
pdf = os.path.join(WORK, "Service Agreement.pdf")
sig_y = sample_pdf(pdf)
sig = os.path.join(WORK, "sig.png")
signature_png(sig)

# --- home screen
w = MainWindow()
w.resize(1440, 900)
w.show()
pump()
w.grab().save(os.path.join(OUT, "home.png"))

# --- hero: a document mid-edit
w.open_path(pdf)
v = w.viewer()
d = w.tab().d
pump()
ws = v.words(0)
idx = [i for i, x in enumerate(ws) if x[4] in ("payable", "14", "days.")]
v.set_selection((0, idx[0]), (0, idx[-1]))
v.markup_selection("highlight", QColor("#ffd84d"))
ws = v.words(0)
i0 = next(i for i, x in enumerate(ws) if x[4] == "28")
i1 = next(i for i, x in enumerate(ws) if x[4] == "2027.")
v.set_selection((0, i0), (0, i1))
v.markup_selection("underline", QColor("#3aa0ff"))
# circle the "Amount" header, measured from the page so it sits exactly on the word
ax0, ay0, ax1, ay1 = next(x[:4] for x in v.words(0) if x[4] == "Amount")
cx, cy = (ax0 + ax1) / 2, (ay0 + ay1) / 2
rx, ry = (ax1 - ax0) / 2 + 12, (ay1 - ay0) / 2 + 6
red = QColor("#ff4d4d")
v.add_shape("ellipse", 0, QPointF(cx - rx, cy - ry), QPointF(cx + rx, cy + ry), red, 1.6)
# note above and to the right, with a straight arrow ending on the ellipse's upper-right edge
note_x, note_y = cx + 24, cy - 62
v.add_freetext(0, QPointF(note_x, note_y), "Check with finance", red, 11)
v.add_shape("arrow", 0, QPointF(note_x + 14, note_y + 18), QPointF(cx + rx * 0.72, cy - ry * 0.72), red, 1.6)
v.add_note(0, pymupdf.Point(560, 140), "Scope approved by Sam", QColor("#ffd84d"))
v.insert_image(0, QRectF(58, sig_y + 6, 210, 42), sig)
p0 = d.doc[0]
p0.insert_text((334, sig_y + 40), "20 Nov 2026", fontsize=13, fontname="helv", color=(0.1, 0.25, 0.7))
d.changed.emit({0})
d.save()
w.choose_tool("highlight")
v.clear_selection()
v.set_zoom(1.25)
v.go_to(0)
v.verticalScrollBar().setValue(v.verticalScrollBar().value() + 40)
pump(200)
for _ in range(12):
    w.tab().thumbs._render_some()
    pump(5)
w.grab().save(os.path.join(OUT, "hero.png"))

# --- edit text in place: show the inline editor on a line
w.choose_tool("edit_text")
ln = next(l for l in v.lines(0) if l["text"].startswith("Invoices"))
v.edit_line(0, ln)
pump(60)
ed = v._ed["w"]
ed.setPlainText("Invoices are payable within 30 days. Late payments accrue interest at 2% per month.")
ed.moveCursor(QTextCursor.End)
pump(60)
w.grab().save(os.path.join(OUT, "edit-text.png"))
v.close_editor(False)
d.set_dirty(False)
pump()
print("rendered to", OUT)
