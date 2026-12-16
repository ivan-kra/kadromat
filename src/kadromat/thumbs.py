"""Bottom area: thumbnail grid of the batch, plus background loaders."""
from __future__ import annotations

from PySide6.QtCore import QObject, QRect, QRectF, QRunnable, QSize, Qt, QThreadPool, Signal
from PySide6.QtGui import QColor, QImage, QPainter, QPen, QPixmap, QTransform
from PySide6.QtWidgets import QAbstractItemView, QListView, QListWidget, QListWidgetItem, QStyle, QStyledItemDelegate

from . import imaging
from .i18n import tr

ROLE_ENTRY = Qt.UserRole + 1
THUMB_GEN = 500          # resolution thumbnails are generated at
THUMB_MIN, THUMB_MAX, THUMB_DEFAULT = 70, 500, 170


def np_to_qimage(arr) -> QImage:
    a = imaging.to_uint8(arr)
    if a.ndim == 2:
        h, w = a.shape
        return QImage(a.data, w, h, a.strides[0], QImage.Format_Grayscale8).copy()
    h, w = a.shape[:2]
    return QImage(a.data, w, h, a.strides[0], QImage.Format_RGB888).copy()


# --------------------------------------------------------------------------- workers

class _Signals(QObject):
    done = Signal(int, str, object, object)   # generation, path, QImage | None, (w, h) | error str


class ThumbJob(QRunnable):
    def __init__(self, gen, path, sig):
        super().__init__()
        self.gen, self.path, self.sig = gen, path, sig
        self.setAutoDelete(True)

    def run(self):
        try:
            arr, full = imaging.make_thumbnail(self.path, THUMB_GEN)
            self.sig.done.emit(self.gen, self.path, np_to_qimage(arr), full)
        except Exception as e:  # noqa: BLE001
            self.sig.done.emit(self.gen, self.path, None, str(e))


class PreviewJob(QRunnable):
    """Loads an image for the central view (full resolution, turned by `rotation`, as QImage)."""
    def __init__(self, req, path, sig, rotation=0):
        super().__init__()
        self.req, self.path, self.sig, self.rotation = req, path, sig, rotation
        self.setAutoDelete(True)

    def run(self):
        try:
            arr, _ = imaging.read_image(self.path)
            arr, _ = imaging.rotate_quarter(arr, None, self.rotation)
            size = (arr.shape[1], arr.shape[0])
            self.sig.done.emit(self.req, self.path, np_to_qimage(arr), size)
        except Exception as e:  # noqa: BLE001
            self.sig.done.emit(self.req, self.path, None, str(e))


# --------------------------------------------------------------------------- view

class ThumbDelegate(QStyledItemDelegate):
    def __init__(self, owner):
        super().__init__(owner)
        self.owner = owner

    def sizeHint(self, option, index):
        t = self.owner.thumb_size
        return QSize(t + 16, t + 34)

    def paint(self, p: QPainter, opt, index):
        p.save()
        r = opt.rect
        t = self.owner.thumb_size
        selected = bool(opt.state & QStyle.State_Selected)
        p.fillRect(r.adjusted(2, 2, -2, -2), QColor("#2f6fd0") if selected else QColor("#2b2b2b"))
        entry = index.data(ROLE_ENTRY)
        pm = self.owner.scaled_pixmap(entry.path, entry.rotation) if entry else None
        box = QRect(r.x() + 8, r.y() + 6, t, t)
        if pm:
            tw, th = pm.width(), pm.height()
            tx = box.x() + (box.width() - tw) // 2
            ty = box.y() + (box.height() - th) // 2
            p.drawPixmap(tx, ty, pm)
            # overlay of frames
            if entry.size[0] > 0 and self.owner.project:
                s = tw / entry.size[0]
                for f in self.owner.project.frames:
                    rc = entry.rects.get(f.uid)
                    if not rc:
                        continue
                    pen = QPen(QColor(f.color), 1.5)
                    p.setPen(pen)
                    p.drawRect(QRectF(tx + rc[0] * s, ty + rc[1] * s, rc[2] * s, rc[3] * s))
        else:
            p.setPen(QColor("#888"))
            p.drawText(box, Qt.AlignCenter, "…")
        p.setPen(QColor("white"))
        txt = p.fontMetrics().elidedText(index.data(Qt.DisplayRole) or "", Qt.ElideMiddle, r.width() - 8)
        p.drawText(QRect(r.x() + 4, r.bottom() - 24, r.width() - 8, 20), Qt.AlignCenter, txt)
        p.restore()


