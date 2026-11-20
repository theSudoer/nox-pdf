"""Build a sample PDF exercising text, tables, forms, links and rotation."""
import sys
import pymupdf

out = sys.argv[1]
d = pymupdf.open()
p = d.new_page()
p.insert_text((72, 80), "Quarterly Report", fontsize=24, fontname="hebo")
p.insert_text((72, 120), "The quick brown fox jumps over the lazy dog.", fontsize=12, fontname="tiro")
p.insert_text((72, 140), "Second line of body text for selection tests.", fontsize=12, fontname="helv")
# table
x0, y0 = 72, 180
rows = [["Item", "Qty", "Price"], ["Apples", "3", "1.20"], ["Pears", "10", "0.85"], ["Plums", "1,250", "12.50"]]
for r, row in enumerate(rows):
    for c, cell in enumerate(row):
        rect = pymupdf.Rect(x0 + c * 120, y0 + r * 22, x0 + (c + 1) * 120, y0 + (r + 1) * 22)
        p.draw_rect(rect, color=(0, 0, 0), width=0.7)
        p.insert_text((rect.x0 + 6, rect.y1 - 7), cell, fontsize=10)
# form fields
w = pymupdf.Widget(); w.field_type = pymupdf.PDF_WIDGET_TYPE_TEXT; w.field_name = "name"
w.rect = pymupdf.Rect(72, 300, 300, 322); w.field_value = ""; w.text_fontsize = 11
p.add_widget(w)
cb = pymupdf.Widget(); cb.field_type = pymupdf.PDF_WIDGET_TYPE_CHECKBOX; cb.field_name = "agree"
cb.rect = pymupdf.Rect(72, 335, 88, 351); p.add_widget(cb)
p.insert_text((95, 348), "I agree", fontsize=11)
p.insert_text((72, 392), "Go to page 2", fontsize=11, color=(0, 0, 1))
for i in range(2, 6):
    q = d.new_page()
    q.insert_text((72, 80), f"Page {i}", fontsize=20)
    q.insert_textbox(pymupdf.Rect(72, 110, 520, 700), ("Lorem ipsum dolor sit amet, consectetur adipiscing elit. " * 40), fontsize=11)
d[0].insert_link({"kind": pymupdf.LINK_GOTO, "from": pymupdf.Rect(72, 380, 200, 395), "page": 1})
d[3].set_rotation(90)
d.save(out)
print("ok", out)
