"""Batch processing: worker thread + progress window."""
from __future__ import annotations

import datetime as _dt
import os
import threading
import time
import traceback
from concurrent.futures import ThreadPoolExecutor, as_completed
from dataclasses import dataclass

from PySide6.QtCore import QThread, QTimer, QUrl, Signal
from PySide6.QtGui import QDesktopServices
from PySide6.QtWidgets import (
    QDialog, QHBoxLayout, QLabel, QPlainTextEdit, QProgressBar, QPushButton, QVBoxLayout,
)

from . import imaging
from .i18n import tr


@dataclass
class Task:
    path: str
    outputs: list   # list of (FrameDef copy, rect, out_path)
    rotation: int = 0   # degrees clockwise; the rects are in the turned image


def fmt_time(sec: float) -> str:
    sec = max(0, int(round(sec)))
    h, rem = divmod(sec, 3600)
    m, s = divmod(rem, 60)
    return f"{h}:{m:02d}:{s:02d}" if h else f"{m:02d}:{s:02d}"


def process_task(task: Task, skip_existing: bool, cancel: threading.Event) -> list[str]:
    notes = []
    todo = [o for o in task.outputs if not (skip_existing and os.path.exists(o[2]))]
    if len(todo) < len(task.outputs):
        notes.append(tr("пропуснати съществуващи: {n}").format(n=len(task.outputs) - len(todo)))
    if cancel.is_set():
        return None
    if not todo:
        return notes
    src, info = imaging.read_image(task.path)
    src, info = imaging.rotate_quarter(src, info, task.rotation)
    for frame, rect, out in todo:
        if cancel.is_set():
            break
        arr, angle = imaging.render_frame(src, info, frame, rect)
        imaging.save_image(out, arr, frame.fmt, info, jpeg_quality=frame.jpeg_quality,
                           tif_compression=frame.tif_compression)
        if frame.deskew and angle:
            notes.append(tr("{name}: изправяне {angle}°").format(name=os.path.basename(out), angle=f"{angle:+.2f}"))
    return notes


class BatchWorker(QThread):
    progress = Signal(int, int, str)        # done, total, current file
    message = Signal(str)
    finishedAll = Signal(int, int, bool)    # ok, errors, cancelled

    def __init__(self, tasks, workers=2, skip_existing=False, parent=None):
        super().__init__(parent)
        self.tasks = tasks
        self.workers = max(1, workers)
        self.skip_existing = skip_existing
        self.cancel_event = threading.Event()

    def cancel(self):
        self.cancel_event.set()

    def run(self):
        total = len(self.tasks)
        done = ok = errors = 0
        with ThreadPoolExecutor(max_workers=self.workers) as ex:
            futs = {ex.submit(process_task, t, self.skip_existing, self.cancel_event): t for t in self.tasks}
            for fut in as_completed(futs):
                t = futs[fut]
                if fut.cancelled():
                    continue
                done += 1
                try:
                    notes = fut.result()
                    if notes is None:      # cancelled before it started
                        continue
                    ok += 1
                    for n in notes:
                        self.message.emit(f"{os.path.basename(t.path)} – {n}")
                except Exception as e:  # noqa: BLE001
                    errors += 1
                    self.message.emit(tr("ГРЕШКА {path}: {err}").format(path=t.path, err=e))
                    self.message.emit(traceback.format_exc().strip().splitlines()[-1])
                self.progress.emit(done, total, os.path.basename(t.path))
                if self.cancel_event.is_set():
                    for f in futs:
                        f.cancel()
        self.finishedAll.emit(ok, errors, self.cancel_event.is_set())


