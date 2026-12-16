"""Data model: frame definitions, batch images, naming, project files."""
from __future__ import annotations

import copy
import datetime as _dt
import json
import os
import re
import uuid
from dataclasses import asdict, dataclass, field

from .i18n import tr

FRAME_COLORS = ["#e3262b", "#1fbf3a", "#3b6fd8", "#ff9f1a", "#c43bd6", "#11b5c4", "#b8a600", "#7a4cff"]

FORMATS = [("tif", "TIFF (.tif)"), ("jpg", "JPEG (.jpg)"), ("png", "PNG (.png)")]
COLOR_MODES = [("color", "Цветно"), ("gray", "Сиво (greyscale)"), ("bw", "Черно-бяло (1 бит)")]
CORNER_FILLS = [("smart", "По съседното съдържание"), ("paper", "Цвят на хартията")]
TIF_COMPRESSIONS = [("none", "Без компресия"), ("lzw", "LZW (без загуби)")]
EXT = {"tif": ".tif", "jpg": ".jpg", "png": ".png"}

PROJECT_EXT = ".kadromat"
LEGACY_PROJECT_EXT = ".nlivs"       # projects saved before the program was renamed
PROJECT_EXTS = (PROJECT_EXT, LEGACY_PROJECT_EXT)


@dataclass
class FrameDef:
    uid: str
    name: str
    color: str
    fmt: str = "tif"
    jpeg_quality: int = 95
    color_mode: str = "color"
    bw_threshold: int = 0          # 0 = automatic (Otsu)
    tif_compression: str = "none"
    out_dir: str = ""
    pattern: str = "%f-%c"
    deskew: bool = False
    corner_fill: str = "smart"     # smart (content-aware) | paper (flat paper colour)
    counter_start: int = 1         # value of %c for the first scan
    enabled: bool = True
    default_rect: list = field(default_factory=lambda: [0, 0, 100, 100])

    @staticmethod
    def from_dict(d: dict) -> "FrameDef":
        known = {k: v for k, v in d.items() if k in FrameDef.__dataclass_fields__}
        f = FrameDef(**known)
        f.default_rect = [int(v) for v in f.default_rect]
        return f


@dataclass
class ImageEntry:
    path: str
    size: tuple = (0, 0)                       # (w, h); (0, 0) = unknown yet
    rects: dict = field(default_factory=dict)  # frame uid -> [x, y, w, h]
    deskew: dict = field(default_factory=dict)  # frame uid -> bool (per-scan override of FrameDef.deskew)
    rotation: int = 0       # 0 / 90 / 180 / 270 degrees clockwise; size and rects are in the turned image

    def display_size(self, source_size) -> tuple:
        """Size of the turned image for a given size of the file on disk."""
        w, h = source_size
        return (h, w) if self.rotation % 180 else (w, h)

    def set_source_size(self, source_size) -> None:
        self.size = self.display_size(source_size)

    @property
    def name(self) -> str:
        return os.path.basename(self.path)

    @property
    def folder(self) -> str:
        return os.path.dirname(self.path)


def new_uid() -> str:
    return uuid.uuid4().hex[:10]


def rotate_rect(rect, size, clockwise: bool) -> list:
    """The same rectangle after turning an image of `size` (w, h) by 90 degrees; width and height swap."""
    x, y, w, h = rect
    W, H = size
    if clockwise:
        return [H - y - h, x, h, w]
    return [y, W - x - w, h, w]


