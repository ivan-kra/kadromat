"""Right area: one coloured box per cut-out frame with its settings."""
from __future__ import annotations

import os
import re

from PySide6.QtCore import Qt, Signal
from PySide6.QtGui import QColor
from PySide6.QtWidgets import (
    QCheckBox, QColorDialog, QComboBox, QDialog, QDialogButtonBox, QFileDialog, QFormLayout, QFrame,
    QGroupBox, QHBoxLayout, QLabel,
    QLineEdit, QPushButton, QScrollArea, QSizePolicy, QSpinBox, QToolButton, QVBoxLayout, QWidget,
)

from .i18n import tr
from .model import COLOR_MODES, CORNER_FILLS, FORMATS, TIF_COMPRESSIONS, TOKEN_HELP, FrameDef


def _spin(maximum=200000, minimum=0, suffix=" px"):
    s = QSpinBox()
    s.setRange(minimum, maximum)
    s.setSuffix(suffix)
    s.setKeyboardTracking(False)
    s.setAccelerated(True)
    s.setMinimumWidth(60)
    s.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Fixed)
    return s


def short_path(p: str, keep: int = 2) -> str:
    parts = [x for x in p.replace("/", "\\").split("\\") if x]
    if len(parts) <= keep + 1:
        return p
    return parts[0] + "\\…\\" + "\\".join(parts[-keep:])


