"""Tests for scoring maths. No image decoding needed — metrics are synthetic."""

from __future__ import annotations

from dataclasses import fields

import numpy as np
import pytest

from photocull.models import Metrics
from photocull.scoring import Plane, _band, _curve, _thirds_energy, measure, score


def _plane(arr: np.ndarray) -> Plane:
    chroma = np.zeros_like(arr, dtype=np.float32)
    return Plane(luma=arr.astype(np.float32), chroma=chroma)


def test_curve_is_monotonic_and_bounded() -> None:
    asc = [_curve(x, 1.0, 5.0, 9.0) for x in range(0, 15)]
    assert asc[0] >= 0.0 and asc[-1] <= 1.0
    assert asc == sorted(asc)


def test_curve_descending_anchors_reward_small_values() -> None:
    small = _curve(0.5, 9.0, 5.0, 1.0)
    large = _curve(8.0, 9.0, 5.0, 1.0)
    assert small > large
    assert _curve(5.0, 9.0, 5.0, 1.0) == pytest.approx(0.55, abs=0.01)


def test_band_plateau() -> None:
    assert _band(100.0, 45.0, 95.0, 165.0, 225.0) == 1.0
    assert _band(10.0, 45.0, 95.0, 165.0, 225.0) == 0.0
    assert _band(70.0, 45.0, 95.0, 165.0, 225.0) == pytest.approx(0.5)


def test_flat_image_has_no_detail() -> None:
    m = measure(_plane(np.full((200, 200), 128.0)))
    assert m.laplacian_var == 0.0
    assert m.mean_luma == 128.0


def test_noise_raises_sigma() -> None:
    rng = np.random.default_rng(0)
    clean = np.full((200, 200), 128.0, dtype=np.float32)
    noisy = np.clip(clean + rng.normal(0, 8, clean.shape), 0, 255)
    assert measure(_plane(noisy)).noise_sigma > measure(_plane(clean)).noise_sigma


def test_thirds_energy_higher_on_grid_lines() -> None:
    flat = np.full((300, 300), 100.0, dtype=np.float32)
    lined = flat.copy()
    lined[:, 100] = 255.0
    lined[:, 200] = 255.0
    assert _thirds_energy(lined) > _thirds_energy(flat)


def _good_metrics(**overrides: float) -> Metrics:
    base: dict[str, float] = {
        "laplacian_var": 500.0,
        "tenengrad": 9000.0,
        "mean_luma": 120.0,
        "std_luma": 50.0,
        "p01": 20,
        "p99": 230,
        "noise_sigma": 1.0,
        "tilt_degrees": 0.1,
        "mirror_score": 0.9,
        "thirds_energy": 0.55,
        "saturation": 0.3,
        "detail": 0.09,
    }
    base.update(overrides)
    return Metrics(**base)


def test_score_is_bounded() -> None:
    s = score(_good_metrics())
    assert 0.0 <= s.total <= 5.0
    for group in (s.technical, s.aesthetic):
        for f in fields(group):
            assert 0.0 <= getattr(group, f.name) <= 5.0


def test_score_penalises_tilt_and_clipping() -> None:
    good = score(_good_metrics())
    bad = score(_good_metrics(tilt_degrees=5.0, clipped_white=0.3))
    assert bad.total < good.total
