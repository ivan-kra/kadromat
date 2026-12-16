"""Image reading, cropping, deskewing, colour conversion and saving.

Pure numpy / OpenCV / tifffile / Pillow code - no Qt here, so it can run in
worker threads.
"""
from __future__ import annotations

import os
from dataclasses import dataclass, field, replace

import cv2
import numpy as np
import tifffile
from PIL import Image

from .i18n import tr

Image.MAX_IMAGE_PIXELS = None

IMAGE_EXTENSIONS = (".tif", ".tiff", ".jpg", ".jpeg", ".png", ".bmp")
TIFF_EXTENSIONS = (".tif", ".tiff")
TAG_ICC = 34675


@dataclass
class ImageInfo:
    dpi: tuple[float, float] = (300.0, 300.0)
    icc: bytes | None = None
    extra: dict = field(default_factory=dict)


# --------------------------------------------------------------------------- reading

def _tiff_info(page) -> ImageInfo:
    info = ImageInfo()
    try:
        xr = page.tags.get("XResolution")
        yr = page.tags.get("YResolution")
        unit = page.tags.get("ResolutionUnit")
        unit_v = int(unit.value) if unit is not None else 2
        def _val(t):
            v = t.value
            return v[0] / v[1] if isinstance(v, tuple) and v[1] else float(v)
        if xr is not None and yr is not None:
            x, y = _val(xr), _val(yr)
            if unit_v == 3:  # centimetre
                x, y = x * 2.54, y * 2.54
            if x > 0 and y > 0:
                info.dpi = (x, y)
    except Exception:
        pass
    tag = page.tags.get(TAG_ICC)
    if tag is not None:
        info.icc = bytes(tag.value)
    return info


def _normalise_array(arr: np.ndarray, photometric=None) -> np.ndarray:
    """Return an HxW (grey) or HxWx3 (RGB) array of uint8 or uint16."""
    if arr.dtype == bool:
        arr = arr.astype(np.uint8) * 255
    if arr.ndim == 3 and arr.shape[2] == 4:
        arr = arr[:, :, :3]
    if arr.ndim == 3 and arr.shape[2] == 2:   # grey + alpha
        arr = arr[:, :, 0]
    if arr.ndim == 3 and arr.shape[2] == 1:
        arr = arr[:, :, 0]
    if arr.dtype not in (np.uint8, np.uint16):
        a = arr.astype(np.float64)
        lo, hi = float(a.min()), float(a.max())
        a = (a - lo) / (hi - lo if hi > lo else 1.0) * 255.0
        arr = a.astype(np.uint8)
    if photometric == 0:  # MINISWHITE
        arr = np.iinfo(arr.dtype).max - arr
    return np.ascontiguousarray(arr)


def read_image(path: str) -> tuple[np.ndarray, ImageInfo]:
    ext = os.path.splitext(path)[1].lower()
    if ext in TIFF_EXTENSIONS:
        try:
            with tifffile.TiffFile(path) as tf:
                page = tf.pages[0]
                info = _tiff_info(page)
                arr = page.asarray()
                phot = int(page.photometric) if page.photometric is not None else None
                if phot == 3 and page.colormap is not None:  # palette
                    cmap = page.colormap
                    cmap = (cmap / 257).astype(np.uint8) if cmap.max() > 255 else cmap.astype(np.uint8)
                    arr = np.stack([cmap[c][arr] for c in range(3)], axis=-1)
                    phot = 2
                if phot == 5:  # CMYK -> fall back to Pillow
                    raise ValueError("cmyk")
                return _normalise_array(arr, phot), info
        except Exception:
            pass  # fall back to Pillow below
    with Image.open(path) as im:
        info = ImageInfo()
        dpi = im.info.get("dpi")
        if dpi and dpi[0] and dpi[1]:
            info.dpi = (float(dpi[0]), float(dpi[1]))
        info.icc = im.info.get("icc_profile")
        if im.mode in ("L", "RGB", "I;16"):
            pass
        elif im.mode in ("1", "P", "LA", "PA"):
            im = im.convert("L" if im.mode in ("1", "LA") else "RGB")
        else:
            im = im.convert("RGB")
            if info.icc and im.mode == "RGB":
                pass
        arr = np.asarray(im)
        if im.mode == "I;16":
            arr = arr.astype(np.uint16)
    return _normalise_array(arr), info


