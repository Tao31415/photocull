"""EXIF / metadata extraction.

Pure Pillow: no external exiftool dependency, so the Nuitka binary stays
self-contained. Values are split across IFD0, the EXIF sub-IFD (0x8769) and
the GPS sub-IFD (0x8825), so every lookup tries the sub-IFD first and falls
back to IFD0.
"""

from __future__ import annotations

import datetime as _dt
import os
from pathlib import Path
from typing import Any

from PIL import ExifTags, Image

from .models import CameraInfo, ExposureInfo, GpsInfo, Meta

EXIF_IFD = 0x8769
GPS_IFD = 0x8825

_TAG_BY_NAME: dict[str, int] = {name: int(tag) for tag, name in ExifTags.TAGS.items()}
_GPS_TAG_BY_NAME: dict[str, int] = {name: int(tag) for tag, name in ExifTags.GPSTAGS.items()}


def _tag(name: str, default: int) -> int:
    return _TAG_BY_NAME.get(name, default)


def _gps_tag(name: str, default: int) -> int:
    return _GPS_TAG_BY_NAME.get(name, default)


def _value(exif: Any, sub: dict[int, Any], name: str, default: int) -> Any:
    """Read *name* from the sub-IFD, then IFD0."""
    tag = _tag(name, default)
    val = sub.get(tag)
    if val is None:
        val = exif.get(tag)
    return val


def _rational(value: Any) -> float | None:
    if value is None:
        return None
    try:
        num = float(value)
    except (TypeError, ValueError, ZeroDivisionError):
        return None
    if num != num or abs(num) == float("inf"):
        return None
    return num


def _dms_to_degrees(dms: Any, ref: Any) -> float | None:
    """Convert a (deg, min, sec) triple to signed decimal degrees.

    Returns ``None`` for the all-zero placeholder DJI writes when the GNSS fix
    never succeeded (``GPSStatus == 'V'``).
    """
    if not dms:
        return None
    try:
        deg, minute, sec = (float(x) for x in dms)
    except (TypeError, ValueError, ZeroDivisionError):
        return None
    if deg == 0.0 and minute == 0.0 and sec == 0.0:
        return None
    total = deg + minute / 60.0 + sec / 3600.0
    if isinstance(ref, bytes):
        ref = ref.decode("ascii", "ignore")
    if ref and str(ref).upper() in {"S", "W"}:
        total = -total
    return round(total, 7)


def _exposure_string(value: Any) -> str | None:
    if value is None:
        return None
    try:
        seconds = float(value)
    except (TypeError, ValueError, ZeroDivisionError):
        return None
    if seconds <= 0:
        return None
    if seconds >= 1:
        return f"{seconds:g}s"
    return f"1/{round(1 / seconds)}s"


def _parse_datetime(raw: Any) -> str | None:
    if not raw:
        return None
    text = str(raw).strip().replace("\x00", "")
    for fmt in ("%Y:%m:%d %H:%M:%S", "%Y-%m-%d %H:%M:%S"):
        try:
            return _dt.datetime.strptime(text, fmt).isoformat(timespec="seconds")
        except ValueError:
            continue
    return None


def _text(value: Any) -> str | None:
    if value is None:
        return None
    text = str(value).strip().replace("\x00", "")
    return text or None


def _int(value: Any) -> int | None:
    if value is None:
        return None
    try:
        return int(value)
    except (TypeError, ValueError):
        return None


def extract(path: Path) -> Meta:
    """Return the metadata block for *path*; never raises."""
    with Image.open(path) as im:
        return extract_from_image(im)


def extract_from_image(im: Image.Image) -> Meta:
    """Read metadata from an already-open image (single decode per file)."""
    meta = Meta()
    try:
        meta.width, meta.height = im.size
        if im.mode in {"CMYK", "LAB"}:
            meta.color_space = im.mode
        exif = im.getexif()
        if not exif:
            return meta
        sub = exif.get_ifd(EXIF_IFD)
        meta.orientation = _int(exif.get(_tag("Orientation", 274)))

        meta.captured_at = _parse_datetime(
            _value(exif, sub, "DateTimeOriginal", 36867) or _value(exif, sub, "DateTime", 306)
        )
        meta.camera = CameraInfo(
            make=_text(exif.get(_tag("Make", 271))),
            model=_text(exif.get(_tag("Model", 272))),
            lens=_text(_value(exif, sub, "LensModel", 42036))
            or _lens_spec(_value(exif, sub, "LensSpecification", 42034)),
            software=_text(exif.get(_tag("Software", 305))),
        )
        meta.exposure = ExposureInfo(
            f_number=_rational(_value(exif, sub, "FNumber", 33437)),
            exposure_time=_exposure_string(_value(exif, sub, "ExposureTime", 33434)),
            iso=_int(_value(exif, sub, "ISOSpeedRatings", 34855)),
            focal_length_mm=_rational(_value(exif, sub, "FocalLength", 37386)),
            focal_length_35mm=_int(_value(exif, sub, "FocalLengthIn35mmFilm", 41989)),
            exposure_bias=_rational(_value(exif, sub, "ExposureBiasValue", 37380)),
            flash=bool(_int(_value(exif, sub, "Flash", 37385)) or 0),
        )
        gps = exif.get_ifd(GPS_IFD)
        if gps:
            meta.gps = GpsInfo(
                lat=_dms_to_degrees(
                    gps.get(_gps_tag("GPSLatitude", 2)),
                    gps.get(_gps_tag("GPSLatitudeRef", 1)),
                ),
                lon=_dms_to_degrees(
                    gps.get(_gps_tag("GPSLongitude", 4)),
                    gps.get(_gps_tag("GPSLongitudeRef", 3)),
                ),
                altitude_m=_rational(gps.get(_gps_tag("GPSAltitude", 6))),
            )
    except Exception:
        pass
    return meta


def _lens_spec(spec: Any) -> str | None:
    """Render a LensSpecification tuple as '20mm f/2.0'."""
    try:
        values = [float(x) for x in spec]
    except (TypeError, ValueError):
        return None
    if len(values) != 4:
        return None
    min_f, max_f, min_a, max_a = values
    focal = f"{min_f:g}mm" if min_f == max_f else f"{min_f:g}-{max_f:g}mm"
    aperture = f"f/{min_a:g}" if min_a == max_a else f"f/{min_a:g}-{max_a:g}"
    return f"{focal} {aperture}"


def file_stamps(path: Path) -> tuple[int, str]:
    stat = os.stat(path)
    mtime = _dt.datetime.fromtimestamp(stat.st_mtime).isoformat(timespec="seconds")
    return stat.st_size, mtime
