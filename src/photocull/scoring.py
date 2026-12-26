"""Image quality metrics and scoring.

Two layers:

* ``measure`` — OpenCV/numpy metrics on a downscaled plane.
* ``score``   — maps metrics to 0-5 subscores with saturating curves.

Deliberately no ML: the binary must stay small and start instantly.
Calibration anchors (p10/p50/p90) were measured on ~750 DJI Pocket, Sony and
iPhone travel photos; see ``docs/SCORING.md``.
"""

from __future__ import annotations

from dataclasses import dataclass

import cv2
import numpy as np
from PIL import Image, ImageOps

from .models import AestheticScores, Metrics, Scores, TechnicalScores

# Long edge used for all analysis. 768 px is plenty of texture for every metric
# here and halves JPEG decode cost versus 1024.
ANALYSIS_EDGE = 768


@dataclass(slots=True)
class Plane:
    luma: np.ndarray  # float32, 0..255
    chroma: np.ndarray  # float32, 0..1 saturation per pixel

    @property
    def height(self) -> int:
        return int(self.luma.shape[0])

    @property
    def width(self) -> int:
        return int(self.luma.shape[1])


def load_plane(path: str) -> Plane:
    with Image.open(path) as im:
        return plane_from_image(im)


def plane_from_image(im: Image.Image) -> Plane:
    """Build a plane from an already-open image (avoids a second decode)."""
    # draft() must precede any pixel access to let libjpeg do DCT scaling.
    im.draft("RGB", (ANALYSIS_EDGE, ANALYSIS_EDGE))
    im = ImageOps.exif_transpose(im)
    if im.mode != "RGB":
        im = im.convert("RGB")
    if max(im.size) > ANALYSIS_EDGE:
        im.thumbnail((ANALYSIS_EDGE, ANALYSIS_EDGE), Image.Resampling.BILINEAR)
    rgb = np.asarray(im, dtype=np.float32)

    r, g, b = rgb[..., 0], rgb[..., 1], rgb[..., 2]
    luma = 0.299 * r + 0.587 * g + 0.114 * b
    mx = np.max(rgb, axis=2)
    mn = np.min(rgb, axis=2)
    chroma = np.where(mx > 0, (mx - mn) / np.maximum(mx, 1.0), 0.0)
    return Plane(luma=luma, chroma=chroma)


def measure(plane: Plane) -> Metrics:
    a = plane.luma
    u8 = np.clip(a, 0, 255).astype(np.uint8)
    m = Metrics()

    m.mean_luma = float(a.mean())
    m.std_luma = float(a.std())

    hist = np.bincount(u8.ravel(), minlength=256).astype(np.float64)
    total = hist.sum()
    cum = np.cumsum(hist) / total
    m.p01 = int(np.searchsorted(cum, 0.01))
    m.p99 = int(np.searchsorted(cum, 0.99))
    m.clipped_black = float(hist[:3].sum() / total)
    m.clipped_white = float(hist[253:].sum() / total)

    # Sharpness: OpenCV Laplacian variance on a normalised copy so the value is
    # comparable across sensors, plus Tenengrad for edge strength.
    m.laplacian_var = float(cv2.Laplacian(u8, cv2.CV_64F).var())
    m.tenengrad = _tenengrad(u8)

    m.noise_sigma = _noise_sigma(a)
    m.tilt_degrees = _tilt_degrees(u8)
    m.mirror_score = _mirror_score(a)
    m.thirds_energy = _thirds_energy(a)
    m.saturation = float(plane.chroma.mean())
    m.detail = float(cv2.Canny(u8, 60, 160).mean() / 255.0)
    return m


def _tenengrad(u8: np.ndarray) -> float:
    """Mean squared Sobel gradient — classic focus measure, edge-weighted."""
    gx = cv2.Sobel(u8, cv2.CV_64F, 1, 0, ksize=3)
    gy = cv2.Sobel(u8, cv2.CV_64F, 0, 1, ksize=3)
    return float(np.mean(gx * gx + gy * gy))


