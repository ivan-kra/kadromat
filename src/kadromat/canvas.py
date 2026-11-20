"""Central area: large image view with editable, coloured cut-out frames."""
from __future__ import annotations

from PySide6.QtCore import QPointF, QRectF, Qt, Signal
from PySide6.QtGui import QBrush, QColor, QCursor, QFont, QPainter, QPen, QPixmap
from PySide6.QtWidgets import QApplication, QGraphicsPixmapItem, QGraphicsScene, QGraphicsView

HANDLE = 7          # half-size of resize handles, screen px
TOL = 7             # edge hit tolerance, screen px
MIN_SIZE = 10       # minimal frame size, image px

_CURSORS = {
    "l": Qt.SizeHorCursor, "r": Qt.SizeHorCursor, "t": Qt.SizeVerCursor, "b": Qt.SizeVerCursor,
    "tl": Qt.SizeFDiagCursor, "br": Qt.SizeFDiagCursor, "tr": Qt.SizeBDiagCursor, "bl": Qt.SizeBDiagCursor,
    "move": Qt.SizeAllCursor,
}


class ImageCanvas(QGraphicsView):
    zoomChanged = Signal(float)
    frameSelected = Signal(str)
    rectEditStarted = Signal(str)
    rectChanged = Signal(str, list)        # live, during drag / nudge
    rectEditFinished = Signal(str)
    cursorPos = Signal(int, int)
    navigate = Signal(int)                 # +1 / -1 (PgDn / PgUp)

    def __init__(self, parent=None):
        super().__init__(parent)
        self._scene = QGraphicsScene(self)
        self.setScene(self._scene)
        self._pix = QGraphicsPixmapItem()
        self._pix.setTransformationMode(Qt.SmoothTransformation)
        self._scene.addItem(self._pix)
        self.setBackgroundBrush(QColor("#3a3a3a"))
        self.setRenderHints(QPainter.Antialiasing | QPainter.SmoothPixmapTransform)
        self.setTransformationAnchor(QGraphicsView.AnchorUnderMouse)
        self.setResizeAnchor(QGraphicsView.AnchorViewCenter)
        self.setViewportUpdateMode(QGraphicsView.FullViewportUpdate)
        self.setMouseTracking(True)
        self.setFocusPolicy(Qt.StrongFocus)
        self.setDragMode(QGraphicsView.NoDrag)

        self.img_size = (0, 0)
        self.frames = []              # list[FrameDef] (order = drawing order)
        self.rects: dict = {}         # uid -> QRectF (image coords)
        self.selected_uid: str | None = None
        self._zoom = 1.0
        self._fit_mode = True
        self._space = False
        self._panning = False
        self._drag = None             # (uid, mode, start_scene_pos, start_rect)
        self.message = ""             # e.g. "Зареждане..."
        self._levels = []

    # ------------------------------------------------------------------ content
    def set_image(self, qimage, size):
        """qimage may be smaller than `size` (preview); it is scaled to image coordinates."""
        self._levels = []
        if qimage is not None and not qimage.isNull():
            full = QPixmap.fromImage(qimage)
            self._levels.append(full)
            w = full.width()
            while w > 1800:   # small pyramid for fast drawing when zoomed out
                w //= 2
                self._levels.append(QPixmap.fromImage(
                    qimage.scaledToWidth(w, Qt.SmoothTransformation)))
        self.img_size = size
        self._choose_level()
        self._scene.setSceneRect(QRectF(0, 0, max(1, size[0]), max(1, size[1])))
        if self._fit_mode:
            self.fit()
        self.viewport().update()

    def _choose_level(self):
        if not self._levels or self.img_size[0] <= 0:
            self._pix.setPixmap(QPixmap())
            return
        shown_w = self.img_size[0] * self._zoom
        pm = self._levels[0]
        for lvl in self._levels[1:]:
            if lvl.width() >= shown_w:
                pm = lvl
        if pm.cacheKey() != self._pix.pixmap().cacheKey():
            self._pix.setPixmap(pm)
            self._pix.setScale(self.img_size[0] / pm.width())

    def set_frames(self, frames, rects: dict):
        self.frames = list(frames)
        self.rects = {uid: QRectF(*r) for uid, r in rects.items()}
        if self.selected_uid not in self.rects:
            self.selected_uid = None
        self.viewport().update()

    def set_selected(self, uid):
        self.selected_uid = uid
        self.viewport().update()

    def set_message(self, text: str):
        self.message = text
        self.viewport().update()

    # ------------------------------------------------------------------ zoom
    @property
    def zoom(self) -> float:
        return self._zoom

    def set_zoom(self, z: float, anchor_mouse=False):
        z = max(0.01, min(z, 16.0))
        self._fit_mode = False
        old = self.transformationAnchor()
        if not anchor_mouse:
            self.setTransformationAnchor(QGraphicsView.AnchorViewCenter)
        self.resetTransform()
        self.scale(z, z)
        self.setTransformationAnchor(old)
        self._zoom = z
        self._choose_level()
        self.zoomChanged.emit(z)
        self.viewport().update()

    def zoom_by(self, factor: float, anchor_mouse=False):
        self.set_zoom(self._zoom * factor, anchor_mouse)

    def fit(self):
        W, H = self.img_size
        if W <= 0 or H <= 0:
            return
        vw = max(10, self.viewport().width() - 20)
        vh = max(10, self.viewport().height() - 20)
        z = min(vw / W, vh / H)
        self.set_zoom(z)
        self._fit_mode = True
        self.centerOn(W / 2, H / 2)

    def resizeEvent(self, ev):
        super().resizeEvent(ev)
        if self._fit_mode:
            self.fit()

    # ------------------------------------------------------------------ painting
    def drawForeground(self, painter: QPainter, rect):
        painter.save()
        painter.resetTransform()
        font = QFont(self.font())
        font.setBold(True)
        painter.setFont(font)
        sel_first = sorted(self.frames, key=lambda f: f.uid == self.selected_uid)
        for f in sel_first:
            r = self.rects.get(f.uid)
            if r is None:
                continue
            vr = self._view_rect(r)
            col = QColor(f.color)
            if not f.enabled:
                col.setAlpha(110)
            selected = f.uid == self.selected_uid
            pen = QPen(col, 3 if selected else 2)
            if not f.enabled:
                pen.setStyle(Qt.DashLine)
            painter.setPen(pen)
            painter.setBrush(Qt.NoBrush)
            painter.drawRect(vr)
            # label
            label = f"{f.name}  {int(r.width())}×{int(r.height())}"
            fm = painter.fontMetrics()
            tw, th = fm.horizontalAdvance(label) + 8, fm.height() + 2
            lx, ly = vr.left(), vr.top() - th
            if ly < 0:
                ly = vr.top()
            painter.fillRect(QRectF(lx, ly, tw, th), col)
            painter.setPen(QColor("white") if col.lightness() < 170 else QColor("black"))
            painter.drawText(QRectF(lx + 4, ly, tw, th), Qt.AlignVCenter | Qt.AlignLeft, label)
            if selected:
                painter.setPen(QPen(QColor("black"), 1))
                painter.setBrush(QBrush(col))
                for p in self._handle_points(vr).values():
                    painter.drawRect(QRectF(p.x() - HANDLE / 2 - 1, p.y() - HANDLE / 2 - 1, HANDLE + 2, HANDLE + 2))
        if self.message:
            painter.setPen(QColor("white"))
            f2 = QFont(self.font())
            f2.setPointSize(f2.pointSize() + 4)
            painter.setFont(f2)
            painter.drawText(self.viewport().rect(), Qt.AlignCenter, self.message)
        painter.restore()

    def _view_rect(self, r: QRectF) -> QRectF:
        tl = self.mapFromScene(r.topLeft())
        br = self.mapFromScene(r.bottomRight())
        return QRectF(QPointF(tl), QPointF(br))

    @staticmethod
    def _handle_points(vr: QRectF) -> dict:
        cx, cy = vr.center().x(), vr.center().y()
        return {
            "tl": QPointF(vr.left(), vr.top()), "tr": QPointF(vr.right(), vr.top()),
            "bl": QPointF(vr.left(), vr.bottom()), "br": QPointF(vr.right(), vr.bottom()),
            "t": QPointF(cx, vr.top()), "b": QPointF(cx, vr.bottom()),
            "l": QPointF(vr.left(), cy), "r": QPointF(vr.right(), cy),
        }

    # ------------------------------------------------------------------ hit testing
    def _hit(self, pos) -> tuple[str | None, str | None]:
        x, y = pos.x(), pos.y()
        order = sorted(self.frames, key=lambda f: f.uid != self.selected_uid)  # selected first
        # 1) handles / edges
        for f in order:
            r = self.rects.get(f.uid)
            if r is None:
                continue
            vr = self._view_rect(r)
            if f.uid == self.selected_uid:
                for name, p in self._handle_points(vr).items():
                    if abs(p.x() - x) <= HANDLE and abs(p.y() - y) <= HANDLE:
                        return f.uid, name
            inside_y = vr.top() - TOL <= y <= vr.bottom() + TOL
            inside_x = vr.left() - TOL <= x <= vr.right() + TOL
            near_l, near_r = abs(x - vr.left()) <= TOL, abs(x - vr.right()) <= TOL
            near_t, near_b = abs(y - vr.top()) <= TOL, abs(y - vr.bottom()) <= TOL
            if inside_x and inside_y:
                if near_t and near_l: return f.uid, "tl"
                if near_t and near_r: return f.uid, "tr"
                if near_b and near_l: return f.uid, "bl"
                if near_b and near_r: return f.uid, "br"
                if near_l: return f.uid, "l"
                if near_r: return f.uid, "r"
                if near_t: return f.uid, "t"
                if near_b: return f.uid, "b"
        # 2) interior: smallest frame containing the point
        sp = self.mapToScene(pos)
        best, best_area = None, None
        for f in self.frames:
            r = self.rects.get(f.uid)
            if r is not None and r.contains(sp):
                a = r.width() * r.height()
                if best is None or a < best_area:
                    best, best_area = f.uid, a
        if best:
            return best, "move"
        return None, None

    # ------------------------------------------------------------------ mouse
    def mousePressEvent(self, ev):
        self.setFocus()
        if ev.button() == Qt.MiddleButton or (self._space and ev.button() == Qt.LeftButton):
            self._start_pan(ev)
            return
        if ev.button() == Qt.LeftButton:
            uid, mode = self._hit(ev.position().toPoint())
            if uid:
                if uid != self.selected_uid:
                    self.selected_uid = uid
                    self.frameSelected.emit(uid)
                self._drag = (uid, mode, self.mapToScene(ev.position().toPoint()), QRectF(self.rects[uid]))
                self.rectEditStarted.emit(uid)
                self.viewport().update()
                return
        super().mousePressEvent(ev)

    def _start_pan(self, ev):
        self._panning = True
        self._pan_last = ev.position()
        self.viewport().setCursor(Qt.ClosedHandCursor)

    def mouseMoveEvent(self, ev):
        pos = ev.position().toPoint()
        sp = self.mapToScene(pos)
        self.cursorPos.emit(int(sp.x()), int(sp.y()))
        if self._panning:
            d = ev.position() - self._pan_last
            self._pan_last = ev.position()
            self.horizontalScrollBar().setValue(self.horizontalScrollBar().value() - int(d.x()))
            self.verticalScrollBar().setValue(self.verticalScrollBar().value() - int(d.y()))
            return
        if self._drag:
            uid, mode, start, r0 = self._drag
            d = sp - start
            r = QRectF(r0)
            W, H = self.img_size
            if mode == "move":
                nx = min(max(0.0, r0.x() + d.x()), W - r0.width())
                ny = min(max(0.0, r0.y() + d.y()), H - r0.height())
                r.moveTo(round(nx), round(ny))
            else:
                left, top, right, bottom = r0.left(), r0.top(), r0.right(), r0.bottom()
                if "l" in mode:
                    left = min(max(0.0, left + d.x()), right - MIN_SIZE)
                if "r" in mode:
                    right = max(min(float(W), right + d.x()), left + MIN_SIZE)
                if "t" in mode:
                    top = min(max(0.0, top + d.y()), bottom - MIN_SIZE)
                if "b" in mode:
                    bottom = max(min(float(H), bottom + d.y()), top + MIN_SIZE)
                r = QRectF(QPointF(round(left), round(top)), QPointF(round(right), round(bottom)))
            self.rects[uid] = r
            self.rectChanged.emit(uid, [int(r.x()), int(r.y()), int(r.width()), int(r.height())])
            self.viewport().update()
            return
        if self._space:
            self.viewport().setCursor(Qt.OpenHandCursor)
        else:
            _, mode = self._hit(pos)
            self.viewport().setCursor(_CURSORS.get(mode, Qt.ArrowCursor))
        super().mouseMoveEvent(ev)

    def mouseReleaseEvent(self, ev):
        if self._panning:
            self._panning = False
            self.viewport().setCursor(Qt.OpenHandCursor if self._space else Qt.ArrowCursor)
            return
        if self._drag:
            uid = self._drag[0]
            self._drag = None
            self.rectEditFinished.emit(uid)
            return
        super().mouseReleaseEvent(ev)

    def wheelEvent(self, ev):
        if ev.modifiers() & Qt.ControlModifier:
            steps = ev.angleDelta().y() / 120.0
            if steps:
                self.zoom_by(1.2 ** steps, anchor_mouse=True)
            return
        super().wheelEvent(ev)

    def enterEvent(self, ev):
        fw = QApplication.focusWidget()
        from PySide6.QtWidgets import QAbstractSpinBox, QLineEdit, QComboBox
        if not isinstance(fw, (QLineEdit, QAbstractSpinBox, QComboBox)):
            self.setFocus()
        super().enterEvent(ev)

    # ------------------------------------------------------------------ keyboard
    def keyPressEvent(self, ev):
        k = ev.key()
        if k == Qt.Key_Space:
            if not ev.isAutoRepeat():
                self._space = True
                self.viewport().setCursor(Qt.OpenHandCursor)
            return
        if k in (Qt.Key_PageDown, Qt.Key_PageUp):
            self.navigate.emit(1 if k == Qt.Key_PageDown else -1)
            return
        if k in (Qt.Key_Left, Qt.Key_Right, Qt.Key_Up, Qt.Key_Down) and self.selected_uid in self.rects:
            step = 10 if ev.modifiers() & Qt.ShiftModifier else 1
            dx = {Qt.Key_Left: -step, Qt.Key_Right: step}.get(k, 0)
            dy = {Qt.Key_Up: -step, Qt.Key_Down: step}.get(k, 0)
            uid = self.selected_uid
            r = QRectF(self.rects[uid])
            W, H = self.img_size
            if not ev.isAutoRepeat() or not getattr(self, "_nudging", False):
                self._nudging = True
                self.rectEditStarted.emit(uid)
            if ev.modifiers() & Qt.ControlModifier:   # resize right/bottom edge
                r.setWidth(max(MIN_SIZE, min(r.width() + dx, W - r.x())))
                r.setHeight(max(MIN_SIZE, min(r.height() + dy, H - r.y())))
            else:
                r.moveTo(min(max(0, r.x() + dx), W - r.width()), min(max(0, r.y() + dy), H - r.height()))
            self.rects[uid] = r
            self.rectChanged.emit(uid, [int(r.x()), int(r.y()), int(r.width()), int(r.height())])
            self.viewport().update()
            return
        super().keyPressEvent(ev)

    def keyReleaseEvent(self, ev):
        k = ev.key()
        if k == Qt.Key_Space and not ev.isAutoRepeat():
            self._space = False
            if not self._panning:
                self.viewport().setCursor(Qt.ArrowCursor)
            return
        if k in (Qt.Key_Left, Qt.Key_Right, Qt.Key_Up, Qt.Key_Down) and not ev.isAutoRepeat():
            if getattr(self, "_nudging", False) and self.selected_uid:
                self._nudging = False
                self.rectEditFinished.emit(self.selected_uid)
            return
        super().keyReleaseEvent(ev)

    def focusOutEvent(self, ev):
        self._space = False
        super().focusOutEvent(ev)
