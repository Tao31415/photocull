"""End-to-end CLI test on a tiny synthetic JPEG, checking the JSON contract."""

from __future__ import annotations

import json
from pathlib import Path

from PIL import Image

from photocull.cli import main


def _make_photo(path: Path, seed: int) -> None:
    import numpy as np

    rng = np.random.default_rng(seed)
    arr = rng.integers(40, 220, (480, 640, 3), dtype=np.uint8)
    Image.fromarray(arr).save(path, quality=90)


def test_cli_writes_report(tmp_path: Path) -> None:
    photo = tmp_path / "a.jpg"
    _make_photo(photo, 0)
    out = tmp_path / "report.json"

    code = main([str(tmp_path), "--json", str(out), "--quiet", "--no-dedupe"])
    assert code == 0

    doc = json.loads(out.read_text(encoding="utf-8"))
    assert doc["schema_version"] == 1
    assert doc["counts"]["total"] == 1
    assert doc["counts"]["scored"] == 1

    p = doc["photos"][0]
    assert p["filename"] == "a.jpg"
    assert p["dir"] == str(tmp_path)
    assert p["size_bytes"] > 0
    assert p["meta"]["width"] == 640
    assert 0.0 <= p["scores"]["total"] <= 5.0
    for key in ("sharpness", "exposure", "dynamic_range", "noise", "level"):
        assert 0.0 <= p["scores"]["technical"][key] <= 5.0
    for key in ("composition", "color", "balance", "reflection"):
        assert 0.0 <= p["scores"]["aesthetic"][key] <= 5.0


def test_cli_top_and_copy(tmp_path: Path) -> None:
    for i in range(3):
        _make_photo(tmp_path / f"p{i}.jpg", i)
    dest = tmp_path / "picks"

    code = main([str(tmp_path), "--top", "2", "--copy-to", str(dest), "--quiet", "--no-dedupe"])
    assert code == 0
    assert len(list(dest.glob("*.jpg"))) == 2