class FrameBox(QFrame):
    activated = Signal(str)
    settingsChanged = Signal(str)
    geometryEdited = Signal(str, str, int)   # uid, x|y|w|h, value
    deleteRequested = Signal(str)
    previewRequested = Signal(str)
    copyRequested = Signal(str)
    applyRequested = Signal(str)       # add the frame to the selected scans
    unapplyRequested = Signal(str)     # remove the frame from the selected scans
    deskewToggled = Signal(str, bool)  # straightening switched for the selected scans
    selectScansRequested = Signal(str) # select every scan that uses the frame

    def __init__(self, frame: FrameDef, parent=None):
        super().__init__(parent)
        self.frame = frame
        self._loading = False
        self.setObjectName("FrameBox")
        self.setSizePolicy(QSizePolicy.Preferred, QSizePolicy.Maximum)
        lay = QVBoxLayout(self)
        lay.setContentsMargins(8, 6, 8, 8)
        lay.setSpacing(4)

        # header
        hdr = QHBoxLayout()
        self.color_btn = QToolButton()
        self.color_btn.setToolTip(tr("Смяна на цвета на рамката"))
        self.color_btn.setFixedSize(18, 18)
        self.color_btn.clicked.connect(self._pick_color)
        self.name_edit = QLineEdit(frame.name)
        self.name_edit.setStyleSheet("font-weight: bold;")
        self.name_edit.editingFinished.connect(self._on_name)
        self.enabled_cb = QCheckBox(tr("Активна"))
        self.enabled_cb.setToolTip(tr("Само активните рамки се записват при обработката"))
        self.enabled_cb.toggled.connect(self._on_change)
        self.expand_btn = QToolButton()
        self.expand_btn.setArrowType(Qt.DownArrow)
        self.expand_btn.setToolTip(tr("Покажи/скрий настройките"))
        self.expand_btn.clicked.connect(lambda: self.set_expanded(not self.body.isVisible()))
        self.copy_btn = QToolButton()
        self.copy_btn.setText("⧉")
        self.copy_btn.setToolTip(tr("Копиране на настройките на тази рамка към други рамки"))
        self.copy_btn.clicked.connect(lambda: self.copyRequested.emit(self.frame.uid))
        self.del_btn = QToolButton()
        self.del_btn.setText("✕")
        self.del_btn.setToolTip(tr("Изтриване на рамката"))
        self.del_btn.clicked.connect(lambda: self.deleteRequested.emit(self.frame.uid))
        hdr.addWidget(self.color_btn)
        hdr.addWidget(self.name_edit, 1)
        hdr.addWidget(self.enabled_cb)
        hdr.addWidget(self.copy_btn)
        hdr.addWidget(self.expand_btn)
        hdr.addWidget(self.del_btn)
        lay.addLayout(hdr)

        self.summary = QLabel()
        self.summary.setWordWrap(True)
        self.summary.setTextFormat(Qt.RichText)
        self.summary.setSizePolicy(QSizePolicy.Ignored, QSizePolicy.Preferred)
        lay.addWidget(self.summary)

        # which of the selected scans use this frame
        self.applied_lbl = QLabel()
        self.applied_lbl.setWordWrap(True)
        self.applied_lbl.setSizePolicy(QSizePolicy.Ignored, QSizePolicy.Preferred)
        self.apply_btn = QPushButton(tr("Приложи към избраните"))
        self.apply_btn.setToolTip(tr("Добавя рамката към избраните изображения, които още я нямат"))
        self.apply_btn.clicked.connect(lambda: self.applyRequested.emit(self.frame.uid))
        self.unapply_btn = QPushButton(tr("Премахни от избраните"))
        self.unapply_btn.setToolTip(tr("Премахва рамката само от избраните изображения;\n"
                                       "за останалите изображения тя се запазва") + "  (X)")
        self.unapply_btn.clicked.connect(lambda: self.unapplyRequested.emit(self.frame.uid))
        row = QHBoxLayout()
        row.addWidget(self.apply_btn)
        row.addWidget(self.unapply_btn)
        lay.addWidget(self.applied_lbl)
        lay.addLayout(row)
        self.select_btn = QPushButton(tr("Избери всички рамки"))
        self.select_btn.setToolTip(tr("Избира всички изображения от партидата, към които е приложена тази рамка"))
        self.select_btn.clicked.connect(lambda: self.selectScansRequested.emit(self.frame.uid))
        lay.addWidget(self.select_btn)

        # body
        self.body = QWidget()
        form = QFormLayout(self.body)
        form.setContentsMargins(0, 4, 0, 0)
        form.setLabelAlignment(Qt.AlignRight)
        form.setFieldGrowthPolicy(QFormLayout.AllNonFixedFieldsGrow)

        self.x_spin, self.y_spin = _spin(), _spin()
        self.w_spin, self.h_spin = _spin(minimum=10), _spin(minimum=10)
        row = QHBoxLayout(); row.addWidget(QLabel("X")); row.addWidget(self.x_spin); row.addWidget(QLabel("Y")); row.addWidget(self.y_spin)
        form.addRow(tr("Позиция:"), row)
        row = QHBoxLayout(); row.addWidget(QLabel(tr("Ш"))); row.addWidget(self.w_spin); row.addWidget(QLabel(tr("В"))); row.addWidget(self.h_spin)
        form.addRow(tr("Размери:"), row)
        for key, sp in (("x", self.x_spin), ("y", self.y_spin), ("w", self.w_spin), ("h", self.h_spin)):
            sp.valueChanged.connect(lambda v, k=key: self._geom(k, v))

        self.fmt_combo = QComboBox()
        for k, label in FORMATS:
            self.fmt_combo.addItem(label, k)
        form.addRow(tr("Формат:"), self.fmt_combo)

        self.quality_spin = _spin(100, 1, "")
        self.quality_spin.setToolTip(tr("Качество на JPEG (1–100). При 90 и повече не се прави цветово подсемплиране (4:4:4)."))
        form.addRow(tr("Качество JPEG:"), self.quality_spin)

        self.comp_combo = QComboBox()
        for k, label in TIF_COMPRESSIONS:
            self.comp_combo.addItem(tr(label), k)
        form.addRow(tr("Компресия TIFF:"), self.comp_combo)

        self.mode_combo = QComboBox()
        for k, label in COLOR_MODES:
            self.mode_combo.addItem(tr(label), k)
        form.addRow(tr("Цветове:"), self.mode_combo)

        self.thr_spin = _spin(254, 0, "")
        self.thr_spin.setSpecialValueText(tr("Авто"))
        self.thr_spin.setToolTip(tr("Праг за черно-бяло: 0 = автоматичен (Otsu), 1–254 = ръчен"))
        form.addRow(tr("Праг ч/б:"), self.thr_spin)

        self.dir_edit = QLineEdit()
        self.dir_edit.setPlaceholderText(tr("Изберете изходна папка…"))
        self.dir_edit.setToolTip(tr("Изходна папка. Може да съдържа %f, %p и др. (напр. D:\\Изход\\%f\\TIFF)"))
        dir_btn = QToolButton(); dir_btn.setText("…"); dir_btn.clicked.connect(self._pick_dir)
        row = QHBoxLayout(); row.addWidget(self.dir_edit, 1); row.addWidget(dir_btn)
        form.addRow(tr("Изходна папка:"), row)

        self.pattern_edit = QLineEdit()
        self.pattern_edit.setToolTip(tr(TOKEN_HELP))
        form.addRow(tr("Име на файл:"), self.pattern_edit)

        self.counter_spin = _spin(9999999, 0, "")
        self.counter_spin.setToolTip(tr("Стойност на брояча %c за първото изображение в партидата.\n"
                                        "По подразбиране 1; задайте напр. 121, за да продължите номерацията."))
        self.counter_spin.setMaximumWidth(110)
        self.example_lbl = QLabel()
        self.example_lbl.setStyleSheet("color: #888;")
        self.example_lbl.setWordWrap(True)
        self.example_lbl.setSizePolicy(QSizePolicy.Ignored, QSizePolicy.Preferred)
        row = QHBoxLayout(); row.addWidget(self.counter_spin); row.addStretch(1)
        form.addRow(tr("Брояч от:"), row)
        form.addRow("", self.example_lbl)

        self.deskew_cb = QCheckBox(tr("Автоматично изправяне на текста"))
        self.deskew_cb.setToolTip(tr("Открива наклона на редовете и завърта изрязването.\n"
                                     "Подходящо за вътрешните изрязвания (OCR / уеб).\n"
                                     "Включва/изключва се само за избраните изображения.\n"
                                     "Запълнено квадратче = различно за избраните изображения."))
        form.addRow("", self.deskew_cb)
        self.fill_combo = QComboBox()
        for k, label in CORNER_FILLS:
            self.fill_combo.addItem(tr(label), k)
        self.fill_combo.setToolTip(tr(
            "Как се запълват ъглите (триъгълниците), появили се при завъртането:\n"
            "• По съседното съдържание – цветът се взема от съседните пиксели по всеки ръб\n"
            "  (напр. черно до черно поле, бежово до хартия), а текстурата (зърното на хартията)\n"
            "  се пресъздава от съседната област – подобно на „Content-Aware Fill“.\n"
            "• Цвят на хартията – един общ цвят на хартията."))
        form.addRow(tr("Запълване на ъглите:"), self.fill_combo)

        prev_btn = QPushButton(tr("Преглед на резултата…"))
        prev_btn.setToolTip(tr("Показва как ще изглежда файлът за запис от показаното изображение"))
        prev_btn.clicked.connect(lambda: self.previewRequested.emit(self.frame.uid))
        form.addRow("", prev_btn)
        lay.addWidget(self.body)

        for w in (self.fmt_combo, self.comp_combo, self.mode_combo):
            w.currentIndexChanged.connect(self._on_change)
        self.quality_spin.valueChanged.connect(self._on_change)
        self.thr_spin.valueChanged.connect(self._on_change)
        self.dir_edit.editingFinished.connect(self._on_change)
        self.pattern_edit.editingFinished.connect(self._on_change)
        self.pattern_edit.textChanged.connect(lambda _t: (self._update_example(), self._update_enabled()))
        self.deskew_cb.clicked.connect(self._on_deskew_click)
        self.fill_combo.currentIndexChanged.connect(self._on_change)
        self.counter_spin.valueChanged.connect(self._on_change)

        self.example_fn = None   # callable(frame) -> str
        self._n_with, self._n_total = 0, 0
        self._selected = False
        self._deskew_state = Qt.Checked if frame.deskew else Qt.Unchecked
        self.load_from_frame()
        self.set_expanded(False)

    # ------------------------------------------------------------------ state
    def load_from_frame(self):
        f = self.frame
        self._loading = True
        self.name_edit.setText(f.name)
        self.enabled_cb.setChecked(f.enabled)
        self.fmt_combo.setCurrentIndex(max(0, self.fmt_combo.findData(f.fmt)))
        self.quality_spin.setValue(f.jpeg_quality)
        self.comp_combo.setCurrentIndex(max(0, self.comp_combo.findData(f.tif_compression)))
        self.mode_combo.setCurrentIndex(max(0, self.mode_combo.findData(f.color_mode)))
        self.thr_spin.setValue(f.bw_threshold)
        self.dir_edit.setText(f.out_dir)
        self.pattern_edit.setText(f.pattern)
        self._show_deskew()
        self.fill_combo.setCurrentIndex(max(0, self.fill_combo.findData(f.corner_fill)))
        self.counter_spin.setValue(f.counter_start)
        self._loading = False
        self._update_enabled()
        self._update_style()
        self._update_summary()

    def set_rect(self, rect, img_size):
        self._loading = True
        W, H = img_size if img_size[0] > 0 else (200000, 200000)
        self.x_spin.setMaximum(max(0, W - 10)); self.y_spin.setMaximum(max(0, H - 10))
        self.w_spin.setMaximum(max(10, W)); self.h_spin.setMaximum(max(10, H))
        if rect is None:
            for s in (self.x_spin, self.y_spin, self.w_spin, self.h_spin):
                s.setEnabled(False)
        else:
            for s in (self.x_spin, self.y_spin, self.w_spin, self.h_spin):
                s.setEnabled(True)
            self.x_spin.setValue(rect[0]); self.y_spin.setValue(rect[1])
            self.w_spin.setValue(rect[2]); self.h_spin.setValue(rect[3])
        self._rect = rect
        self._loading = False
        self._update_summary()

    def set_deskew_state(self, values: list):
        """Straightening on the selected scans that use this frame (empty = frame default)."""
        if not values:
            st = Qt.Checked if self.frame.deskew else Qt.Unchecked
        elif all(values):
            st = Qt.Checked
        elif not any(values):
            st = Qt.Unchecked
        else:
            st = Qt.PartiallyChecked
        if st != self._deskew_state:
            self._deskew_state = st
            self._show_deskew()
            self._update_enabled()
            self._update_summary()

    def _show_deskew(self):
        cb = self.deskew_cb
        cb.blockSignals(True)
        cb.setTristate(self._deskew_state == Qt.PartiallyChecked)
        cb.setCheckState(self._deskew_state)
        cb.blockSignals(False)

    def _on_deskew_click(self, *_):
        on = self.deskew_cb.checkState() != Qt.Unchecked   # from "mixed" a click switches on
        self._deskew_state = Qt.Checked if on else Qt.Unchecked
        self._show_deskew()
        self._update_enabled()
        self._update_summary()
        self.deskewToggled.emit(self.frame.uid, on)

    def set_applied(self, n_with: int, n_total: int):
        """How many of the selected scans use this frame."""
        self._n_with, self._n_total = n_with, n_total
        self._update_applied()

    def _update_applied(self):
        n_with, n_total = self._n_with, self._n_total
        exp = self.body.isVisible()
        if n_total == 0:
            self.applied_lbl.setVisible(False)
            self.apply_btn.setVisible(False)
            self.unapply_btn.setVisible(False)
            return
        if n_with == 0:
            txt = tr("<span style='color:#e8a33d'>Не е приложена към избраните изображения.</span>")
        elif n_with < n_total:
            txt = tr("<span style='color:#e8a33d'>Приложена към {n} от {total} избрани изображения.</span>").format(
                n=n_with, total=n_total)
        else:
            txt = (tr("Приложена към избраното изображение.") if n_total == 1
                   else tr("Приложена към всички {n} избрани изображения.").format(n=n_total))
        self.applied_lbl.setText(txt)
        self.applied_lbl.setVisible(exp or n_with < n_total)
        self.apply_btn.setVisible(n_with < n_total)
        self.unapply_btn.setVisible(exp and n_with > 0)

    def set_selected(self, sel: bool):
        self._selected = sel
        self._update_style()

    def set_expanded(self, exp: bool):
        self.body.setVisible(exp)
        self.summary.setVisible(not exp)
        self.expand_btn.setArrowType(Qt.UpArrow if exp else Qt.DownArrow)
        self._update_applied()

    def _update_style(self):
        c = QColor(self.frame.color)
        bg = QColor(c); bg.setAlpha(28 if self._selected else 0)
        w = 4 if self._selected else 2
        self.setStyleSheet(
            f"#FrameBox {{ border: {w}px solid {c.name()}; border-radius: 5px;"
            f" background: rgba({bg.red()},{bg.green()},{bg.blue()},{bg.alpha()}); }}")
        self.color_btn.setStyleSheet(f"background: {c.name()}; border: 1px solid #333;")

    def _update_enabled(self):
        fmt = self.fmt_combo.currentData()
        self.quality_spin.setEnabled(fmt == "jpg")
        self.comp_combo.setEnabled(fmt == "tif")
        self.thr_spin.setEnabled(self.mode_combo.currentData() == "bw")
        self.fill_combo.setEnabled(self._deskew_state != Qt.Unchecked)
        self.counter_spin.setEnabled("%" in self.pattern_edit.text() and
                                     bool(re.search(r"%\d*c", self.pattern_edit.text())))

    def _update_summary(self):
        f = self.frame
        r = getattr(self, "_rect", None)
        size = f"{r[2]} × {r[3]} px" if r else "—"
        fmt = dict(FORMATS).get(f.fmt, f.fmt).split(" ")[-1].strip("()")
        mode = tr(dict(COLOR_MODES).get(f.color_mode, ""))
        extra = tr(", кач. {q}").format(q=f.jpeg_quality) if f.fmt == "jpg" else ""
        dsk = {Qt.Checked: tr(", изправяне"), Qt.PartiallyChecked: tr(", изправяне (част от избраните)")}.get(
            self._deskew_state, "")
        out = short_path(f.out_dir) if f.out_dir else tr("<span style='color:#e33'>не е избрана</span>")
        cnt = tr(" (брояч от {n})").format(n=f.counter_start) if re.search(r"%\d*c", f.pattern) else ""
        self.summary.setToolTip(f.out_dir)
        self.summary.setText(
            tr("<b>Размери:</b> {size}<br><b>Формат:</b> {fmt} · {mode}{extra}{dsk}<br>"
               "<b>Изходна папка:</b> {out}<br><b>Име на файл:</b> {pattern}{cnt}").format(
                size=size, fmt=fmt, mode=mode, extra=extra, dsk=dsk, out=out, pattern=f.pattern, cnt=cnt))
        self._update_example()

    def _update_example(self):
        if self.example_fn:
            saved = self.frame.pattern, self.frame.counter_start
            self.frame.pattern = self.pattern_edit.text()
            self.frame.counter_start = self.counter_spin.value()
            try:
                self.example_lbl.setText(tr("Пример: ") + os.path.basename(self.example_fn(self.frame)))
            finally:
                self.frame.pattern, self.frame.counter_start = saved

    # ------------------------------------------------------------------ edits
    def _geom(self, key, value):
        if not self._loading:
            self.geometryEdited.emit(self.frame.uid, key, value)

    def _on_name(self):
        if self.name_edit.text().strip() and self.name_edit.text() != self.frame.name:
            self.frame.name = self.name_edit.text().strip()
            self.settingsChanged.emit(self.frame.uid)

    def _on_change(self, *_):
        if self._loading:
            return
        f = self.frame
        f.enabled = self.enabled_cb.isChecked()
        f.fmt = self.fmt_combo.currentData()
        f.jpeg_quality = self.quality_spin.value()
        f.tif_compression = self.comp_combo.currentData()
        f.color_mode = self.mode_combo.currentData()
        f.bw_threshold = self.thr_spin.value()
        f.out_dir = self.dir_edit.text().strip()
        f.pattern = self.pattern_edit.text().strip() or "%f-%c"
        f.corner_fill = self.fill_combo.currentData()
        f.counter_start = self.counter_spin.value()
        self._update_enabled()
        self._update_summary()
        self.settingsChanged.emit(f.uid)

    def _pick_dir(self):
        start = self.dir_edit.text() or ""
        d = QFileDialog.getExistingDirectory(self, tr("Изходна папка"), start)
        if d:
            self.dir_edit.setText(os.path.normpath(d))
            self._on_change()

    def _pick_color(self):
        c = QColorDialog.getColor(QColor(self.frame.color), self, tr("Цвят на рамката"))
        if c.isValid():
            self.frame.color = c.name()
            self._update_style()
            self.settingsChanged.emit(self.frame.uid)

    def mousePressEvent(self, ev):
        self.activated.emit(self.frame.uid)
        super().mousePressEvent(ev)


