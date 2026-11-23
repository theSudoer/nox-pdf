"""Turn the drawn boxes of a flat (non-fillable) form into real form fields.

Finds, from the page's vector drawings:
  * text boxes  - empty rectangles about one text line tall (also rows of a box split by inner lines)
  * comb boxes  - runs of equal cells a couple of points apart (dates, NI numbers), one field per run
  * check boxes - lone small squares
  * blank lines - thin underlines with nothing written on them
A box only counts if it is empty: dark text inside means it's a label, not a place to write.
Light-grey hint text ("Postcode") is allowed.
"""
import re

import pymupdf

TEXT_H = (11.0, 30.0)     # one-line text box height range (pt)
CHECK = (7.0, 24.0)       # check box side range (pt)
COMB_GAP = 4.5            # max gap between cells of one comb run (pt)


def _lum(c):
    if isinstance(c, int):
        c = ((c >> 16) & 255) / 255, ((c >> 8) & 255) / 255, (c & 255) / 255
    return 0.2126 * c[0] + 0.7152 * c[1] + 0.0722 * c[2]


def _key(r):
    return tuple(round(v, 0) for v in r)


def _page_text(page):
    """[(Rect, text, is_dark)] per line."""
    out = []
    for b in page.get_text("dict")["blocks"]:
        for ln in b.get("lines", []):
            spans = [s for s in ln["spans"] if s["text"].strip()]
            if not spans:
                continue
            dark = any(_lum(s["color"]) < 0.55 for s in spans)
            out.append((pymupdf.Rect(ln["bbox"]), "".join(s["text"] for s in spans).strip(), dark))
    return out


def _has_dark_text(rect, lines):
    inner = rect + (1, 1, -1, -1)
    for r, _t, dark in lines:
        if dark and inner.intersects(r) and (r & inner).get_area() > 0.4 * r.get_area():
            return True
    return False


def _shapes(page):
    """Candidate rectangles and horizontal lines from the page drawings."""
    rects, hlines = {}, []
    for g in page.get_drawings():
        if g.get("fill") and _lum(g["fill"]) < 0.8 and g.get("fill_opacity", 1) > 0.2:
            fill_dark = True
        else:
            fill_dark = False
        for it in g["items"]:
            if it[0] == "re":
                r = pymupdf.Rect(it[1]).normalize()
                if r.width < 5 or r.height < 5 or fill_dark:
                    continue
                if g.get("color") is None and not g.get("fill"):
                    continue
                rects.setdefault(_key(r), r)
            elif it[0] == "l":
                p1, p2 = it[1], it[2]
                if abs(p1.y - p2.y) < 0.6 and abs(p1.x - p2.x) > 20:
                    w = g.get("width") or 1
                    hlines.append((min(p1.x, p2.x), max(p1.x, p2.x), (p1.y + p2.y) / 2, w))
            elif it[0] == "qu":
                r = it[1].rect
                if r.width >= 5 and r.height >= 5 and not fill_dark:
                    rects.setdefault(_key(r), r)
    # a filled rect + a stroked rect of the same size count once; drop page-sized frames
    pr = page.rect
    return [r for r in rects.values() if r.width < pr.width * 0.9 or r.height < pr.height * 0.5], hlines


def _split_rows(r, hlines):
    ys = sorted({round(y, 1) for x0, x1, y, w in hlines
                 if r.y0 + 4 < y < r.y1 - 4 and x0 <= r.x0 + r.width * 0.06 and x1 >= r.x1 - r.width * 0.06})
    if not ys:
        return [r]
    edges = [r.y0] + ys + [r.y1]
    return [pymupdf.Rect(r.x0, a, r.x1, b) for a, b in zip(edges, edges[1:]) if b - a > 6]


def _label(field, lines, used):
    """Nearest text to the left on the same row, else just above."""
    best, bd = None, 1e9
    for r, t, dark in lines:
        if not dark or len(t) > 90 or not re.sub(r"[\d\W_]", "", t):
            continue  # skip question numbers like "1" or "12"
        cy = (field.y0 + field.y1) / 2
        if r.x1 <= field.x0 + 2 and r.y0 - 3 <= cy <= r.y1 + 3:          # left, same row
            d = field.x0 - r.x1
            if d < 260 and d < bd:
                best, bd = t, d
        elif r.y1 <= field.y0 + 2 and field.y0 - r.y1 < 45 and r.x0 < field.x1 and r.x1 > field.x0 - 10:  # above
            d = (field.y0 - r.y1) * 1.5 + 40
            if d < bd:
                best, bd = t, d
    best = re.sub(r"^\d+\s*", "", best or "")
    # PDF field names: no dots (they nest fields) and no brackets (they end the string)
    name = re.sub(r"\s+", " ", re.sub(r"[^A-Za-z0-9 _-]", "", best or "Field")).strip()[:40] or "Field"
    base, n = name, 2
    while name in used:
        name = f"{base} {n}"
        n += 1
    used.add(name)
    return name


