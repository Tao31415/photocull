"""Tests for burst dedupe."""

from __future__ import annotations

import numpy as np

from photocull.dedupe import Candidate, hamming, plane_hash, suppress


def _gradient() -> np.ndarray:
    return np.tile(np.linspace(0, 255, 120), (90, 1)).astype(np.float32)


def test_hash_is_stable() -> None:
    img = _gradient()
    assert plane_hash(img) == plane_hash(img.copy())


def test_hash_ignores_small_noise() -> None:
    rng = np.random.default_rng(1)
    base = _gradient()
    noisy = np.clip(base + rng.normal(0, 3, base.shape), 0, 255).astype(np.float32)
    assert hamming(plane_hash(base), plane_hash(noisy)) <= 6


def test_suppress_keeps_best_of_burst() -> None:
    cands = [
        Candidate(index=0, phash=0b1111, score=4.5),
        Candidate(index=1, phash=0b1110, score=4.4),
        Candidate(index=2, phash=0b0000000011111111, score=3.0),
    ]
    dropped = suppress(cands, threshold=2)
    assert dropped == {1: 0}