COPY_GROUPS = [
    # key, label, default, tooltip
    ("format", "Формат, качество JPEG и компресия TIFF", True, ""),
    ("colors", "Цветове и праг за черно-бяло", True, ""),
    ("out_dir", "Изходна папка", True, ""),
    ("pattern", "Име на файл (шаблон)", False,
     "По подразбиране не се копира – две рамки с еднакъв шаблон в една папка\n"
     "биха дали еднакви имена (напр. -l и -r трябва да се различават)."),
    ("counter", "Начало на брояча („Брояч от“)", True, ""),
    ("deskew", "Изправяне на текста и запълване на ъглите", True, ""),
    ("size", "Размери Ш × В (за избраните изображения)", False,
     "Задава ширината и височината на целевите рамки като на рамката, от която се копира,\n"
     "за всички избрани изображения. Позицията се запазва.\n"
     "Ако рамката-източник не е приложена към избраните изображения, размерът се взема\n"
     "от първото изображение в партидата, което я има."),
]


class CopySettingsDialog(QDialog):
    """Choose a source frame, target frames and which setting groups to copy."""
    _last_groups = None    # remembered "what to copy" choices (for the session)

    def __init__(self, frames, src_uid=None, parent=None):
        super().__init__(parent)
        self.setWindowTitle(tr("Копиране на настройки между рамки"))
        self.frames = frames
        lay = QVBoxLayout(self)

        form = QFormLayout()
        self.src_combo = QComboBox()
        for f in frames:
            self.src_combo.addItem(f.name, f.uid)
        if src_uid:
            self.src_combo.setCurrentIndex(max(0, self.src_combo.findData(src_uid)))
        form.addRow(tr("Копирай от:"), self.src_combo)
        lay.addLayout(form)

        tgt_box = QGroupBox(tr("Към рамките"))
        tv = QVBoxLayout(tgt_box)
        self.tgt_checks = {}
        for f in frames:
            cb = QCheckBox(f.name)
            cb.setStyleSheet(f"QCheckBox {{ border-left: 6px solid {f.color}; padding-left: 6px; }}")
            tv.addWidget(cb)
            self.tgt_checks[f.uid] = cb
        row = QHBoxLayout()
        b_all = QPushButton(tr("Всички")); b_all.clicked.connect(lambda: self._set_all(True))
        b_none = QPushButton(tr("Нито една")); b_none.clicked.connect(lambda: self._set_all(False))
        row.addWidget(b_all); row.addWidget(b_none); row.addStretch(1)
        tv.addLayout(row)
        lay.addWidget(tgt_box)

        what_box = QGroupBox(tr("Какво да се копира"))
        wv = QVBoxLayout(what_box)
        self.what_checks = {}
        for key, label, default, tip in COPY_GROUPS:
            cb = QCheckBox(tr(label))
            last = CopySettingsDialog._last_groups
            cb.setChecked(default if last is None else key in last)
            if tip:
                cb.setToolTip(tr(tip))
            wv.addWidget(cb)
            self.what_checks[key] = cb
        lay.addWidget(what_box)

        self.bb = QDialogButtonBox(QDialogButtonBox.Ok | QDialogButtonBox.Cancel)
        self.bb.button(QDialogButtonBox.Ok).setText(tr("Копирай"))
        self.bb.button(QDialogButtonBox.Cancel).setText(tr("Отказ"))
        self.bb.accepted.connect(self.accept)
        self.bb.rejected.connect(self.reject)
        lay.addWidget(self.bb)

        self.src_combo.currentIndexChanged.connect(self._update)
        for cb in list(self.tgt_checks.values()) + list(self.what_checks.values()):
            cb.toggled.connect(self._update)
        self._update()

    def _set_all(self, on):
        src = self.src_combo.currentData()
        for uid, cb in self.tgt_checks.items():
            if uid != src:
                cb.setChecked(on)

    def _update(self, *_):
        src = self.src_combo.currentData()
        for uid, cb in self.tgt_checks.items():
            cb.setEnabled(uid != src)
            if uid == src:
                cb.setChecked(False)
        ok = any(cb.isChecked() for cb in self.tgt_checks.values()) and \
            any(cb.isChecked() for cb in self.what_checks.values())
        self.bb.button(QDialogButtonBox.Ok).setEnabled(ok)

    def result_values(self):
        groups = {k for k, cb in self.what_checks.items() if cb.isChecked()}
        CopySettingsDialog._last_groups = set(groups)
        return (self.src_combo.currentData(),
                [uid for uid, cb in self.tgt_checks.items() if cb.isChecked()],
                groups)


