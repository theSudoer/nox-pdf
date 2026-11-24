"""Pick the best font to re-insert edited text with.

Order: (1) the font already embedded in the PDF, if it has every glyph needed,
(2) a matching installed Windows font, (3) the closest base-14 font.
"""
import os
import re
import sys
from functools import lru_cache

import pymupdf

_SUBSET = re.compile(r"^[A-Z]{6}\+")


def clean(name: str) -> str:
    return _SUBSET.sub("", name or "")


def norm(name: str) -> str:
    s = clean(name).lower()
    s = re.sub(r"\((truetype|opentype)\)", "", s)
    s = s.replace("ps-", "-").replace("psmt", "").replace(",", "-")
    s = re.sub(r"mt$", "", s.strip())
    s = re.sub(r"[\s\-_]", "", s)
    s = s.replace("oblique", "italic").replace("regular", "")
    return s


@lru_cache(maxsize=1)
def system_fonts() -> dict:
    found = {}
    if sys.platform != "win32":
        return found
    import winreg

    windir = os.environ.get("WINDIR", r"C:\Windows")
    keys = [
        (winreg.HKEY_LOCAL_MACHINE, r"SOFTWARE\Microsoft\Windows NT\CurrentVersion\Fonts", os.path.join(windir, "Fonts")),
        (winreg.HKEY_CURRENT_USER, r"SOFTWARE\Microsoft\Windows NT\CurrentVersion\Fonts",
         os.path.join(os.environ.get("LOCALAPPDATA", ""), "Microsoft", "Windows", "Fonts")),
    ]
    for hive, key, base in keys:
        try:
            k = winreg.OpenKey(hive, key)
        except OSError:
            continue
        i = 0
        while True:
            try:
                name, val, _ = winreg.EnumValue(k, i)
            except OSError:
                break
            i += 1
            path = val if os.path.isabs(val) else os.path.join(base, val)
            if not path.lower().endswith((".ttf", ".otf", ".ttc")):
                continue
            for part in re.sub(r"\(.*?\)", "", name).split("&"):
                found.setdefault(norm(part), path)
    return found


def _base14(flags: int, name: str) -> str:
    n = name.lower()
    bold = bool(flags & 16) or "bold" in n or "black" in n or "heavy" in n
    italic = bool(flags & 2) or "italic" in n or "oblique" in n
    if flags & 8 or "courier" in n or "mono" in n or "consol" in n:
        fam = ("cour", "cobo", "coit", "cobi")
    elif flags & 4 or "times" in n or "serif" in n and "sans" not in n or "georgia" in n or "garamond" in n:
        fam = ("tiro", "tibo", "tiit", "tibi")
    else:
        fam = ("helv", "hebo", "heit", "hebi")
    return fam[(1 if bold else 0) + (2 if italic else 0)]


def _covers(font: pymupdf.Font, text: str) -> bool:
    return all(font.has_glyph(ord(c)) for c in set(text) if c != "\n")


def resolve(doc, page, span: dict, text: str) -> dict:
    """Return kwargs for page.insert_text(): fontname (+ fontfile) after registering buffers."""
    raw = span.get("font", "")
    target = clean(raw)
    # 1. reuse the embedded font
    try:
        for f in page.get_fonts(full=True):
            xref, basefont = f[0], f[3]
            if clean(basefont) != target:
                continue
            _n, ext, _t, buf = doc.extract_font(xref)
            if not buf or ext in ("n/a", ""):
                continue
            font = pymupdf.Font(fontbuffer=buf)
            if _covers(font, text):
                alias = f"NxE{xref}"
                page.insert_font(fontname=alias, fontbuffer=buf)
                return {"fontname": alias}
    except Exception:
        pass
    # 2. installed system font with the same name
    path = system_fonts().get(norm(raw))
    if path and not path.lower().endswith(".ttc"):
        try:
            if _covers(pymupdf.Font(fontfile=path), text):
                alias = "NxS" + re.sub(r"[^A-Za-z0-9]", "", norm(raw))[:20]
                return {"fontname": alias, "fontfile": path}
        except Exception:
            pass
    # 3. base-14 fallback, when it can draw every character
    b14 = _base14(span.get("flags", 0), raw)
    try:
        if _covers(pymupdf.Font(b14), text):
            return {"fontname": b14}
    except Exception:
        return {"fontname": b14}
    # 4. Unicode fallback (CJK, Greek, Cyrillic, symbols) so no character turns into a dot
    uni = pymupdf.Font("cjk")
    page.insert_font(fontname="NxUni", fontbuffer=uni.buffer)
    return {"fontname": "NxUni"}


def qt_family(span_font: str) -> str:
    """Best-effort family name for the on-screen editor."""
    n = clean(span_font)
    n = re.split(r"[-,]", n)[0]
    n = re.sub(r"(PSMT|MT|PS)$", "", n)
    n = re.sub(r"(?<=[a-z])(?=[A-Z])", " ", n) or "Arial"
    base14 = {"times": "Times New Roman", "times roman": "Times New Roman", "helvetica": "Arial",
              "courier": "Courier New", "symbol": "Symbol", "zapf dingbats": "Wingdings"}
    n = base14.get(n.lower(), n)
    from PySide6.QtGui import QFontDatabase
    if n not in QFontDatabase.families():
        low = span_font.lower()
        n = "Times New Roman" if ("times" in low or "serif" in low and "sans" not in low) else             "Courier New" if ("courier" in low or "mono" in low) else "Arial"
    return n
