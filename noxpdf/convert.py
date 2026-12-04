"""Format conversions. Each function opens its own documents, so it is safe to run in a worker thread."""
import html as _html
import io
import os
import pathlib
import re
import shutil
import subprocess
import sys
import tempfile

import pymupdf

WORD = {".doc", ".docx", ".docm", ".dot", ".dotx", ".rtf", ".odt", ".wpd"}
EXCEL = {".xls", ".xlsx", ".xlsm", ".xlsb", ".ods"}
POWERPOINT = {".ppt", ".pptx", ".pptm", ".pps", ".ppsx", ".odp"}
MUPDF = {".xps", ".oxps", ".epub", ".mobi", ".fb2", ".cbz", ".svg"}
IMAGES = {".png", ".jpg", ".jpeg", ".bmp", ".gif", ".tif", ".tiff", ".webp", ".jxr", ".pnm", ".pbm", ".jp2", ".jpx"}
TEXT = {".txt", ".md", ".log", ".ini", ".json", ".xml", ".py", ".yaml", ".yml", ".csv"}  # csv as text: Excel would evaluate its formulas
HTML = {".html", ".htm"}

ALL_EXT = {".pdf"} | WORD | EXCEL | POWERPOINT | MUPDF | IMAGES | TEXT | HTML


def _globs(exts):
    return " ".join("*" + e for e in sorted(exts))


OPEN_FILTER = ";;".join([
    f"All supported ({_globs(ALL_EXT)})",
    "PDF (*.pdf)",
    f"Word ({_globs(WORD)})",
    f"Excel ({_globs(EXCEL)})",
    f"PowerPoint ({_globs(POWERPOINT)})",
    f"Images ({_globs(IMAGES)})",
    f"eBooks / XPS ({_globs(MUPDF)})",
    f"Text / HTML ({_globs(TEXT | HTML)})",
    "All files (*.*)",
])


def kind(path):
    e = os.path.splitext(path)[1].lower()
    for name, s in (("pdf", {".pdf"}), ("word", WORD), ("excel", EXCEL), ("powerpoint", POWERPOINT),
                    ("mupdf", MUPDF), ("image", IMAGES), ("text", TEXT), ("html", HTML)):
        if e in s:
            return name
    return None


# ------------------------------------------------------------------ office helpers
# a wrong password makes Office raise an error instead of showing a hidden prompt that hangs the app
_NO_PASSWORD = "nox"
_PROGID = {"word": "Word.Application", "excel": "Excel.Application", "powerpoint": "PowerPoint.Application"}


def office_has(app_kind):
    if sys.platform != "win32":
        return False
    import winreg
    try:
        winreg.CloseKey(winreg.OpenKey(winreg.HKEY_CLASSES_ROOT, _PROGID[app_kind] + r"\CLSID"))
        return True
    except OSError:
        return False


def find_soffice():
    for p in (shutil.which("soffice"), r"C:\Program Files\LibreOffice\program\soffice.exe",
              r"C:\Program Files (x86)\LibreOffice\program\soffice.exe"):
        if p and os.path.exists(p):
            return p
    return None


class _Com:
    def __enter__(self):
        import pythoncom
        pythoncom.CoInitialize()
        return self

    def __exit__(self, *a):
        import pythoncom
        pythoncom.CoUninitialize()


