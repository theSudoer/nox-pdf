# Nox PDF

A small, fast, dark-themed PDF editor for Windows. Think of it as the parts of Acrobat Pro you actually use, without the rest.

![themes](assets/theme-preview/all.png)

## What it does

**View**: tabs, continuous scroll, thumbnails, smooth zoom (Ctrl+wheel), search (Ctrl+F), clickable links, print.

**Edit**
| Tool | Key | Notes |
|---|---|---|
| Select | V | Select/copy text, click form fields to fill them, drag notes/boxes/text to move, Del to delete |
| Hand | H | Or hold Space with any tool |
| Edit text | E | Click any line and retype it. Reuses the PDF's own font when it has the glyphs, else the matching Windows font |
| Add text | T | Text box anywhere; double-click to edit later |
| Highlight / Underline / Strike | K / U / X | Drag over text. Highlight also works as an area on scanned pages |
| Draw, Rectangle, Ellipse, Arrow | D / R / O / A | Colour and line width from the toolbar |
| Note | N | Sticky comment |
| Image | I | Click to place or drag to size |
| Sign | S | Draw or type a signature once; it's saved for next time |
| Erase | W | White-out that really removes the text/graphics underneath |
| Redact | B | Black-out that permanently removes the content |

Everything is undoable (Ctrl+Z / Ctrl+Y).

**Pages**: rotate, delete, duplicate, insert blank, insert from any file, extract, and drag thumbnails to reorder.

**Tools**: combine/merge, split, compress, password protect (AES-256) or remove a password, watermark, page numbers, flatten, metadata.

**Convert**
- PDF → Word (.docx), Excel (.xlsx, table detection), PNG/JPG, text, Markdown
- Word, Excel, PowerPoint, images, text, HTML, EPUB, XPS → PDF. Just open the file. Office files go through your installed Microsoft Office (LibreOffice also works).

## Install

```powershell
scripts\build.ps1                       # builds dist\NoxPDF\NoxPDF.exe
scripts\install.ps1 -Desktop            # installs to %LOCALAPPDATA%\Programs\NoxPDF + shortcuts
scripts\install.ps1 -RegisterOpenWith   # optional: adds Nox PDF to "Open with" for PDFs
```

Then launch it from Start, right-click the taskbar icon, and choose **Pin to taskbar**.

## Run from source

```powershell
py -3 -m venv .venv
.venv\Scripts\pip install -r requirements.txt
.venv\Scripts\python -m noxpdf [file.pdf]
.venv\Scripts\python tests\smoke.py tests\sample.pdf tests\out   # feature smoke test
```

## Built on

[PyMuPDF](https://github.com/pymupdf/PyMuPDF) (MuPDF engine, AGPL), [Qt / PySide6](https://doc.qt.io/qtforpython-6/) (LGPL), [pdf2docx](https://github.com/ArtifexSoftware/pdf2docx), [openpyxl](https://openpyxl.readthedocs.io/), [pywin32](https://github.com/mhammond/pywin32). Because of the AGPL dependency, keep this for personal use, or open-source it under AGPL if you ever distribute it.
