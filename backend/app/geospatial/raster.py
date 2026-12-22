"""GeoTIFF handling: validation, metadata, band reads and ground-area calculation.

Area rules
- Geographic CRS (degrees, e.g. EPSG:4326): each row of pixels has a different ground area, because
  longitude degrees shrink towards the poles. Row areas are computed on the WGS84 ellipsoid with pyproj.Geod.
- Projected CRS in metres: pixel area is |a*e - b*d|, the same for every pixel.
- Other linear units are converted to metres. Rotated rasters (non-zero b or d) are refused.
"""
from __future__ import annotations

import math
from dataclasses import dataclass, field
from pathlib import Path

import numpy as np
import rasterio
from rasterio.crs import CRS
from rasterio.warp import transform_bounds
from shapely.geometry import Polygon, box
from pyproj import Geod

from app.core.constants import RASTER_MAX_PIXELS

TIFF_MAGIC = (b"II*\x00", b"MM\x00*", b"II+\x00", b"MM\x00+")  # classic and BigTIFF, both byte orders
_GEOD = Geod(ellps="WGS84")


class RasterError(ValueError):
    pass


@dataclass
class RasterInfo:
    width: int
    height: int
    band_count: int
    dtype: str
    crs: str | None
    is_geographic: bool
    pixel_size: tuple[float, float]  # (abs x, abs y) in CRS units
    pixel_size_m: float              # approximate, for display
    nodata: float | None
    bounds_4326: tuple[float, float, float, float]  # west, south, east, north
    tags: dict[str, str] = field(default_factory=dict)
    acquired_at_text: str | None = None
    sensor_text: str | None = None


def check_magic(path: Path) -> None:
    with path.open("rb") as f:
        head = f.read(4)
    if head not in TIFF_MAGIC:
        raise RasterError("The file is not a TIFF image")


def describe(path: Path) -> RasterInfo:
    """Validate a GeoTIFF and return its metadata. Raises RasterError with a user-facing message."""
    check_magic(path)
    try:
        with rasterio.open(path) as src:
            if src.crs is None:
                raise RasterError("The GeoTIFF has no coordinate reference system (CRS). It cannot be located.")
            if src.transform is None or src.transform.is_identity:
                raise RasterError("The GeoTIFF has no georeferencing transform.")
            if src.transform.b != 0 or src.transform.d != 0:
                raise RasterError("Rotated rasters are not supported. Reproject to a north-up grid first.")
            if src.width * src.height > RASTER_MAX_PIXELS:
                raise RasterError(f"Raster is too large ({src.width}x{src.height}). Limit is "
                                  f"{RASTER_MAX_PIXELS:,} pixels.")
            if src.count < 1:
                raise RasterError("The GeoTIFF has no bands.")
            dtype = src.dtypes[0]
            if not np.issubdtype(np.dtype(dtype), np.number):
                raise RasterError("Band data type must be numeric.")
            crs = src.crs
            is_geo = crs.is_geographic
            if not is_geo and not _linear_metres(crs):
                raise RasterError("Unsupported CRS units. Use degrees or a metric projection.")
            a, e = abs(src.transform.a), abs(src.transform.e)
            pixel_m = _pixel_size_m(src.transform, crs, src.height)
            west, south, east, north = transform_bounds(crs, "EPSG:4326", *src.bounds)
            tags = {k: v for k, v in src.tags().items()}
            return RasterInfo(
                width=src.width, height=src.height, band_count=src.count, dtype=dtype,
                crs=crs.to_string() if crs else None, is_geographic=is_geo, pixel_size=(a, e),
                pixel_size_m=round(pixel_m, 3), nodata=src.nodata,
                bounds_4326=(west, south, east, north), tags=tags,
                acquired_at_text=tags.get("TIFFTAG_DATETIME") or tags.get("ACQUISITION_DATE") or tags.get("DATE_ACQUIRED"),
                sensor_text=tags.get("SENSOR") or tags.get("SATELLITE") or tags.get("PLATFORM"),
            )
    except RasterError:
        raise
    except rasterio.errors.RasterioIOError:
        raise RasterError("The file could not be read as a GeoTIFF")


def _linear_metres(crs: CRS) -> bool:
    """True when the projected CRS has a known linear unit (converted to metres when computing areas)."""
    try:
        return crs.linear_units_factor[1] > 0
    except Exception:
        return False


def _pixel_size_m(transform, crs: CRS, height: int) -> float:
    row_areas = row_pixel_areas_m2(transform, crs, height)
    return math.sqrt(float(np.median(row_areas)))


def row_pixel_areas_m2(transform, crs: CRS, height: int) -> np.ndarray:
    """Ground area in square metres of one pixel, for every row of the raster."""
    a, b, c, d, e, f = transform.a, transform.b, transform.c, transform.d, transform.e, transform.f
    if crs.is_geographic:
        areas = np.empty(height, dtype=np.float64)
        width_deg = abs(a)
        for r in range(height):
            top = f + e * r
            bottom = top + e
            lon0 = c
            lon1 = c + a
            ring_lons = [lon0, lon1, lon1, lon0]
            ring_lats = [top, top, bottom, bottom]
            area, _ = _GEOD.polygon_area_perimeter(ring_lons, ring_lats)
            areas[r] = abs(area)
        return areas
    factor = crs.linear_units_factor[1]
    per_pixel = abs(a * e - b * d) * factor * factor
    return np.full(height, per_pixel, dtype=np.float64)


def bbox_polygon(info: RasterInfo) -> Polygon:
    w, s, e, n = info.bounds_4326
    return box(w, s, e, n)


def read_band(path: Path, band: int) -> tuple[np.ndarray, np.ndarray]:
    """Return (values as float32, valid mask). Invalid = nodata, NaN or infinite."""
    with rasterio.open(path) as src:
        if band < 1 or band > src.count:
            raise RasterError(f"Band {band} does not exist. The file has {src.count} band(s).")
        arr = src.read(band).astype(np.float32)
        nodata = src.nodata
    valid = np.isfinite(arr)
    if nodata is not None and not math.isnan(nodata):
        valid &= arr != np.float32(nodata)
    return arr, valid