def _office_to_pdf_com(k, src, dst):
    import win32com.client
    with _Com():
        app = win32com.client.DispatchEx(_PROGID[k])
        try:
            # automation defaults to running macros with no prompt; never run a converted file's code
            app.AutomationSecurity = 3  # msoAutomationSecurityForceDisable
            if k == "word":
                app.Visible = False
                app.DisplayAlerts = 0
                try:
                    app.Options.UpdateLinksAtOpen = False  # no fetching linked files or remote content
                except Exception:
                    pass
                doc = app.Documents.Open(src, ConfirmConversions=False, ReadOnly=True, AddToRecentFiles=False,
                                         PasswordDocument=_NO_PASSWORD, Visible=False, NoEncodingDialog=True)
                try:
                    doc.ExportAsFixedFormat(OutputFileName=dst, ExportFormat=17, OptimizeFor=0,
                                            CreateBookmarks=1, DocStructureTags=True)
                finally:
                    doc.Close(SaveChanges=0)
            elif k == "excel":
                app.Visible = False
                app.DisplayAlerts = False
                app.AskToUpdateLinks = False
                wb = app.Workbooks.Open(src, UpdateLinks=0, ReadOnly=True, Password=_NO_PASSWORD,
                                        IgnoreReadOnlyRecommended=True, Notify=False)
                if wb is None:
                    raise RuntimeError(f"Excel could not open {os.path.basename(src)} (is it password-protected?)")
                try:
                    wb.ExportAsFixedFormat(0, dst)
                finally:
                    wb.Close(False)
            else:
                pres = app.Presentations.Open(src, ReadOnly=True, Untitled=False, WithWindow=False)
                try:
                    pres.SaveAs(dst, 32)
                finally:
                    pres.Close()
        finally:
            app.Quit()


_OOXML = {".docx", ".docm", ".dotx", ".xlsx", ".xlsm", ".pptx", ".pptm", ".ppsx"}


def _is_encrypted_ooxml(path):
    """A password-protected .docx/.xlsx/.pptx is an OLE container instead of a zip."""
    if os.path.splitext(path)[1].lower() not in _OOXML:
        return False
    with open(path, "rb") as f:
        return f.read(8) == b"\xd0\xcf\x11\xe0\xa1\xb1\x1a\xe1"


