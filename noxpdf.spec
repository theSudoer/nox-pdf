# PyInstaller build: .venv/Scripts/pyinstaller noxpdf.spec --noconfirm
from PyInstaller.utils.hooks import collect_submodules

hidden = ["pymupdf", "win32com.client", "pythoncom", "pywintypes", "openpyxl"] + collect_submodules("pdf2docx")
excludes = ["tkinter", "unittest", "pydoc", "onnxruntime", "pymupdf_layout", "matplotlib", "IPython",
            "PySide6.QtQml", "PySide6.QtQuick", "PySide6.QtOpenGL", "PySide6.QtWebEngineCore", "PySide6.QtMultimedia"]

a = Analysis(["noxpdf/__main__.py"], pathex=["."], datas=[("assets/icon.ico", "assets"), ("assets/icon.png", "assets")],
             hiddenimports=hidden, excludes=excludes, noarchive=False, optimize=1)
DROP = ("opencv_videoio_ffmpeg", "opengl32sw.dll", r"PySide6\translations", "PySide6/translations")
a.binaries = [b for b in a.binaries if not any(k in b[0] for k in DROP)]
a.datas = [d for d in a.datas if not any(k in d[0] for k in DROP)]
pyz = PYZ(a.pure)
exe = EXE(pyz, a.scripts, [], exclude_binaries=True, name="NoxPDF", icon="assets/icon.ico", console=False,
          upx=False, version=None)
coll = COLLECT(exe, a.binaries, a.datas, name="NoxPDF", upx=False)
