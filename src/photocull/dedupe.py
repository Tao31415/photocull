"""Burst / near-duplicate suppression.

Straight dHash: shrink the luma plane to 9x8, compare horizontal neighbours,
pack into 64 bits. Two frames within a Hamming distance of ``threshold`` are
treated as the same moment, and only the higher-scoring one survives.
"""

from __future__ import annotations

from dataclasses import dataclass

import numpy as np
from PIL import Image

DEFAULT_THRESHOLD = 10


def plane_hash(luma: np.ndarray, size: int = 8) -> int:
    """dHash of a float luma plane (already decoded, no file access)."""
    small = Image.fromarray(np.clip(luma, 0, 255).astype(np.uint8)).resize(
        (size + 1, size), Image.Resampling.BILINEAR
    )
    arr = np.asarray(small, dtype=np.int16)
    value = 0
    for bit in (arr[:, 1:] > arr[:, :-1]).flatten():
        value = (value << 1) | int(bit)
    return value


def hamming(a: int, b: int) -> int:
    return (a ^ b).bit_count()


@dataclass(slots=True)
class Candidate:
    index: int  # position in the result list
    phash: int
    score: float


def suppress(candidates: list[Candidate], threshold: int = DEFAULT_THRESHOLD) -> dict[int, int]:
    """Return ``{dropped_index: kept_index}``; candidates must be best-first."""
    kept: list[Candidate] = []
    dropped: dict[int, int] = {}
    for cand in candidates:
        match = next((k for k in kept if hamming(cand.phash, k.phash) <= threshold), None)
        if match is not None:
            dropped[cand.index] = match.index
        else:
            kept.append(cand)
    return dropped
