<p align="center">
  <img src="assets/readme/banner.png" alt="Nox PDF: a fast, dark PDF editor for Windows" width="100%">
</p>

<p align="center">
  <img src="https://img.shields.io/badge/Windows-10%20%7C%2011-0f1117?style=flat-square&logo=windows11&logoColor=6c8cff" alt="Windows 10 | 11">
  <img src="https://img.shields.io/badge/launch-~0.85s-0f1117?style=flat-square&logoColor=6c8cff&color=6c8cff" alt="Launches in about 0.85s">
  <img src="https://img.shields.io/badge/accounts-none-0f1117?style=flat-square&color=3ddc84" alt="No account">
  <img src="https://img.shields.io/badge/cloud-never-0f1117?style=flat-square&color=3ddc84" alt="Never uploads">
  <img src="https://img.shields.io/badge/built%20with-PySide6%20%2B%20MuPDF-0f1117?style=flat-square" alt="Built with PySide6 and MuPDF">
</p>

<p align="center">
  <a href="#-what-it-does">Features</a> ·
  <a href="#-install">Install</a> ·
  <a href="#%EF%B8%8F-shortcuts">Shortcuts</a> ·
  <a href="#-themes">Themes</a> ·
  <a href="#-under-the-hood">Under the hood</a>
</p>

---

Most PDF editors are either a viewer that can't edit, or a subscription suite that takes ten seconds to open and wants you signed in. **Nox PDF** sits in between. It opens before you've let go of the mouse, edits the text that's already on the page, converts to and from Office formats, and then gets out of the way.

No account. No cloud. No upsell banners. Your files never leave your machine.

## ✦ What it does

### Edit the text that's already there
Click any line and retype it. Nox matches the original: it reuses the font embedded in the PDF when it has every glyph you typed, falls back to the same font installed on Windows, and only then to the closest standard face. Size, colour and position stay put.

<p align="center"><img src="assets/readme/edit-text-framed.png" alt="Editing a line of text in place" width="88%"></p>

### Mark it up
Highlight, underline and strike through text by dragging over it (on scanned pages, highlight works as a box). Draw freehand, add rectangles, ellipses and arrows, drop sticky notes and text boxes, and place images. Everything stays movable, recolourable and deletable, and every change is one Ctrl+Z away.

### Sign it
Draw your signature with the mouse or type it in a handwriting font. Nox keeps it, so next time signing is click, click, done.

### Hide things properly
**Erase** works like white-out, but it actually deletes the text and graphics underneath instead of covering them. **Redact** does the same in black. Copying, searching or extracting text from that area afterwards finds nothing.

### Fill forms, even the ones that aren't fillable
Real form fields are highlighted the way Acrobat does it: click one and type. Many official forms (tax forms, HR starter packs) are just drawn boxes with no fields at all. Open one and Nox offers to **Make fillable**: it finds the empty boxes and turns them into fields. Write-in boxes become text fields, date and ID cells become one-character-per-box fields that jump ahead as you type, and lone squares become tick boxes that mark an **X**. Press Tab to move to the next box.

### Pages
Drag thumbnails to reorder. Rotate, delete, duplicate, insert blank pages, insert pages from any file, or pull a range out into a new PDF.

### Convert, both ways
| From PDF to | Into PDF from |
|---|---|
| **Word** `.docx`, layout preserved | **Word**, **Excel**, **PowerPoint** (through your installed Office or LibreOffice) |
| **Excel** `.xlsx`, tables detected automatically | **Images**: PNG, JPG, TIFF, BMP, WebP, GIF |
| **Images**: PNG or JPG at any DPI | **eBooks & XPS**: EPUB, MOBI, FB2, XPS, CBZ |
| **Text** and **Markdown** | **Text** and **HTML** |

You don't need a separate "convert" step to get files *into* PDF: just open a `.docx` or a photo and it opens as a PDF.

### Sized to the page
Open a document and the window shapes itself around it: tall for a portrait page, wide for a landscape page or a slide, with the whole first page in view. It stays on screen, leaves a maximized window alone, and on a small laptop screen it picks a readable width instead. **Ctrl+3** does it again whenever you like, and **View → Size window to each document** turns it off.

### And the rest
Combine any mix of files into one PDF · split by page count or ranges · compress (shrinks image-heavy files a lot) · AES-256 password protection · watermarks · page numbers · flatten · document properties · find (Ctrl+F) · print · tabs · drag-and-drop · opening a second file adds a tab to the window you already have open.

## ⚡ Install

**Requirements:** Windows 10 or 11. Microsoft Office is optional and only used for Office → PDF.

