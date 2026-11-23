"""Build a small flat (non-fillable) form: labelled boxes, date cells, tick boxes, an address block."""
import sys
import pymupdf

d = pymupdf.open()
p = d.new_page(width=595, height=842)
grey = (0.58, 0.59, 0.6)


def box(r):
    p.draw_rect(r, color=grey, fill=(1, 1, 1), width=0.5)


p.insert_text((60, 80), "Last name", fontsize=10, fontname="hebo")
box(pymupdf.Rect(60, 88, 280, 104))
p.insert_text((60, 140), "Date of birth DD MM YYYY", fontsize=10, fontname="hebo")
x = 60
for group in (2, 2, 4):
    for _ in range(group):
        box(pymupdf.Rect(x, 148, x + 13.7, 164.5))
        x += 15.6
    x += 7
for i, lab in enumerate(("Male", "Female")):
    p.insert_text((60 + i * 90, 205), lab, fontsize=10)
    box(pymupdf.Rect(100 + i * 90, 192, 113.7 + i * 90, 208.5))
p.insert_text((330, 80), "Home address", fontsize=10, fontname="hebo")
r = pymupdf.Rect(330, 88, 546, 156)
p.draw_rect(r, fill=(1, 1, 1), color=None)
for y in (105, 122, 139):
    p.draw_line((330, y), (546, y), color=grey, width=0.5)
p.draw_rect(r, color=grey, width=0.5)
p.insert_text((334, 152), "Postcode", fontsize=7, color=(0.7, 0.7, 0.7))
p.insert_text((20, 92), "1", fontsize=8)
box(pymupdf.Rect(16, 84, 34, 95))      # a question-number tag: has text inside, must NOT become a field
d.save(sys.argv[1])
print("ok", sys.argv[1])