class BatchDialog(QDialog):
    def __init__(self, tasks, workers, skip_existing, out_dirs, log_dir, parent=None):
        super().__init__(parent)
        self.setWindowTitle(tr("{app} – обработка").format(app=tr("Кадромат")))
        self.setMinimumWidth(560)
        self.out_dirs = out_dirs
        self.log_dir = log_dir
        self.total = len(tasks)
        lay = QVBoxLayout(self)
        self.title = QLabel(tr("<b>Обработка на {n} изображения</b>").format(n=self.total))
        lay.addWidget(self.title)
        self.bar = QProgressBar()
        self.bar.setRange(0, self.total)
        lay.addWidget(self.bar)
        self.lbl_count = QLabel()
        self.lbl_time = QLabel()
        self.lbl_file = QLabel()
        for w in (self.lbl_count, self.lbl_time, self.lbl_file):
            lay.addWidget(w)
        self.log = QPlainTextEdit()
        self.log.setReadOnly(True)
        self.log.setMaximumBlockCount(5000)
        self.log.setMinimumHeight(160)
        lay.addWidget(self.log, 1)
        row = QHBoxLayout()
        self.open_btn = QPushButton(tr("Отвори изходната папка"))
        self.open_btn.clicked.connect(self._open_out)
        self.open_btn.setEnabled(bool(out_dirs))
        self.cancel_btn = QPushButton(tr("Прекъсни"))
        self.cancel_btn.clicked.connect(self._cancel)
        self.close_btn = QPushButton(tr("Затвори"))
        self.close_btn.clicked.connect(self.accept)
        self.close_btn.setEnabled(False)
        row.addWidget(self.open_btn)
        row.addStretch(1)
        row.addWidget(self.cancel_btn)
        row.addWidget(self.close_btn)
        lay.addLayout(row)

        self.lines = []
        self.n_done = 0
        self.t0 = time.monotonic()
        self.running = True
        self.worker = BatchWorker(tasks, workers, skip_existing, self)
        self.worker.progress.connect(self._on_progress)
        self.worker.message.connect(self._msg)
        self.worker.finishedAll.connect(self._on_finished)
        self.timer = QTimer(self)
        self.timer.timeout.connect(self._tick)
        self.timer.start(500)
        self._msg(tr("Начало: {time}, изображения: {n}, нишки: {workers}").format(
            time=f"{_dt.datetime.now():%Y-%m-%d %H:%M:%S}", n=self.total, workers=workers))
        self._tick()
        self.worker.start()

    def _msg(self, text):
        self.lines.append(text)
        self.log.appendPlainText(text)

    def _on_progress(self, done, total, name):
        self.n_done = done
        self.bar.setValue(done)
        self.lbl_file.setText(tr("Последно обработен: {name}").format(name=name))
        self._tick()

    def _tick(self):
        el = time.monotonic() - self.t0
        self.lbl_count.setText(tr("Обработени: {n} от {total}").format(n=self.n_done, total=self.total))
        if self.n_done and self.running:
            rem = el / self.n_done * (self.total - self.n_done)
            rem_s = fmt_time(rem)
        else:
            rem_s = "—" if self.running else fmt_time(0)
        self.lbl_time.setText(tr("Изминало време: {el}    Оставащо време: {rem}").format(el=fmt_time(el), rem=rem_s))

    def _cancel(self):
        self.cancel_btn.setEnabled(False)
        self._msg(tr("Прекъсване… изчакване на текущите файлове."))
        self.worker.cancel()

    def _on_finished(self, ok, errors, cancelled):
        self.running = False
        self.timer.stop()
        self._tick()
        el = time.monotonic() - self.t0
        status = tr("ПРЕКЪСНАТО") if cancelled else tr("ГОТОВО")
        self._msg(tr("{status}: успешно {ok}, грешки {errors}, време {time}").format(
            status=status, ok=ok, errors=errors, time=fmt_time(el)))
        self.title.setText(tr("<b>{status}</b> – успешно {ok}, грешки {errors}").format(status=status, ok=ok, errors=errors))
        self.cancel_btn.setEnabled(False)
        self.close_btn.setEnabled(True)
        self.close_btn.setDefault(True)
        self._write_log()

    def _write_log(self):
        try:
            os.makedirs(self.log_dir, exist_ok=True)
            p = os.path.join(self.log_dir, f"batch_{_dt.datetime.now():%Y%m%d_%H%M%S}.txt")
            with open(p, "w", encoding="utf-8") as fh:
                fh.write("\n".join(self.lines) + "\n")
            self.log.appendPlainText(tr("Дневник: {path}").format(path=p))
        except OSError:
            pass

    def _open_out(self):
        for d in self.out_dirs:
            if os.path.isdir(d):
                QDesktopServices.openUrl(QUrl.fromLocalFile(d))
                break

    def reject(self):
        if self.running:
            self._cancel()
            return
        super().reject()

    def closeEvent(self, ev):
        if self.running:
            self._cancel()
            ev.ignore()
            return
        super().closeEvent(ev)