def read_size(path: str) -> tuple[int, int]:
    """(width, height) without decoding pixel data when possible."""
    ext = os.path.splitext(path)[1].lower()
    if ext in TIFF_EXTENSIONS:
        try:
            with tifffile.TiffFile(path) as tf:
                p = tf.pages[0]
                return int(p.imagewidth), int(p.imagelength)
        except Exception:
            pass
    with Image.open(path) as im:
        return im.size


def to_uint8(arr: np.ndarray) -> np.ndarray:
    if arr.dtype == np.uint8:
        return arr
    if arr.dtype == np.uint16:
        return (arr >> 8).astype(np.uint8)
    if arr.dtype == bool:
        return arr.astype(np.uint8) * 255
    return arr.astype(np.uint8)


def to_rgb8(arr: np.ndarray) -> np.ndarray:
    a = to_uint8(arr)
    if a.ndim == 2:
        a = np.stack([a, a, a], axis=-1)
    return np.ascontiguousarray(a)


def make_thumbnail(path: str, max_dim: int = 200) -> tuple[np.ndarray, tuple[int, int]]:
    """Fast thumbnail (RGB uint8) plus the full image size (w, h)."""
    ext = os.path.splitext(path)[1].lower()
    arr = None
    if ext in TIFF_EXTENSIONS:
        try:
            mm = tifffile.memmap(path, mode="r")
            try:
                h, w = mm.shape[:2]
                step = max(1, max(h, w) // (max_dim * 3))
                arr = np.array(mm[::step, ::step])
                full = (w, h)
            finally:
                del mm
            arr = _normalise_array(arr)
        except Exception:
            arr = None
    if arr is None:
        arr, _ = read_image(path)
        full = (arr.shape[1], arr.shape[0])
    arr = to_rgb8(arr)
    h, w = arr.shape[:2]
    s = max_dim / max(h, w)
    if s < 1:
        arr = cv2.resize(arr, (max(1, round(w * s)), max(1, round(h * s))), interpolation=cv2.INTER_AREA)
    return np.ascontiguousarray(arr), full


# --------------------------------------------------------------------------- processing

def clamp_rect(rect, size) -> tuple[int, int, int, int]:
    x, y, w, h = (int(round(v)) for v in rect)
    W, H = size
    w = max(1, min(w, W))
    h = max(1, min(h, H))
    x = max(0, min(x, W - w))
    y = max(0, min(y, H - h))
    return x, y, w, h


def crop(arr: np.ndarray, rect) -> np.ndarray:
    H, W = arr.shape[:2]
    x, y, w, h = clamp_rect(rect, (W, H))
    return np.ascontiguousarray(arr[y:y + h, x:x + w])


def rotate_quarter(arr: np.ndarray, info: ImageInfo | None, rotation: int):
    """Turn a scan by 0/90/180/270 degrees clockwise, losslessly. For 90/270 the DPI pair is swapped too."""
    k = (int(rotation) // 90) % 4
    if not k:
        return arr, info
    arr = np.ascontiguousarray(np.rot90(arr, k=-k, axes=(0, 1)))
    if k % 2 and info is not None:
        info = replace(info, dpi=(info.dpi[1], info.dpi[0]))
    return arr, info


def _gray8(arr: np.ndarray) -> np.ndarray:
    a = to_uint8(arr)
    if a.ndim == 3:
        a = cv2.cvtColor(a, cv2.COLOR_RGB2GRAY)
    return a


def estimate_skew(arr: np.ndarray, max_angle: float = 5.0) -> float:
    """Estimate the text skew of a page crop in degrees.

    Projection-profile method: text pixels are projected onto the vertical
    axis for a range of candidate angles; the angle giving the sharpest
    row profile (text lines aligned with rows) wins. Returns the angle by
    which the image must be rotated (counter-clockwise positive, OpenCV
    convention) to straighten the text, or 0.0 when no text is found.
    """
    g = _gray8(arr)
    h, w = g.shape
    scale = min(1.0, 1400.0 / max(h, w))
    if scale < 1:
        g = cv2.resize(g, (max(1, int(w * scale)), max(1, int(h * scale))), interpolation=cv2.INTER_AREA)
    h, w = g.shape
    if h < 40 or w < 40:
        return 0.0
    g = cv2.GaussianBlur(g, (3, 3), 0)
    bw = cv2.adaptiveThreshold(g, 255, cv2.ADAPTIVE_THRESH_MEAN_C, cv2.THRESH_BINARY_INV, 31, 18)
    # drop a margin band (page edges, gutter shadows) and large blobs (pictures, stains)
    m = max(2, int(min(h, w) * 0.03))
    bw[:m, :] = 0; bw[-m:, :] = 0; bw[:, :m] = 0; bw[:, -m:] = 0
    n, lab, stats, _ = cv2.connectedComponentsWithStats(bw, connectivity=8)
    if n <= 1:
        return 0.0
    ch = stats[1:, cv2.CC_STAT_HEIGHT]
    cw = stats[1:, cv2.CC_STAT_WIDTH]
    area = stats[1:, cv2.CC_STAT_AREA]
    max_h = max(6, h * 0.05)
    keep = (ch < max_h) & (cw < w * 0.3) & (area >= 3)
    if keep.sum() < 15:
        return 0.0
    keep_lut = np.concatenate([[False], keep])
    mask = keep_lut[lab]
    ys, xs = np.nonzero(mask)
    if len(ys) < 300:
        return 0.0
    if len(ys) > 200000:
        idx = np.random.default_rng(0).choice(len(ys), 200000, replace=False)
        ys, xs = ys[idx], xs[idx]
    xs = xs.astype(np.float64) - w / 2.0
    ys = ys.astype(np.float64) - h / 2.0
    diag = int(np.hypot(w, h)) + 2

    def score(angle_deg: float) -> float:
        a = np.deg2rad(angle_deg)
        # y coordinate after rotating points by -angle (i.e. the correction)
        yr = xs * np.sin(a) + ys * np.cos(a)
        prof = np.bincount((yr + diag / 2).astype(np.int64), minlength=diag)
        d = np.diff(prof.astype(np.float64))
        return float(np.dot(d, d))

    coarse = np.arange(-max_angle, max_angle + 1e-9, 0.25)
    scores = [score(a) for a in coarse]
    best = float(coarse[int(np.argmax(scores))])
    fine = np.arange(best - 0.3, best + 0.3 + 1e-9, 0.02)
    fscores = [score(a) for a in fine]
    best = float(fine[int(np.argmax(fscores))])
    # reject flat/ambiguous results (e.g. pages with almost no text)
    s0 = score(0.0)
    if s0 > 0 and max(fscores) < s0 * 1.02:
        return 0.0
    # `best` is the skew of the text lines in OpenCV's angle convention;
    # the correction is the opposite rotation.
    return -best


def page_color(arr: np.ndarray) -> tuple:
    """Representative paper colour, taken from the bright pixels near the crop border."""
    a = to_uint8(arr)
    h, w = a.shape[:2]
    b = max(4, int(min(h, w) * 0.06))
    band = np.concatenate([
        a[:b].reshape(-1, *a.shape[2:]), a[-b:].reshape(-1, *a.shape[2:]),
        a[:, :b].reshape(-1, *a.shape[2:]), a[:, -b:].reshape(-1, *a.shape[2:]),
    ])
    g = band if band.ndim == 1 else band.mean(axis=1)
    thr = np.percentile(g, 40)
    sel = band[g >= thr]
    if sel.size == 0:
        sel = band
    med = np.median(sel, axis=0)
    scale = 257 if arr.dtype == np.uint16 else 1
    if np.ndim(med) == 0:
        return (float(med) * scale,)
    return tuple(float(v) * scale for v in med)


def rotate_fill(arr: np.ndarray, angle_deg: float, fill) -> np.ndarray:
    """Rotate around the centre keeping the size; uncovered corners get the flat colour `fill`."""
    h, w = arr.shape[:2]
    M = cv2.getRotationMatrix2D((w / 2.0, h / 2.0), angle_deg, 1.0)
    border = tuple(fill) + (0,) * (4 - len(fill)) if len(fill) < 4 else tuple(fill)
    if arr.ndim == 2:
        border = (fill[0], fill[0], fill[0], 0)
    return cv2.warpAffine(arr, M, (w, h), flags=cv2.INTER_CUBIC,
                          borderMode=cv2.BORDER_CONSTANT, borderValue=border)


def _as3(x: np.ndarray) -> np.ndarray:
    return x if x.ndim == 3 else x[:, :, None]


def _push_pull(img: np.ndarray, weight: np.ndarray) -> np.ndarray:
    """Fill pixels with weight 0 by smoothly extending the surrounding (weighted) pixels.

    Classic push-pull: build a weighted image pyramid until every pixel has support,
    then blend coarser levels back in only where the finer level has no data.
    img: HxWxC float32, weight: HxW float32 in [0, 1].
    """
    levels = []
    ci = img * weight[:, :, None]
    cw = weight.copy()
    while True:
        levels.append((ci, cw))
        if cw.min() > 1e-4 or min(cw.shape) <= 8:
            break
        ci = _as3(cv2.pyrDown(ci))
        cw = cv2.pyrDown(cw)
    ci, cw = levels[-1]
    filled = ci / np.maximum(cw, 1e-6)[:, :, None]
    if cw.min() <= 1e-4:   # degenerate (almost no support at all): use the global mean
        mean = (ci.reshape(-1, ci.shape[2]).sum(0) / max(cw.sum(), 1e-6)).astype(np.float32)
        filled[cw <= 1e-4] = mean
    for ci, cw in reversed(levels[:-1]):
        up = _as3(cv2.pyrUp(filled, dstsize=(cw.shape[1], cw.shape[0])))
        norm = ci / np.maximum(cw, 1e-6)[:, :, None]
        a = np.clip(cw, 0.0, 1.0)[:, :, None]
        filled = norm * a + up * (1.0 - a)
    return filled


def rotate_content_aware(arr: np.ndarray, angle_deg: float) -> np.ndarray:
    """Rotate around the centre; fill the uncovered corner triangles from their surroundings.

    * Colour: taken from the neighbouring pixels along each edge (push-pull
      extension), so a triangle next to a black scanner border becomes black and
      one next to the paper becomes paper-coloured - also when this changes along
      the same edge. Printed text is ignored when sampling the colour.
    * Texture: the fine grain of the neighbouring area (mirrored across the edge)
      is added on top, with its contrast limited so that letters are not copied.
    """
    h, w = arr.shape[:2]
    M = cv2.getRotationMatrix2D((w / 2.0, h / 2.0), angle_deg, 1.0)
    rot = cv2.warpAffine(arr, M, (w, h), flags=cv2.INTER_CUBIC, borderMode=cv2.BORDER_REFLECT_101)
    cover = cv2.warpAffine(np.ones((h, w), np.float32), M, (w, h), flags=cv2.INTER_LINEAR,
                           borderMode=cv2.BORDER_CONSTANT, borderValue=0)
    valid = cover > 0.999
    if valid.all():
        return rot
    maxv = 65535.0 if arr.dtype == np.uint16 else 255.0
    f = _as3(rot.astype(np.float32))

    # --- colour (low frequencies) from valid neighbours, ignoring ink
    g8 = _gray8(rot)
    bg = cv2.medianBlur(g8, 31 if min(h, w) > 200 else 5)
    ink = g8.astype(np.int16) < bg.astype(np.int16) - 28
    wgt = (valid & ~ink).astype(np.float32)
    if wgt.sum() < 50:
        wgt = valid.astype(np.float32)
    # work on a reduced copy for speed - colour varies slowly
    s = min(1.0, 900.0 / max(h, w))
    if s < 1.0:
        sw, sh = max(8, int(w * s)), max(8, int(h * s))
        f_s = _as3(cv2.resize(f, (sw, sh), interpolation=cv2.INTER_AREA))
        w_s = cv2.resize(wgt, (sw, sh), interpolation=cv2.INTER_AREA)
        # renormalise the area-averaged colour by the area-averaged weight
        fw_s = _as3(cv2.resize(f * wgt[:, :, None], (sw, sh), interpolation=cv2.INTER_AREA))
        f_s = fw_s / np.maximum(w_s, 1e-6)[:, :, None]
        w_s = (w_s > 0.5).astype(np.float32)
        low = _as3(cv2.resize(_push_pull(f_s, w_s), (w, h), interpolation=cv2.INTER_LINEAR))
    else:
        low = _push_pull(f, wgt)

    # --- texture (high frequencies) from the mirrored neighbourhood
    blur = _as3(cv2.GaussianBlur(f, (0, 0), 3.0))
    hp = f - blur
    ring = valid & (cv2.dilate((~valid).astype(np.uint8), np.ones((41, 41), np.uint8)) > 0) & ~ink
    sample = hp[ring] if ring.any() else hp[valid]
    if sample.size:
        lim = 2.5 * 1.4826 * np.median(np.abs(sample - np.median(sample, axis=0)), axis=0) + 1e-3
    else:
        lim = np.full((f.shape[2],), 4.0, np.float32)
    hp = np.clip(hp, -lim, lim)
    fill = low + hp

    # --- composite with a slightly feathered seam
    alpha = cv2.GaussianBlur(cv2.erode(valid.astype(np.float32), np.ones((3, 3), np.uint8)), (0, 0), 1.0)
    alpha = np.where(valid, alpha, 0.0)[:, :, None]
    out = f * alpha + fill * (1.0 - alpha)
    out = np.clip(out, 0, maxv).astype(arr.dtype)
    return out[:, :, 0] if arr.ndim == 2 else out


def deskew(arr: np.ndarray, max_angle: float = 5.0, min_angle: float = 0.05,
           corner_fill: str = "smart") -> tuple[np.ndarray, float]:
    angle = estimate_skew(arr, max_angle)
    if abs(angle) < min_angle:
        return arr, 0.0
    if corner_fill == "paper":
        return rotate_fill(arr, angle, page_color(arr)), angle
    return rotate_content_aware(arr, angle), angle


def convert_mode(arr: np.ndarray, mode: str, threshold: int = 0) -> np.ndarray:
    """mode: 'color' | 'gray' | 'bw'. bw returns a bool array (True = white)."""
    if mode == "color":
        if arr.ndim == 2:
            return arr
        return arr
    if arr.ndim == 3:
        if arr.dtype == np.uint16:
            g = (arr[..., 0] * 0.299 + arr[..., 1] * 0.587 + arr[..., 2] * 0.114).astype(np.uint16)
        else:
            g = cv2.cvtColor(arr, cv2.COLOR_RGB2GRAY)
    else:
        g = arr
    if mode == "gray":
        return g
    g8 = to_uint8(g)
    if threshold and 0 < threshold < 255:
        return g8 > threshold
    t, _ = cv2.threshold(g8, 0, 255, cv2.THRESH_BINARY | cv2.THRESH_OTSU)
    return g8 > t


# --------------------------------------------------------------------------- saving

def save_image(path: str, arr: np.ndarray, fmt: str, info: ImageInfo, *,
               jpeg_quality: int = 95, tif_compression: str = "none") -> None:
    """Write atomically (temp file + rename) so an interrupted batch never leaves half files."""
    os.makedirs(os.path.dirname(path) or ".", exist_ok=True)
    tmp = path + ".part"
    dpi = (float(info.dpi[0]), float(info.dpi[1]))
    is_color = arr.ndim == 3
    icc = info.icc if (is_color and info.icc) else None
    try:
        if fmt == "tif":
            kw = {}
            if arr.dtype == bool:
                photometric = "minisblack"
                if tif_compression == "lzw":
                    kw["compression"] = "lzw"
            else:
                photometric = "rgb" if is_color else "minisblack"
                if tif_compression == "lzw":
                    kw["compression"] = "lzw"
            extratags = []
            if icc:
                extratags.append((TAG_ICC, 7, len(icc), icc, True))
            tifffile.imwrite(   # the TIFF Software tag must be 7-bit ASCII, so the name is transliterated
                tmp, arr, photometric=photometric, resolution=dpi, resolutionunit="INCH",
                software="Kadromat", metadata=None, extratags=extratags,
                rowsperstrip=None, **kw,
            )
        else:
            a8 = to_uint8(arr)
            im = Image.fromarray(a8 if arr.dtype != bool else (arr.astype(np.uint8) * 255))
            if fmt == "jpg":
                im.save(tmp, "JPEG", quality=int(jpeg_quality), dpi=dpi,
                        subsampling=0 if jpeg_quality >= 90 else 2, optimize=True,
                        **({"icc_profile": icc} if icc else {}))
            elif fmt == "png":
                if arr.dtype == bool:
                    im = im.convert("1")
                im.save(tmp, "PNG", dpi=dpi, **({"icc_profile": icc} if icc else {}))
            else:
                raise ValueError(tr("Непознат формат: {fmt}").format(fmt=fmt))
        os.replace(tmp, path)
    except BaseException:
        try:
            if os.path.exists(tmp):
                os.remove(tmp)
        except OSError:
            pass
        raise


def render_frame(src: np.ndarray, info: ImageInfo, frame, rect) -> tuple[np.ndarray, float]:
    """Produce the output pixels of one frame for one source image. Returns (array, deskew angle)."""
    c = crop(src, rect)
    angle = 0.0
    if frame.deskew:
        c, angle = deskew(c, corner_fill=getattr(frame, "corner_fill", "smart"))
    c = convert_mode(c, frame.color_mode, frame.bw_threshold)
    return c, angle
