import os

APP_NAME = "Nox PDF"
APP_ID = "NoxPDF.Editor"


def data_dir():
    base = os.environ.get("APPDATA") or os.path.expanduser("~")
    d = os.path.join(base, "NoxPDF")
    os.makedirs(d, exist_ok=True)
    return d


def signatures_dir():
    d = os.path.join(data_dir(), "signatures")
    os.makedirs(d, exist_ok=True)
    return d
