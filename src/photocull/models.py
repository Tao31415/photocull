"""Data model for photocull results.

Everything here is JSON-serialisable via ``dataclasses.asdict``; keep field
names stable — they are the public contract of ``--json`` output.
"""

from __future__ import annotations

from dataclasses import asdict, dataclass, field
from typing import Any

SCHEMA_VERSION = 1


@dataclass(slots=True)
class CameraInfo:
    make: str | None = None
    model: str | None = None
    lens: str | None = None
    software: str | None = None


@dataclass(slots=True)
class ExposureInfo:
    f_number: float | None = None
    exposure_time: str | None = None
    iso: int | None = None
    focal_length_mm: float | None = None
    focal_length_35mm: int | None = None
    exposure_bias: float | None = None
    flash: bool | None = None


@dataclass(slots=True)
class GpsInfo:
    lat: float | None = None
    lon: float | None = None
    altitude_m: float | None = None


@dataclass(slots=True)
class Meta:
    captured_at: str | None = None
    camera: CameraInfo = field(default_factory=CameraInfo)
    exposure: ExposureInfo = field(default_factory=ExposureInfo)
    gps: GpsInfo = field(default_factory=GpsInfo)
    width: int | None = None
    height: int | None = None
    orientation: int | None = None
    color_space: str | None = None


@dataclass(slots=True)
class TechnicalScores:
    sharpness: float = 0.0
    exposure: float = 0.0
    dynamic_range: float = 0.0
    noise: float = 0.0
    level: float = 0.0


@dataclass(slots=True)
class AestheticScores:
    composition: float = 0.0
    color: float = 0.0
    balance: float = 0.0
    reflection: float = 0.0


@dataclass(slots=True)
class Scores:
    total: float = 0.0
    technical: TechnicalScores = field(default_factory=TechnicalScores)
    aesthetic: AestheticScores = field(default_factory=AestheticScores)


@dataclass(slots=True)
class Metrics:
    """Raw measurements, kept for calibration and debugging."""

    laplacian_var: float = 0.0
    tenengrad: float = 0.0
    mean_luma: float = 0.0
    std_luma: float = 0.0
    p01: int = 0
    p99: int = 0
    clipped_black: float = 0.0
    clipped_white: float = 0.0
    noise_sigma: float = 0.0
    tilt_degrees: float = 0.0
    mirror_score: float = 0.0
    thirds_energy: float = 0.0
    detail: float = 0.0
    saturation: float = 0.0


@dataclass(slots=True)
class PhotoResult:
    path: str
    filename: str
    dir: str
    size_bytes: int
    mtime: str
    meta: Meta = field(default_factory=Meta)
    scores: Scores = field(default_factory=Scores)
    metrics: Metrics = field(default_factory=Metrics)
    flags: list[str] = field(default_factory=list)
    notes: list[str] = field(default_factory=list)
    phash: int = 0
    duplicate_of: str | None = None
    error: str | None = None

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


@dataclass(slots=True)
class Report:
    root: str
    generated_at: str
    tool_version: str
    counts: dict[str, int]
    config: dict[str, Any]
    photos: list[PhotoResult]

    def to_dict(self) -> dict[str, Any]:
        return {
            "schema_version": SCHEMA_VERSION,
            "tool": {"name": "photocull", "version": self.tool_version},
            "root": self.root,
            "generated_at": self.generated_at,
            "counts": self.counts,
            "config": self.config,
            "photos": [p.to_dict() for p in self.photos],
        }
