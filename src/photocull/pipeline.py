"""Scan orchestration: walk a directory, score each photo, collect results."""

from __future__ import annotations

import datetime as _dt
import os
from collections.abc import Iterable, Iterator
from concurrent.futures import ProcessPoolExecutor
from dataclasses import dataclass, field
from pathlib import Path

from PIL import Image

from . import __version__
from .dedupe import Candidate, plane_hash, suppress
from .metadata import extract_from_image, file_stamps
from .models import PhotoResult, Report
from .scoring import measure, plane_from_image, score

# HEIC/HEIF is iPhone's default; it needs pillow-heif registered once.
try:  # pragma: no cover - optional dependency
    import pillow_heif

    pillow_heif.register_heif_opener()
    _HEIC = True
except ImportError:  # pragma: no cover
    _HEIC = False

SUPPORTED_EXT = {".jpg", ".jpeg", ".png", ".webp", ".tif", ".tiff", ".bmp"}
if _HEIC:
    SUPPORTED_EXT |= {".heic", ".heif"}

DEFAULT_MIN_SCORE = 4.0


@dataclass(slots=True)
class Config:
    root: Path
    recursive: bool = True
    workers: int = 0
    min_score: float = DEFAULT_MIN_SCORE
    dedupe: bool = True
    dedupe_threshold: int = 6
    ext: set[str] = field(default_factory=lambda: set(SUPPORTED_EXT))


def iter_images(cfg: Config) -> Iterator[Path]:
    root = cfg.root
    if root.is_file():
        if root.suffix.lower() in cfg.ext:
            yield root
        return
    if cfg.recursive:
        for dirpath, dirnames, filenames in os.walk(root):
            dirnames.sort()
            for name in sorted(filenames):
                p = Path(dirpath) / name
                if p.suffix.lower() in cfg.ext:
                    yield p
    else:
        for p in sorted(root.iterdir()):
            if p.is_file() and p.suffix.lower() in cfg.ext:
                yield p


def analyse(path: Path) -> PhotoResult:
    """Open *path* once, extract metadata and metrics from the same decode."""
    stat_size, mtime = file_stamps(path)
    result = PhotoResult(
        path=str(path),
        filename=path.name,
        dir=str(path.parent),
        size_bytes=stat_size,
        mtime=mtime,
    )
    try:
        with Image.open(path) as im:
            result.meta = extract_from_image(im)
            plane = plane_from_image(im)
        result.phash = plane_hash(plane.luma)
        metrics = measure(plane)
        result.metrics = metrics
        result.scores = score(metrics)
        result.flags, result.notes = _annotate(result)
    except Exception as exc:
        result.error = f"{type(exc).__name__}: {exc}"
    return result


def _annotate(result: PhotoResult) -> tuple[list[str], list[str]]:
    s = result.scores
    flags: list[str] = []
    notes: list[str] = []
    t, a = s.technical, s.aesthetic

    if t.sharpness < 2.5:
        flags.append("soft")
    if t.exposure < 2.5:
        flags.append("exposure")
    if t.noise < 2.5:
        flags.append("noisy")
    if t.level < 2.5:
        flags.append("tilted")
    if a.reflection >= 3.5:
        notes.append("reflection")
    if a.composition >= 3.5:
        notes.append("thirds")
    if s.total >= 4.5:
        notes.append("top-pick")
    return flags, notes


def _worker(path_str: str) -> PhotoResult:
    """Top-level so it can be pickled by ProcessPoolExecutor."""
    return analyse(Path(path_str))


def run(cfg: Config) -> Report:
    paths = list(iter_images(cfg))
    if cfg.workers and cfg.workers > 1 and len(paths) > 8:
        # Processes, not threads: Pillow releases the GIL for little of the JPEG
        # decode path, so threads serialise and give no speedup.
        with ProcessPoolExecutor(max_workers=cfg.workers) as pool:
            results: list[PhotoResult] = list(
                pool.map(_worker, [str(p) for p in paths], chunksize=8)
            )
    else:
        results = [analyse(p) for p in paths]

    results.sort(key=lambda r: (-r.scores.total, r.filename))

    if cfg.dedupe:
        candidates = [
            Candidate(index=i, phash=r.phash, score=r.scores.total)
            for i, r in enumerate(results)
            if r.error is None
        ]
        for dropped, kept in suppress(candidates, cfg.dedupe_threshold).items():
            results[dropped].duplicate_of = results[kept].filename

    ok = sum(1 for r in results if r.error is None)
    unique = sum(1 for r in results if r.error is None and r.duplicate_of is None)
    counts = {
        "total": len(results),
        "scored": ok,
        "failed": len(results) - ok,
        "duplicates": ok - unique,
        "unique": unique,
        "above_min": sum(
            1
            for r in results
            if r.error is None and r.duplicate_of is None and r.scores.total >= cfg.min_score
        ),
    }
    return Report(
        root=str(cfg.root),
        generated_at=_dt.datetime.now().isoformat(timespec="seconds"),
        tool_version=__version__,
        counts=counts,
        config={
            "min_score": cfg.min_score,
            "workers": cfg.workers,
            "recursive": cfg.recursive,
            "dedupe": cfg.dedupe,
            "dedupe_threshold": cfg.dedupe_threshold,
        },
        photos=results,
    )


def top(report: Report, n: int) -> Iterable[PhotoResult]:
    """Best *n* photos, skipping burst duplicates unless nothing else is left."""
    scored = [r for r in report.photos if r.error is None]
    unique = [r for r in scored if r.duplicate_of is None]
    return unique[:n]