def preset_frame(index: int, size: tuple) -> FrameDef:
    """Sensible defaults: frames 1-4 follow the archive/OCR left/right workflow."""
    W, H = size if size and size[0] > 0 else (5000, 3500)
    color = FRAME_COLORS[index % len(FRAME_COLORS)]
    f = FrameDef(uid=new_uid(), name=tr("Рамка {n}").format(n=index + 1), color=color)
    mx, my = int(W * 0.12), int(H * 0.12)
    half = W // 2
    if index == 0:      # left, with margins
        f.default_rect = [mx, my, half - mx + int(W * 0.02), H - 2 * my]
        f.pattern, f.fmt = "%f-%c-l", "tif"
    elif index == 1:    # right, with margins
        f.default_rect = [half - int(W * 0.02), my, half - mx + int(W * 0.02), H - 2 * my]
        f.pattern, f.fmt = "%f-%c-r", "tif"
    elif index == 2:    # left inner
        f.default_rect = [mx + int(W * 0.05), my + int(H * 0.05), half - mx - int(W * 0.07), H - 2 * my - int(H * 0.1)]
        f.pattern, f.fmt, f.jpeg_quality = "%f-%c-l", "jpg", 95
    elif index == 3:    # right inner
        f.default_rect = [half + int(W * 0.02), my + int(H * 0.05), half - mx - int(W * 0.07), H - 2 * my - int(H * 0.1)]
        f.pattern, f.fmt, f.jpeg_quality = "%f-%c-r", "jpg", 95
    else:
        f.default_rect = [W // 4, H // 4, W // 2, H // 2]
        f.pattern = f"%f-%c-{index + 1}"
    return f


# --------------------------------------------------------------------------- naming

TOKEN_RE = re.compile(r"%(\d*)([fcnipd%])")
INVALID_CHARS = re.compile(r'[<>:"/\\|?*\x00-\x1f]')

TOKEN_HELP = (
    "%f – име на папката с оригиналните сканове (напр. br01)\n"
    "%c – брояч, 5 цифри (00001); %3c – брояч с 3 цифри и т.н.\n"
    "     Началото на брояча се задава в полето „Брояч от“.\n"
    "%n – име на оригиналния файл без разширение\n"
    "%p – име на родителската папка на %f\n"
    "%i – номер на рамката\n"
    "%d – днешна дата (ГГГГММДД)\n"
    "%% – знак %\n"
    "Разширението (.tif / .jpg / .png) се добавя автоматично."
)


def expand_tokens(pattern: str, *, folder: str, counter: int, name: str, frame_no: int, parent: str,
                  date: str | None = None) -> str:
    date = date or _dt.date.today().strftime("%Y%m%d")

    def rep(m: re.Match) -> str:
        width, tok = m.group(1), m.group(2)
        if tok == "f":
            return folder
        if tok == "c":
            return str(counter).zfill(int(width) if width else 5)
        if tok == "n":
            return name
        if tok == "i":
            return str(frame_no).zfill(int(width) if width else 1)
        if tok == "p":
            return parent
        if tok == "d":
            return date
        return "%"
    return TOKEN_RE.sub(rep, pattern)


def output_path(frame: FrameDef, frame_no: int, entry: ImageEntry, position: int) -> str:
    """position: 1-based position of the scan in the batch (per folder or overall)."""
    counter = int(frame.counter_start) - 1 + position
    folder_path = entry.folder
    folder = os.path.basename(folder_path.rstrip("\\/")) or "scan"
    parent = os.path.basename(os.path.dirname(folder_path.rstrip("\\/")))
    stem = os.path.splitext(entry.name)[0]
    ctx = dict(folder=folder, counter=counter, name=stem, frame_no=frame_no, parent=parent)
    fname = INVALID_CHARS.sub("_", expand_tokens(frame.pattern or "%f-%c", **ctx)).strip(" .") or "page"
    out_dir = expand_tokens(frame.out_dir, **ctx) if frame.out_dir else ""
    return os.path.normpath(os.path.join(out_dir, fname + EXT.get(frame.fmt, ".tif")))


def compute_counters(images: list[ImageEntry], start: int, per_folder: bool) -> list[int]:
    out, per = [], {}
    for i, e in enumerate(images):
        if per_folder:
            k = os.path.normcase(e.folder)
            per[k] = per.get(k, start - 1) + 1
            out.append(per[k])
        else:
            out.append(start + i)
    return out


# --------------------------------------------------------------------------- project

@dataclass
class Project:
    frames: list = field(default_factory=list)       # list[FrameDef]
    images: list = field(default_factory=list)       # list[ImageEntry]
    source_root: str = ""
    include_subfolders: bool = False
    counter_start: int = 1
    counter_per_folder: bool = True

    def frame(self, uid: str) -> FrameDef | None:
        for f in self.frames:
            if f.uid == uid:
                return f
        return None

    def frame_no(self, uid: str) -> int:
        for i, f in enumerate(self.frames):
            if f.uid == uid:
                return i + 1
        return 0

    def rect_for(self, entry: ImageEntry, frame: FrameDef) -> list | None:
        """The frame's rectangle on this scan, or None if the frame is not applied to it."""
        return entry.rects.get(frame.uid)

    def deskew_for(self, entry: ImageEntry, frame: FrameDef) -> bool:
        """Whether text straightening is on for this frame on this scan."""
        return bool(entry.deskew.get(frame.uid, frame.deskew))

    def set_deskew(self, entries, frame: FrameDef, value: bool) -> None:
        """Switch straightening for the given scans only; the other scans keep their current value.
        The frame's own value becomes the default for scans the frame is applied to later."""
        for e in self.images:      # freeze the current value of all scans that follow the default
            if frame.uid in e.rects and frame.uid not in e.deskew:
                e.deskew[frame.uid] = frame.deskew
        for e in entries:
            e.deskew[frame.uid] = bool(value)
        frame.deskew = bool(value)

    def frame_for(self, entry: ImageEntry, frame: FrameDef) -> FrameDef:
        """Copy of the frame with the settings that apply to this particular scan."""
        f = copy.deepcopy(frame)
        f.deskew = self.deskew_for(entry, frame)
        return f

    def ensure_rect(self, entry: ImageEntry, frame: FrameDef) -> list:
        """Apply the frame to the scan (using the frame's last geometry) if it is not applied yet."""
        r = entry.rects.get(frame.uid)
        if r is None:
            r = list(frame.default_rect)
            if entry.size[0] > 0:
                from .imaging import clamp_rect
                r = list(clamp_rect(r, entry.size))
            entry.rects[frame.uid] = r
        return r

    def rotate(self, entries, clockwise: bool) -> None:
        """Turn the scans by 90 degrees; their frames turn with them and keep their proportions."""
        for e in entries:
            if e.size[0] > 0:
                e.rects = {k: rotate_rect(r, e.size, clockwise) for k, r in e.rects.items()}
                e.size = (e.size[1], e.size[0])
            e.rotation = (e.rotation + (90 if clockwise else 270)) % 360

    def positions(self) -> list[int]:
        """1-based position of every scan (restarting per folder if configured); %c = start - 1 + position."""
        return compute_counters(self.images, 1, self.counter_per_folder)

    # ---- serialisation
    def frames_to_list(self) -> list:
        return [asdict(f) for f in self.frames]

    def to_dict(self) -> dict:
        return {
            "app": "Кадромат", "version": 1,
            "source_root": self.source_root,
            "include_subfolders": self.include_subfolders,
            "counter_start": self.counter_start,
            "counter_per_folder": self.counter_per_folder,
            "frames": self.frames_to_list(),
            "images": [{"path": e.path, "size": list(e.size), "rects": e.rects, "rotation": e.rotation,
                        "deskew": {k: v for k, v in e.deskew.items() if k in e.rects}} for e in self.images],
        }

    @staticmethod
    def from_dict(d: dict) -> "Project":
        p = Project()
        p.source_root = d.get("source_root", "")
        p.include_subfolders = bool(d.get("include_subfolders", False))
        p.counter_start = int(d.get("counter_start", 1))
        p.counter_per_folder = bool(d.get("counter_per_folder", True))
        p.frames = [FrameDef.from_dict(x) for x in d.get("frames", [])]
        for f, x in zip(p.frames, d.get("frames", [])):
            if "counter_start" not in x:      # projects from v1.0 had one global start value
                f.counter_start = p.counter_start
        uids = {f.uid for f in p.frames}
        for x in d.get("images", []):
            rects = {k: [int(v) for v in r] for k, r in x.get("rects", {}).items() if k in uids}
            dsk = {k: bool(v) for k, v in x.get("deskew", {}).items() if k in rects}
            rot = int(x.get("rotation", 0)) % 360 // 90 * 90
            p.images.append(ImageEntry(path=x["path"], size=tuple(x.get("size", (0, 0))), rects=rects, deskew=dsk,
                                       rotation=rot))
        return p

    def save(self, path: str) -> None:
        tmp = path + ".part"
        with open(tmp, "w", encoding="utf-8") as fh:
            json.dump(self.to_dict(), fh, ensure_ascii=False, indent=1)
        os.replace(tmp, path)

    @staticmethod
    def load(path: str) -> "Project":
        with open(path, "r", encoding="utf-8") as fh:
            return Project.from_dict(json.load(fh))

    def snapshot_rects(self) -> dict:
        return {
            "images": {id(e): copy.deepcopy(e.rects) for e in self.images},
            "deskew": {id(e): dict(e.deskew) for e in self.images},
            "rotation": {id(e): (e.rotation, tuple(e.size)) for e in self.images},
            "defaults": {f.uid: list(f.default_rect) for f in self.frames},
            "frame_deskew": {f.uid: f.deskew for f in self.frames},
        }

    def restore_rects(self, snap: dict) -> None:
        imgs = snap["images"]
        uids = {f.uid for f in self.frames}
        for e in self.images:
            if id(e) in imgs:
                e.rects = {k: v for k, v in copy.deepcopy(imgs[id(e)]).items() if k in uids}
            if id(e) in snap.get("deskew", {}):
                e.deskew = {k: v for k, v in snap["deskew"][id(e)].items() if k in uids}
            if id(e) in snap.get("rotation", {}):
                e.rotation, size = snap["rotation"][id(e)]
                if size[0] > 0:
                    e.size = size
        for f in self.frames:
            if f.uid in snap["defaults"]:
                f.default_rect = list(snap["defaults"][f.uid])
            if f.uid in snap.get("frame_deskew", {}):
                f.deskew = snap["frame_deskew"][f.uid]


def scan_folder(root: str, include_subfolders: bool) -> list[str]:
    from .imaging import IMAGE_EXTENSIONS
    out = []
    if include_subfolders:
        for dirpath, dirnames, filenames in os.walk(root):
            dirnames.sort(key=natural_key)
            for fn in sorted(filenames, key=natural_key):
                if fn.lower().endswith(IMAGE_EXTENSIONS):
                    out.append(os.path.join(dirpath, fn))
    else:
        for fn in sorted(os.listdir(root), key=natural_key):
            p = os.path.join(root, fn)
            if fn.lower().endswith(IMAGE_EXTENSIONS) and os.path.isfile(p):
                out.append(p)
    return out


def natural_key(s: str):
    return [int(t) if t.isdigit() else t.lower() for t in re.split(r"(\d+)", s)]
