"""Entry point: single instance, theme, main window."""
import getpass
import json
import os
import sys

from PySide6.QtCore import QByteArray, Qt, QTimer
from PySide6.QtGui import QIcon
from PySide6.QtNetwork import QLocalServer, QLocalSocket
from PySide6.QtWidgets import QApplication

from .paths import APP_ID, APP_NAME

SERVER = f"NoxPDF-{getpass.getuser()}"


def _forward_to_running(paths) -> bool:
    s = QLocalSocket()
    s.connectToServer(SERVER)
    if not s.waitForConnected(250):
        return False
    s.write(json.dumps(paths).encode())
    s.waitForBytesWritten(1000)
    s.disconnectFromServer()
    return True


def _resource(name):
    base = getattr(sys, "_MEIPASS", os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))
    return os.path.join(base, "assets", name)


def main():
    if sys.platform == "win32":
        import ctypes
        try:
            ctypes.windll.shell32.SetCurrentProcessExplicitAppUserModelID(APP_ID)
        except Exception:
            pass
    paths = [os.path.abspath(a) for a in sys.argv[1:] if not a.startswith("-")]
    app = QApplication(sys.argv)
    app.setApplicationName(APP_NAME)
    app.setOrganizationName("NoxPDF")
    if _forward_to_running(paths):
        return 0

    from . import theme
    from .paths import settings
    theme.set_palette(settings().value("theme", "graphite"))
    theme.apply(app)
    ico = _resource("icon.ico")
    if os.path.exists(ico):
        app.setWindowIcon(QIcon(ico))

    from .mainwindow import MainWindow
    win = MainWindow()
    theme.dark_titlebar(win)
    win.show()

    server = QLocalServer()
    server.setSocketOptions(QLocalServer.UserAccessOption)  # only this Windows user can talk to it
    QLocalServer.removeServer(SERVER)
    server.listen(SERVER)

    def incoming():
        conn = server.nextPendingConnection()
        buf = QByteArray()

        def read():
            buf.append(conn.readAll())

        def done():
            try:
                files = json.loads(bytes(buf).decode() or "[]")
            except ValueError:
                files = []
            if not isinstance(files, list):
                files = []
            files = [f for f in files if isinstance(f, str)]
            win.setWindowState((win.windowState() & ~Qt.WindowMinimized) | Qt.WindowActive)
            win.raise_()
            win.activateWindow()
            win.open_paths(files)
        conn.readyRead.connect(read)
        conn.disconnected.connect(done)
    server.newConnection.connect(incoming)

    def prewarm():  # load the PDF engine right after the window is on screen
        from . import convert, document, sidebar, viewer  # noqa: F401
    if paths:
        QTimer.singleShot(0, lambda: win.open_paths(paths))
    else:
        QTimer.singleShot(30, prewarm)
    return app.exec()


if __name__ == "__main__":
    sys.exit(main())