def copy_frame_settings(src: FrameDef, dst: FrameDef, groups: set) -> None:
    """Copy the non-geometric setting groups from src to dst."""
    if "format" in groups:
        dst.fmt, dst.jpeg_quality, dst.tif_compression = src.fmt, src.jpeg_quality, src.tif_compression
    if "colors" in groups:
        dst.color_mode, dst.bw_threshold = src.color_mode, src.bw_threshold
    if "out_dir" in groups:
        dst.out_dir = src.out_dir
    if "pattern" in groups:
        dst.pattern = src.pattern
    if "counter" in groups:
        dst.counter_start = src.counter_start
    if "deskew" in groups:
        dst.deskew, dst.corner_fill = src.deskew, src.corner_fill


class FramePanel(QWidget):
    addRequested = Signal()
    addStandardRequested = Signal()
    addTwoRequested = Signal()
    deleteAllRequested = Signal()

    def __init__(self, parent=None):
        super().__init__(parent)
        lay = QVBoxLayout(self)
        lay.setContentsMargins(4, 4, 4, 4)
        top = QHBoxLayout()
        self.add_btn = QPushButton(tr("＋  Рамка"))
        self.add_btn.setToolTip(tr("Добавяне на нова рамка за изрязване"))
        self.add_btn.setStyleSheet("font-weight: bold; padding: 4px 10px;")
        self.add_btn.clicked.connect(self.addRequested)
        self.two_btn = QPushButton(tr("2 стандартни"))
        self.two_btn.setToolTip(tr("Добавя 2 еднакви рамки: червена (ляво) и зелена (дясно)"))
        self.two_btn.clicked.connect(self.addTwoRequested)
        self.std_btn = QPushButton(tr("4 стандартни"))
        self.std_btn.setToolTip(tr("Добавя 4 рамки: ляво/дясно с полета (архив) и ляво/дясно вътрешно (OCR)"))
        self.std_btn.clicked.connect(self.addStandardRequested)
        self.clear_btn = QPushButton(tr("Изтрий рамки"))
        self.clear_btn.setToolTip(tr("Изтрива всички рамки (от всички изображения)"))
        self.clear_btn.clicked.connect(self.deleteAllRequested)
        top.addWidget(self.add_btn)
        top.addWidget(self.two_btn)
        top.addWidget(self.std_btn)
        top.addWidget(self.clear_btn)
        top.addStretch(1)
        lay.addLayout(top)

        self.scroll = QScrollArea()
        self.scroll.setWidgetResizable(True)
        self.scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        self.scroll.setFrameShape(QFrame.NoFrame)
        self.inner = QWidget()
        self.vbox = QVBoxLayout(self.inner)
        self.vbox.setContentsMargins(0, 0, 4, 0)
        self.vbox.setSpacing(8)
        self.vbox.addStretch(1)
        self.scroll.setWidget(self.inner)
        lay.addWidget(self.scroll, 1)
        self.hint = QLabel(tr("Няма рамки. Натиснете „＋ Рамка“, „2 стандартни“ или „4 стандартни“."))
        self.hint.setWordWrap(True)
        self.hint.setStyleSheet("color: #777; padding: 8px;")
        self.vbox.insertWidget(0, self.hint)
        self.boxes: dict[str, FrameBox] = {}

    def clear(self):
        for b in self.boxes.values():
            b.setParent(None)
            b.deleteLater()
        self.boxes.clear()
        self.hint.setVisible(True)

    def add_box(self, box: FrameBox):
        self.vbox.insertWidget(self.vbox.count() - 1, box)
        self.boxes[box.frame.uid] = box
        self.hint.setVisible(False)

    def remove_box(self, uid):
        b = self.boxes.pop(uid, None)
        if b:
            b.setParent(None)
            b.deleteLater()
        self.hint.setVisible(not self.boxes)

    def select(self, uid):
        for k, b in self.boxes.items():
            b.set_selected(k == uid)
            b.set_expanded(k == uid)
        if uid in self.boxes:
            self.scroll.ensureWidgetVisible(self.boxes[uid], 0, 0)