def detect(page):
    lines = _page_text(page)
    rects, hlines = _shapes(page)

    # outer boxes that merely contain other boxes (tables, panels) are containers, not fields
    def contains_other(r):
        return any(o is not r and r.contains(o) and o.get_area() < r.get_area() * 0.9 for o in rects)

    texts, cells = [], []
    for r in rects:
        if _has_dark_text(r, lines):
            continue
        w, h = r.width, r.height
        if CHECK[0] <= w <= CHECK[1] and CHECK[0] <= h <= CHECK[1] and 0.55 <= w / h <= 1.6:
            cells.append(r)
        elif w >= 40:
            for row in _split_rows(r, hlines):
                if TEXT_H[0] <= row.height <= TEXT_H[1] and not contains_other(row) and not _has_dark_text(row, lines):
                    texts.append(row)

    # group cells into horizontal runs
    cells.sort(key=lambda r: (round(r.y0), r.x0))
    runs, used_cells = [], set()
    for i, c in enumerate(cells):
        if i in used_cells:
            continue
        run = [c]
        used_cells.add(i)
        while True:
            last = run[-1]
            nxt = next((j for j, o in enumerate(cells) if j not in used_cells and abs(o.y0 - last.y0) < 1
                        and abs(o.height - last.height) < 1 and abs(o.width - last.width) < 1
                        and 0 <= o.x0 - last.x1 <= COMB_GAP), None)
            if nxt is None:
                break
            run.append(cells[nxt])
            used_cells.add(nxt)
        runs.append(run)

    def near_comb(c):
        """A lone cell right next to a comb run (e.g. the NI number's final letter) is part of it."""
        return any(len(o) > 1 and abs(o[0].y0 - c.y0) < 1 and abs(o[0].height - c.height) < 1
                   and (0 <= c.x0 - o[-1].x1 <= 14 or 0 <= o[0].x0 - c.x1 <= 14) for o in runs)

    fields = []
    for run in runs:
        if len(run) == 1 and near_comb(run[0]):
            fields.append({"kind": "comb", "rect": run[0], "maxlen": 1})
        elif len(run) == 1:
            fields.append({"kind": "check", "rect": run[0]})
        else:
            fields.append({"kind": "comb", "rect": pymupdf.Rect(run[0].x0, run[0].y0, run[-1].x1, run[-1].y1),
                           "maxlen": len(run)})
    for r in texts:
        fields.append({"kind": "text", "rect": r})

    # blank underlines ("Name ________"): thin, not part of a box, nothing written just above
    box_edges = rects
    for x0, x1, y, w in hlines:
        if w > 1.2 or x1 - x0 < 50:
            continue
        if any(abs(y - b.y0) < 1.5 or abs(y - b.y1) < 1.5 or (b.y0 < y < b.y1 and b.x0 - 1 <= x0 and x1 <= b.x1 + 1)
               for b in box_edges):
            continue
        area = pymupdf.Rect(x0, y - 15, x1, y - 0.5)
        if any(r.intersects(area) for r, _t, _d in lines):
            continue
        if any(f["rect"].intersects(area) for f in fields):
            continue
        fields.append({"kind": "text", "rect": area})

    mid = page.rect.width / 2 - 10
    fields.sort(key=lambda f: (f["rect"].x0 >= mid, round(f["rect"].y0 / 4), f["rect"].x0))
    return fields, lines


def has_fields(doc):
    return any(True for p in doc for _w in p.widgets())


def detect_doc(doc):
    return {p.number: detect(p) for p in doc}


def apply(doc, found=None):
    """Create widgets for detected fields. Returns how many were added."""
    found = found or detect_doc(doc)
    used = {w.field_name for p in doc for w in p.widgets()}
    n = 0
    for pno, (fields, lines) in found.items():
        page = doc[pno]
        existing = [w.rect for w in page.widgets()]
        for f in fields:
            r = f["rect"]
            if any(r.intersects(e) and (r & e).get_area() > 0.3 * r.get_area() for e in existing):
                continue  # already a field here (running detection twice is harmless)
            w = pymupdf.Widget()
            w.field_name = _label(r, lines, used)
            w.rect = r
            w.border_width = 0
            w.border_color = None
            if f["kind"] == "check":
                w.field_type = pymupdf.PDF_WIDGET_TYPE_CHECKBOX
                w.field_value = False
                w.text_color = (0, 0, 0)
                inset = max(1.5, r.width * 0.12)
                w.rect = r + (inset, inset, -inset, -inset)
            else:
                w.field_type = pymupdf.PDF_WIDGET_TYPE_TEXT
                w.field_value = ""
                w.text_font = "Helv"
                w.text_color = (0.05, 0.05, 0.1)
                w.text_fontsize = round(min(11.0, max(7.0, r.height * 0.62)), 1)
                if f["kind"] == "comb":
                    w.text_maxlen = f["maxlen"]
                    w.field_flags |= pymupdf.PDF_TX_FIELD_IS_COMB
                    w.text_fontsize = round(min(12.0, r.height * 0.7), 1)
            annot = page.add_widget(w)
            if f["kind"] == "check":
                _cross_appearance(doc, annot.xref, w.rect)
            n += 1
    return n


def _cross_appearance(doc, xref, rect):
    """Draw an 'X' when ticked (forms like HMRC's ask for an X; MuPDF would draw a tick)."""
    w, h = rect.width, rect.height
    p = min(w, h) * 0.18
    lw = max(1.0, min(w, h) * 0.11)
    on = (f"q 0.05 0.05 0.1 RG {lw:.2f} w 1 J {p:.2f} {p:.2f} m {w - p:.2f} {h - p:.2f} l S "
          f"{p:.2f} {h - p:.2f} m {w - p:.2f} {p:.2f} l S Q").encode()
    xrefs = []
    for body in (on, b" "):
        x = doc.get_new_xref()
        doc.update_object(x, f"<</Type/XObject/Subtype/Form/BBox[0 0 {w:.2f} {h:.2f}]>>")
        doc.update_stream(x, body)
        xrefs.append(x)
    doc.xref_set_key(xref, "AP", f"<</N<</Yes {xrefs[0]} 0 R/Off {xrefs[1]} 0 R>>>>")
    doc.xref_set_key(xref, "MK", "<</CA(8)>>")
    doc.xref_set_key(xref, "AS", "/Off")
    doc.xref_set_key(xref, "V", "/Off")