class ThumbList(QListWidget):
    removeRequested = Signal()
    contextRequested = Signal(object)  # global pos
    thumbSizeChanged = Signal(int)

    def __init__(self, parent=None):
        super().__init__(parent)
        self.project = None
        self.pixmaps: dict[str, QPixmap] = {}       # generated at THUMB_GEN
        self._scaled: dict[tuple, QPixmap] = {}     # (path, rotation) -> pixmap at the current thumb_size
        self.thumb_size = THUMB_DEFAULT
        self.setViewMode(QListView.IconMode)
        self.setFlow(QListView.LeftToRight)
        self.setWrapping(True)
        self.setResizeMode(QListView.Adjust)
        self.setMovement(QListView.Static)
        self.setUniformItemSizes(True)
        self.setSelectionMode(QAbstractItemView.ExtendedSelection)
        self.setVerticalScrollMode(QAbstractItemView.ScrollPerPixel)
        self.verticalScrollBar().setSingleStep(30)
        self.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        self.setSpacing(2)
        self.setItemDelegate(ThumbDelegate(self))
        self.setStyleSheet("QListWidget { background: #1e1e1e; }")
        self.setContextMenuPolicy(Qt.CustomContextMenu)
        self.customContextMenuRequested.connect(lambda pos: self.contextRequested.emit(self.viewport().mapToGlobal(pos)))

        self._gen = 0
        self._sig = _Signals()
        self._sig.done.connect(self._on_thumb)
        self._pool = QThreadPool(self)
        self._pool.setMaxThreadCount(3)
        self._items: dict[str, QListWidgetItem] = {}
        self.sizeReady = None   # callback(path, (w, h))

    def populate(self, project):
        self.project = project
        self._gen += 1
        self._pool.clear()
        self.clear()
        self._items.clear()
        for e in project.images:
            it = QListWidgetItem(e.name)
            it.setData(ROLE_ENTRY, e)
            it.setToolTip(e.path)
            self.addItem(it)
            self._items[e.path] = it
            if e.path not in self.pixmaps:
                self._pool.start(ThumbJob(self._gen, e.path, self._sig))

    # ------------------------------------------------------------------ thumbnail zoom
    def rotated_pixmap(self, path, rotation=0):
        """The generated thumbnail turned like the scan (None if not loaded yet)."""
        pm = self.pixmaps.get(path)
        if pm is None or not rotation:
            return pm
        return pm.transformed(QTransform().rotate(rotation))

    def scaled_pixmap(self, path, rotation=0):
        key = (path, rotation)
        sp = self._scaled.get(key)
        if sp is None:
            pm = self.rotated_pixmap(path, rotation)
            if pm is None:
                return None
            sp = pm.scaled(self.thumb_size, self.thumb_size, Qt.KeepAspectRatio, Qt.SmoothTransformation)
            self._scaled[key] = sp
        return sp

    def set_thumb_size(self, size: int, emit=True):
        size = max(THUMB_MIN, min(THUMB_MAX, int(size)))
        if size == self.thumb_size:
            return
        anchor = self.currentItem() or (self.selectedItems() or [None])[0]
        self.thumb_size = size
        self._scaled.clear()
        self.doItemsLayout()          # item size hints changed
        self.viewport().update()
        if anchor is not None:
            self.scrollToItem(anchor, QAbstractItemView.PositionAtCenter)
        if emit:
            self.thumbSizeChanged.emit(size)

    def wheelEvent(self, ev):
        if ev.modifiers() & Qt.ControlModifier:
            steps = ev.angleDelta().y() / 120.0
            if steps:
                self.set_thumb_size(round(self.thumb_size * (1.15 ** steps)))
            ev.accept()
            return
        super().wheelEvent(ev)

    def _on_thumb(self, gen, path, qimg, full):
        if qimg is not None:
            self.pixmaps[path] = QPixmap.fromImage(qimg)
            for key in [k for k in self._scaled if k[0] == path]:
                del self._scaled[key]
            if self.sizeReady and isinstance(full, tuple):
                self.sizeReady(path, full)
        it = self._items.get(path)
        if it is not None:
            if qimg is None:
                it.setToolTip(tr("{path}\nГрешка: {err}").format(path=path, err=full))
            self.update(self.indexFromItem(it))

    def entries_selected(self):
        rows = sorted(self.row(it) for it in self.selectedItems())
        return [self.item(r).data(ROLE_ENTRY) for r in rows]

    def refresh(self):
        self.viewport().update()

    def keyPressEvent(self, ev):
        if ev.key() == Qt.Key_Delete:
            self.removeRequested.emit()
            return
        super().keyPressEvent(ev)