def office_to_pdf(src, dst):
    src, dst = os.path.abspath(src), os.path.abspath(dst)
    if _is_encrypted_ooxml(src):
        raise RuntimeError(f"{os.path.basename(src)} is password-protected. Remove the password in Office first.")
    k = kind(src)
    if office_has(k):
        _office_to_pdf_com(k, src, dst)
        return
    soffice = find_soffice()
    if soffice:
        with tempfile.TemporaryDirectory() as td:
            # a throwaway profile: never hand the job to an open LibreOffice, never use its macro settings
            profile = pathlib.Path(td, "profile").as_uri()
            subprocess.run([soffice, f"-env:UserInstallation={profile}", "--headless", "--norestore",
                            "--convert-to", "pdf", "--outdir", td, src],
                           check=True, timeout=300, creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
            out = os.path.join(td, os.path.splitext(os.path.basename(src))[0] + ".pdf")
            shutil.move(out, dst)
        return
    raise RuntimeError(f"Converting {os.path.splitext(src)[1]} files needs Microsoft Office or LibreOffice.")


# ------------------------------------------------------------------ anything -> PDF
def html_to_pdf(html_str, base_dir=None) -> bytes:
    story = pymupdf.Story(html=html_str, archive=base_dir)
    buf = io.BytesIO()
    writer = pymupdf.DocumentWriter(buf)
    box = pymupdf.paper_rect("a4")
    where = box + (54, 54, -54, -54)
    more = True
    while more:
        dev = writer.begin_page(box)
        more, _ = story.place(where)
        story.draw(dev)
        writer.end_page()
    writer.close()
    return buf.getvalue()


def text_to_pdf(text) -> bytes:
    body = _html.escape(text)
    return html_to_pdf(
        f'<pre style="font-family: monospace; font-size: 9.5pt; white-space: pre-wrap;">{body}</pre>')


def _read_text(path):
    with open(path, "rb") as f:
        raw = f.read()
    for enc in ("utf-8-sig", "utf-16", "cp1252"):
        try:
            return raw.decode(enc)
        except UnicodeError:
            continue
    return raw.decode("latin-1")


def to_pdf_bytes(src) -> bytes:
    k = kind(src)
    if k == "pdf":
        with open(src, "rb") as f:
            return f.read()
    if k in ("image", "mupdf"):
        d = pymupdf.open(src)
        try:
            return d.convert_to_pdf()
        finally:
            d.close()
    if k == "text":
        return text_to_pdf(_read_text(src))
    if k == "html":
        return html_to_pdf(_read_text(src), os.path.dirname(os.path.abspath(src)))
    if k in ("word", "excel", "powerpoint"):
        with tempfile.TemporaryDirectory() as td:
            out = os.path.join(td, "out.pdf")
            office_to_pdf(src, out)
            with open(out, "rb") as f:
                return f.read()
    # last resort: let MuPDF try
    d = pymupdf.open(src)
    try:
        return d.convert_to_pdf()
    finally:
        d.close()


def combine(paths) -> bytes:
    out = pymupdf.open()
    for p in paths:
        src = pymupdf.open(stream=to_pdf_bytes(p), filetype="pdf")
        out.insert_pdf(src)
        src.close()
    return out.tobytes(garbage=3, deflate=True)


# ------------------------------------------------------------------ PDF -> other
def pdf_to_docx(pdf_bytes, out):
    """Layout-preserving PDF -> Word using pdf2docx (no Office needed)."""
    import logging
    logging.getLogger().setLevel(logging.ERROR)
    from pdf2docx import Converter
    with tempfile.TemporaryDirectory() as td:
        src = os.path.join(td, "in.pdf")
        with open(src, "wb") as f:
            f.write(pdf_bytes)
        cv = Converter(src)
        try:
            cv.convert(out, multi_processing=False)
        finally:
            cv.close()
    return out


_NUM = re.compile(r"^-?[\d,]*\.?\d+$")


def _cell(v):
    if v is None:
        return None
    v = str(v).strip()
    if _NUM.match(v) and v.count(",") * 4 <= len(v):
        try:
            n = float(v.replace(",", ""))
            return int(n) if n.is_integer() and "." not in v else n
        except ValueError:
            pass
    return v


def pdf_to_xlsx(pdf_bytes, out):
    import openpyxl
    from openpyxl.utils import get_column_letter
    wb = openpyxl.Workbook()
    wb.remove(wb.active)
    d = pymupdf.open(stream=pdf_bytes, filetype="pdf")
    count = 0
    for page in d:
        try:
            tabs = page.find_tables()
        except Exception:
            continue
        for i, t in enumerate(tabs.tables):
            ws = wb.create_sheet(f"Page {page.number + 1} - Table {i + 1}"[:31])
            for row in t.extract():
                ws.append([_cell(c) for c in row])
            count += 1
    if count == 0:  # no tables: dump text lines, splitting on wide gaps
        ws = wb.create_sheet("Text")
        for page in d:
            for line in page.get_text("text", sort=True).splitlines():
                ws.append([_cell(c) for c in re.split(r"\s{3,}|\t", line.strip())] if line.strip() else [])
    for ws in wb.worksheets:
        for col in ws.columns:
            width = max((len(str(c.value)) for c in col if c.value is not None), default=8)
            ws.column_dimensions[get_column_letter(col[0].column)].width = min(max(width + 2, 8), 60)
    d.close()
    wb.save(out)
    return count


def pdf_to_images(pdf_bytes, out_dir, stem, fmt="png", dpi=150, pages=None):
    d = pymupdf.open(stream=pdf_bytes, filetype="pdf")
    pages = pages if pages is not None else range(d.page_count)
    files = []
    width = len(str(d.page_count))
    for i in pages:
        pix = d[i].get_pixmap(dpi=dpi, alpha=False)
        path = os.path.join(out_dir, f"{stem}_p{str(i + 1).zfill(width)}.{fmt}")
        if fmt == "jpg":
            pix.save(path, jpg_quality=90)
        else:
            pix.save(path)
        files.append(path)
    d.close()
    return files


def pdf_to_text(pdf_bytes, out):
    d = pymupdf.open(stream=pdf_bytes, filetype="pdf")
    with open(out, "w", encoding="utf-8") as f:
        for page in d:
            f.write(page.get_text("text", sort=True))
            f.write("\n\f\n")
    d.close()
    return out


def pdf_to_markdown(pdf_bytes, out):
    d = pymupdf.open(stream=pdf_bytes, filetype="pdf")
    try:
        import pymupdf4llm
        md = pymupdf4llm.to_markdown(d)
    except Exception:
        md = "\n\n---\n\n".join(p.get_text("text", sort=True) for p in d)
    with open(out, "w", encoding="utf-8") as f:
        f.write(md)
    d.close()
    return out