def _noise_sigma(a: np.ndarray) -> float:
    """Noise floor estimated from the flattest 10% of 8x8 blocks.

    A global Laplacian MAD would count fine texture and foliage as noise, which
    punishes sharp photos. The quietest blocks are dominated by sensor noise
    alone, so their median standard deviation is a fair noise proxy.
    """
    k = 8
    h, w = (a.shape[0] // k) * k, (a.shape[1] // k) * k
    if h < k * 2 or w < k * 2:
        return 0.0
    blocks = a[:h, :w].reshape(h // k, k, w // k, k)
    var = blocks.var(axis=(1, 3)).ravel()
    var.sort()
    flat = var[: max(1, int(var.size * 0.10))]
    return float(np.sqrt(np.median(flat)))


def _tilt_degrees(u8: np.ndarray) -> float:
    """Roll estimate from long, near-horizontal Hough lines.

    Horizon, water lines and shorelines are the only things that define roll;
    Hough gives them directly instead of guessing from gradient statistics.
    Weighted by line length, so a single long shore outvotes many short edges.
    Returns 0.0 when no credible horizontal line exists.
    """
    h, w = u8.shape
    if h < 64 or w < 64:
        return 0.0

    small = cv2.resize(u8, (max(320, w // 2), max(320, h // 2)), interpolation=cv2.INTER_AREA)
    edges = cv2.Canny(small, 50, 150)
    min_len = int(small.shape[1] * 0.35)
    lines = cv2.HoughLinesP(
        edges,
        rho=1,
        theta=np.pi / 360,
        threshold=max(50, min_len // 3),
        minLineLength=min_len,
        maxLineGap=int(min_len * 0.08),
    )
    if lines is None or len(lines) == 0:
        return 0.0

    segments = np.asarray(lines).reshape(-1, 4)
    weighted: list[tuple[float, float]] = []
    for x1, y1, x2, y2 in segments:
        dx, dy = float(x2 - x1), float(y2 - y1)
        if dx == 0:
            continue
        length = float(np.hypot(dx, dy))
        angle = float(np.degrees(np.arctan2(dy, dx)))
        # Fold onto [-90, 90): a line is direction-less.
        if angle > 90:
            angle -= 180
        elif angle < -90:
            angle += 180
        if abs(angle) <= 12.0:
            weighted.append((angle, length))
    if len(weighted) < 3:
        return 0.0

    angles = np.array([a for a, _ in weighted])
    weights = np.array([ln for _, ln in weighted])
    order = np.argsort(angles)
    cum = np.cumsum(weights[order])
    median = float(angles[order][np.searchsorted(cum, cum[-1] / 2.0)])
    return round(median, 2)


def _mirror_diff(arr: np.ndarray) -> float:
    h, w = arr.shape
    if h < 40 or w < 40:
        return 255.0
    best = 255.0
    col_lo, col_hi = int(w * 0.2), int(w * 0.8)
    for axis in range(int(h * 0.35), int(h * 0.65)):
        k = min(axis, h - axis - 1, int(h * 0.15))
        if k < 12:
            continue
        top = arr[axis - k : axis][::-1]
        bot = arr[axis : axis + k]
        d = float(np.abs(top - bot)[:, col_lo:col_hi].mean())
        if d < best:
            best = d
    return best


def _mirror_score(a: np.ndarray) -> float:
    """0..1 confidence that the frame has a horizontal reflection axis."""
    small = a[::3, ::3] if a.size > 160_000 else a
    return float(np.clip(1.0 - _mirror_diff(small) / 35.0, 0.0, 1.0))


def _thirds_energy(a: np.ndarray) -> float:
    """Share of gradient energy sitting on the rule-of-thirds lines, 0..1."""
    g = np.abs(np.diff(a, axis=1))[:-1, :] + np.abs(np.diff(a, axis=0))[:, :-1]
    h, w = g.shape
    if h < 9 or w < 9:
        return 0.0
    band = max(2, int(min(h, w) * 0.03))
    mask = np.zeros_like(g, dtype=bool)
    for frac in (1 / 3, 2 / 3):
        cy, cx = int(h * frac), int(w * frac)
        mask[max(0, cy - band) : cy + band, :] = True
        mask[:, max(0, cx - band) : cx + band] = True
    total = float(g.sum())
    if total <= 0:
        return 0.0
    share = float(g[mask].sum()) / total
    area = float(mask.mean())
    return float(np.clip(0.5 + (share - area) * 2.5, 0.0, 1.0))


# --- scoring -----------------------------------------------------------------
#
# Anchors are (p10, p50, p90) of each metric across the calibration set. A
# metric at p10 maps to ~0.15, p50 to ~0.55, p90 to ~0.95 — this keeps every
# subscore informative instead of pinning most photos at 5.0.


def _curve(x: float, p10: float, p50: float, p90: float) -> float:
    """Map *x* onto 0..1 through three percentile anchors (p10, p50, p90).

    Anchors may be ascending (bigger is better) or descending (smaller is
    better). Scores are 0.15 at p10, 0.55 at p50 and 0.95 at p90, so every
    subscore stays spread out instead of saturating at 5.0.
    """
    if p90 < p50:  # smaller is better
        return float(np.interp(x, [p90, p50, p10], [0.95, 0.55, 0.15], left=1.0, right=0.0))
    return float(np.interp(x, [p10, p50, p90], [0.15, 0.55, 0.95], left=0.0, right=1.0))


def _band(x: float, lo: float, ideal_lo: float, ideal_hi: float, hi: float) -> float:
    """Plateau score: 1.0 inside [ideal_lo, ideal_hi], ramps at the edges."""
    if x < lo or x > hi:
        return 0.0
    if x < ideal_lo:
        return (x - lo) / (ideal_lo - lo)
    if x > ideal_hi:
        return 1.0 - (x - ideal_hi) / (hi - ideal_hi)
    return 1.0


_WEIGHTS_TECH = {
    "sharpness": 0.32,
    "exposure": 0.26,
    "dynamic_range": 0.14,
    "noise": 0.14,
    "level": 0.14,
}
_WEIGHTS_AES = {
    "composition": 0.40,
    "color": 0.30,
    "balance": 0.30,
}
TECH_SHARE = 0.60
REFLECTION_BONUS = 0.25


def score(m: Metrics) -> Scores:
    # Anchors are (p10, p50, p90) measured over the full 751-shot DJI set.
    sharp_raw = 0.60 * _curve(m.laplacian_var, 130.0, 380.0, 1030.0) + 0.40 * _curve(
        m.tenengrad, 4000.0, 8250.0, 15900.0
    )
    tech = TechnicalScores(
        sharpness=5.0 * sharp_raw,
        exposure=_exposure_score(m),
        dynamic_range=5.0 * _curve(m.p99 - m.p01, 196.0, 216.0, 232.0),
        noise=5.0 * _curve(m.noise_sigma, 1.93, 0.69, 0.39),
        # 43% of shots have no long horizon line at all; tilt 0 is the best case.
        level=5.0 * _curve(abs(m.tilt_degrees), 8.0, 1.5, 0.0),
    )
    aes = AestheticScores(
        composition=5.0
        * (
            0.50 * _curve(m.thirds_energy, 0.46, 0.52, 0.57)
            + 0.50 * _curve(m.detail, 0.06, 0.11, 0.19)
        ),
        color=5.0 * _band(m.saturation, 0.05, 0.28, 0.46, 0.72),
        balance=5.0 * _curve(abs(m.mean_luma - 122.0), 55.0, 22.0, 5.0),
        reflection=5.0 * _curve(m.mirror_score, 0.0, 0.12, 0.45),
    )
    total = _weighted(tech, aes) + REFLECTION_BONUS * _curve(m.mirror_score, 0.3, 0.45, 0.7)
    total = min(total, 5.0)
    return Scores(total=round(total, 2), technical=tech, aesthetic=aes)


def _exposure_score(m: Metrics) -> float:
    mean_ok = _band(m.mean_luma, 30.0, 105.0, 150.0, 225.0)
    spread_ok = _band(m.std_luma, 15.0, 45.0, 62.0, 110.0)
    clip_ok = 1.0 - float(np.clip((m.clipped_black + m.clipped_white - 0.005) / 0.06, 0.0, 1.0))
    return 5.0 * (0.40 * mean_ok + 0.35 * spread_ok + 0.25 * clip_ok)


def _weighted(tech: TechnicalScores, aes: AestheticScores) -> float:
    t = sum(getattr(tech, k) * w for k, w in _WEIGHTS_TECH.items())
    a = sum(getattr(aes, k) * w for k, w in _WEIGHTS_AES.items())
    return TECH_SHARE * t + (1.0 - TECH_SHARE) * a