```powershell
git clone https://github.com/theSudoer/nox-pdf.git
cd nox-pdf
scripts\build.ps1                        # builds dist\NoxPDF\NoxPDF.exe (first run sets up a venv)
scripts\install.ps1 -Desktop             # installs for your user, adds Start menu + desktop shortcuts
scripts\install.ps1 -RegisterOpenWith    # optional: puts Nox PDF in the "Open with" menu for PDFs
```

**Pin it:** open Nox PDF from Start, right-click its taskbar icon, choose **Pin to taskbar**.
**Make it your default:** right-click any PDF → *Open with* → *Choose another app* → **Nox PDF** → *Always*.

No admin rights needed. Everything goes into `%LOCALAPPDATA%\Programs\NoxPDF`.

## ⌨️ Shortcuts

Single keys switch tools, and Space-drag pans with any tool.

| Tool | Key | | Action | Keys |
|---|:---:|---|---|---|
| Select | `V` | | Open | `Ctrl+O` |
| Hand | `H` | | Save / Save as | `Ctrl+S` / `Ctrl+Shift+S` |
| Edit text | `E` | | Undo / Redo | `Ctrl+Z` / `Ctrl+Y` |
| Add text | `T` | | Find | `Ctrl+F`, `Enter` for next, `Shift+Enter` for previous |
| Highlight | `K` | | Zoom | `Ctrl+wheel`, `Ctrl+=` / `Ctrl+-` |
| Underline / Strike | `U` / `X` | | Fit width / Fit page | `Ctrl+1` / `Ctrl+2` |
| Draw | `D` | | Actual size | `Ctrl+0` |
| Rectangle / Ellipse / Arrow | `R` / `O` / `A` | | Rotate page | `Ctrl+R` / `Ctrl+Shift+R` |
| Note / Image / Sign | `N` / `I` / `S` | | Thumbnails | `F4` |
| Erase / Redact | `W` / `B` | | Full screen | `F11` |
| | | | Fit window to page | `Ctrl+3` |

## 🎨 Themes

Four dark palettes, switchable under **View → Theme**. Graphite is the default.

<p align="center"><img src="assets/theme-preview/all.png" alt="Graphite, Midnight, Ember and OLED themes" width="92%"></p>

## 🔧 Under the hood

- **Rendering:** [MuPDF](https://mupdf.com/) through [PyMuPDF](https://github.com/pymupdf/PyMuPDF). Pages render lazily as you scroll, and at high zoom Nox renders only the visible part at full sharpness instead of one giant bitmap.
- **UI:** [Qt 6](https://www.qt.io/) through [PySide6](https://doc.qt.io/qtforpython-6/), with a hand-drawn icon set and Windows' dark title bar.
- **Conversions:** [pdf2docx](https://github.com/ArtifexSoftware/pdf2docx) for Word, MuPDF's table finder + [openpyxl](https://openpyxl.readthedocs.io/) for Excel, and Office automation via [pywin32](https://github.com/mhammond/pywin32) for Office → PDF.
- **Speed:** the PDF engine loads *after* the window is on screen, and the slow system-font scan Qt does for some font names is avoided. Launch to an open document takes about 0.85s (the very first launch after install is slower while Windows scans the new files).
- **Undo:** each edit snapshots the document in memory, so undo also covers page operations, redactions and text edits.

<details>
<summary><b>Run from source / run the tests</b></summary>

```powershell
py -3 -m venv .venv
.venv\Scripts\pip install -r requirements.txt
.venv\Scripts\python -m noxpdf [file.pdf]

# headless feature test: 35 checks across editing, pages, security and conversions
.venv\Scripts\python tests\make_sample.py tests\sample.pdf
.venv\Scripts\python tests\smoke.py tests\sample.pdf tests\out

# flat-form detection + filling, driven through the UI
.venv\Scripts\python tests\form_fill.py tests\flat_form.pdf tests\out

# window sizing for portrait, landscape and slide pages
.venv\Scripts\python tests\window_fit.py tests\out
```
</details>

<details>
<summary><b>Known limits</b></summary>

- Text editing works one line at a time. If a line mixes styles (say, one bold word), the whole line comes back in a single style.
- There's no OCR yet, so scanned pages can't be searched or edited as text.
- Office → PDF needs Microsoft Office or LibreOffice installed. Everything else is built in.
</details>

## 🗺️ Roadmap

- [ ] OCR for scanned documents (Tesseract)
- [ ] Paragraph-level text editing with reflow
- [ ] Bookmarks / outline panel
- [ ] Compare two PDFs side by side
- [ ] Portable single-file build

## License

Nox PDF is free software under the **GNU AGPL-3.0**: see [LICENSE](LICENSE). It builds on PyMuPDF, which is AGPL-3.0 too, so if you distribute a modified version, its source has to be available under the same licence.

<p align="center"><sub>Made by <a href="https://github.com/theSudoer">theSudoer</a></sub></p>
