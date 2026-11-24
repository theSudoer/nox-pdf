"""In-memory PDF document with snapshot-based undo/redo."""
import os
from contextlib import contextmanager

import pymupdf
from PySide6.QtCore import QObject, Signal

UNDO_BUDGET = 600 * 1024 * 1024  # bytes of snapshots kept in memory
UNDO_MAX = 60


class PasswordRequired(Exception):
    pass


class Document(QObject):
    changed = Signal(object)        # set of page numbers, or None = everything / structure
    dirty_changed = Signal(bool)
    history_changed = Signal()

    def __init__(self, data: bytes, path: str | None = None, title: str | None = None, password: str | None = None):
        super().__init__()
        self.path = path
        self._title = title
        self.user_pw = None
        self.owner_pw = None
        self.doc = pymupdf.open(stream=data, filetype="pdf")
        if self.doc.needs_pass:
            if not password or not self.doc.authenticate(password):
                raise PasswordRequired()
            # keep protection when saving
            self.user_pw = password
            self.owner_pw = password
        if self.doc.page_count == 0:
            self.doc.close()
            raise ValueError("This PDF has no pages.")
        self._undo: list[bytes] = []
        self._redo: list[bytes] = []
        self.dirty = False

    # ------------------------------------------------------------------ meta
    @property
    def title(self) -> str:
        if self.path:
            return os.path.basename(self.path)
        return self._title or "Untitled.pdf"

    @property
    def page_count(self) -> int:
        return self.doc.page_count

    def set_dirty(self, v: bool):
        if v != self.dirty:
            self.dirty = v
            self.dirty_changed.emit(v)

    # ------------------------------------------------------------------ editing
    def _snapshot(self) -> bytes:
        return self.doc.tobytes(garbage=0, deflate=False)

    def _load(self, data: bytes):
        self.doc.close()
        self.doc = pymupdf.open(stream=data, filetype="pdf")

    def _trim(self):
        while len(self._undo) > UNDO_MAX or (
            len(self._undo) > 1 and sum(len(b) for b in self._undo) > UNDO_BUDGET
        ):
            self._undo.pop(0)

    @contextmanager
    def edit(self, pages=None):
        """Wrap a modification. Snapshots first so the change is undoable; rolls back on error."""
        snap = self._snapshot()
        try:
            yield self.doc
        except Exception:
            self._load(snap)
            self.changed.emit(None)
            raise
        self._undo.append(snap)
        self._trim()
        self._redo.clear()
        self.set_dirty(True)
        self.history_changed.emit()
        self.changed.emit(set(pages) if pages is not None else None)

    def can_undo(self):
        return bool(self._undo)

    def can_redo(self):
        return bool(self._redo)

    def undo(self):
        if not self._undo:
            return
        self._redo.append(self._snapshot())
        self._load(self._undo.pop())
        self.set_dirty(True)
        self.history_changed.emit()
        self.changed.emit(None)

    def redo(self):
        if not self._redo:
            return
        self._undo.append(self._snapshot())
        self._load(self._redo.pop())
        self.set_dirty(True)
        self.history_changed.emit()
        self.changed.emit(None)

    # ------------------------------------------------------------------ io
    def save_kwargs(self):
        kw = dict(garbage=3, deflate=True)
        if self.user_pw or self.owner_pw:
            kw.update(
                encryption=pymupdf.PDF_ENCRYPT_AES_256,
                user_pw=self.user_pw or "",
                owner_pw=self.owner_pw or self.user_pw,
                permissions=-1,
            )
        return kw

    def save(self, path: str | None = None):
        path = path or self.path
        if not path:
            raise ValueError("No path")
        tmp = path + ".noxtmp"
        try:
            self.doc.save(tmp, **self.save_kwargs())
            os.replace(tmp, path)
        except BaseException:
            try:
                os.remove(tmp)
            except OSError:
                pass
            raise
        self.path = path
        self.set_dirty(False)

    def to_bytes(self) -> bytes:
        """Plain (unencrypted) bytes for background workers / exports."""
        return self.doc.tobytes(garbage=1, deflate=True)

    def close(self):
        try:
            self.doc.close()
        except Exception:
            pass
