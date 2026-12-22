"""Satellite GeoTIFF intake and flood analysis orchestration (Phase 5).

Every analysis is persisted, including failures and the "unavailable" state, so the history is honest.
Results are AI-derived or threshold-derived estimates. They are kept separate from community reports.
"""
from __future__ import annotations

import logging
import re
import shutil
import uuid
from datetime import datetime, timezone
from pathlib import Path

import numpy as np
import rasterio
from PIL import Image
from geoalchemy2.shape import from_shape
from rasterio.features import shapes as raster_shapes
from rasterio.warp import transform_geom
from shapely.geometry import MultiPolygon, mapping, shape
from sqlalchemy.orm import Session

from app.ai.flood_model import (ModelUnavailable, model_segment, model_status, threshold_segment)
from app.core.constants import FLOOD_POLYGON_MAX, FLOOD_POLYGON_MIN_PIXELS
from app.geospatial import raster as r
from app.models import FloodAnalysis, FloodPolygon, SatelliteImage
from app.models.user import User
from app.services import photos as photo_svc
from app.services.audit import log_action

log = logging.getLogger(__name__)

LIMITATIONS = [
    "This is an estimate from one satellite scene. It is not an official flood observation or warning.",
    "Dark surfaces that are not water (radar shadow, smooth soil, roads, permanent water bodies) can be classified as flood.",
    "Boundaries are limited by pixel size. Areas use the WGS84 ellipsoid for geographic coordinates.",
    "No accuracy has been measured for this method on validated reference data.",
]


class IntakeError(ValueError):
    def __init__(self, status: int, message: str):
        super().__init__(message)
        self.status = status


def _safe_name(name: str | None) -> str:
    base = Path(name or "scene.tif").name
    base = re.sub(r"[^A-Za-z0-9._-]+", "_", base)[:200] or "scene.tif"
    return base


def _parse_date(text: str | None) -> datetime | None:
    if not text:
        return None
    for fmt in ("%Y-%m-%d", "%Y-%m-%dT%H:%M:%S%z", "%Y-%m-%dT%H:%M:%S", "%Y:%m:%d %H:%M:%S", "%Y-%m-%d %H:%M:%S"):
        try:
            d = datetime.strptime(text.strip(), fmt)
            return d.replace(tzinfo=d.tzinfo or timezone.utc)
        except ValueError:
            continue
    return None


def store_upload(db: Session, src_path: Path, filename: str, user: User, sensor: str | None,
                 acquired_text: str | None) -> SatelliteImage:
    """Validate an already-written temp file, move it into storage, and create the database record."""
    try:
        info = r.describe(src_path)
    except r.RasterError as e:
        raise IntakeError(422, str(e))
    rel = Path("satellite") / f"{uuid.uuid4().hex}.tif"
    dest = photo_svc.upload_root() / rel
    dest.parent.mkdir(parents=True, exist_ok=True)
    shutil.move(str(src_path), dest)
    # Demo status comes only from the file's own tag written by the demo generator, so users cannot mark real data as demo.
    is_demo = info.tags.get("DATA_STATUS") == "DEMO"
    acquired = _parse_date(acquired_text) or _parse_date(info.acquired_at_text)
    img = SatelliteImage(
        filename=_safe_name(filename), stored_path=str(rel), sensor=(sensor or info.sensor_text or None),
        crs=info.crs, width=info.width, height=info.height, band_count=info.band_count, acquired_at=acquired,
        bbox=from_shape(r.bbox_polygon(info), srid=4326), uploaded_by=user.id, is_demo=is_demo,
        raster_meta={"dtype": info.dtype, "nodata": info.nodata, "pixel_size": list(info.pixel_size),
                     "pixel_size_m_approx": info.pixel_size_m, "is_geographic": info.is_geographic,
                     "bounds_4326": list(info.bounds_4326),
                     "tags": {k: v for k, v in info.tags.items() if k in ("DATA_STATUS", "DATA_NOTE", "SENSOR", "TIFFTAG_DATETIME")}},
    )
    db.add(img)
    db.flush()
    log_action(db, user.id, "satellite.upload", "satellite_image", str(img.id),
               {"pixels": info.width * info.height, "is_demo": is_demo})
    db.commit()
    db.refresh(img)
    return img


def image_path(img: SatelliteImage) -> Path:
    return photo_svc.upload_root() / img.stored_path


def _vectorise(flood: np.ndarray, transform, crs) -> tuple[MultiPolygon | None, int, int]:
    """Return (multipolygon in EPSG:4326, polygons kept, polygons dropped)."""
    if not flood.any():
        return None, 0, 0
    pixel_area_src = abs(transform.a * transform.e - transform.b * transform.d)
    polys = []
    for geom, val in raster_shapes(flood.astype(np.uint8), mask=flood, transform=transform):
        if val != 1:
            continue
        p = shape(geom)
        if p.is_empty:
            continue
        if pixel_area_src and p.area / pixel_area_src < FLOOD_POLYGON_MIN_PIXELS:
            continue
        polys.append(p)
    polys.sort(key=lambda p: p.area, reverse=True)
    dropped = max(0, len(polys) - FLOOD_POLYGON_MAX)
    polys = polys[:FLOOD_POLYGON_MAX]
    if not polys:
        return None, 0, dropped
    if crs is not None and crs.to_epsg() != 4326:
        polys = [shape(transform_geom(crs, "EPSG:4326", mapping(p))) for p in polys]
    mp = MultiPolygon([p if p.geom_type == "Polygon" else p.buffer(0) for p in polys])
    return mp, len(polys), dropped


def _preview(arr: np.ndarray, valid: np.ndarray, flood: np.ndarray, out: Path) -> None:
    vals = arr[valid]
    lo, hi = np.percentile(vals, [2, 98]) if vals.size else (0.0, 1.0)
    gray = np.clip((arr - lo) / max(hi - lo, 1e-6), 0, 1)
    rgb = np.stack([gray, gray, gray], axis=-1) * 255
    rgb[~valid] = 0
    rgb[flood] = rgb[flood] * 0.35 + np.array([255, 60, 60]) * 0.65
    img = Image.fromarray(rgb.astype(np.uint8))
    img.thumbnail((1200, 1200))
    out.parent.mkdir(parents=True, exist_ok=True)
    img.save(out, format="PNG", optimize=True)


def run_analysis(db: Session, img: SatelliteImage, user: User, mode: str, band: int = 1,
                 threshold: float | None = None) -> FloodAnalysis:
    now = datetime.now(timezone.utc)
    analysis = FloodAnalysis(satellite_image_id=img.id, status="processing", mode=mode,
                             started_at=now, created_by=user.id, is_demo=img.is_demo)
    db.add(analysis)
    db.flush()
    path = image_path(img)

    if mode == "model":
        status = model_status()
        if not status["available"]:
            analysis.status = "unavailable"
            analysis.message = status["message"]
            analysis.completed_at = datetime.now(timezone.utc)
            log_action(db, user.id, "analysis.unavailable", "flood_analysis", str(analysis.id), {"reason": status["message"]})
            db.commit()
            db.refresh(analysis)
            return analysis

    try:
        arr, valid = r.read_band(path, band)
        if mode == "model":
            seg = model_segment(arr, valid)
        else:
            seg = threshold_segment(arr, valid, threshold=threshold)
        flood = seg.flood

        with rasterio.open(path) as src:
            transform, crs, height = src.transform, src.crs, src.height
        row_areas = r.row_pixel_areas_m2(transform, crs, height)
        counts = flood.sum(axis=1).astype(np.float64)
        area_m2 = float(np.dot(counts, row_areas))
        flooded = int(flood.sum())
        valid_n = int(valid.sum())

        geom, kept, dropped = _vectorise(flood, transform, crs)
        preview_rel = Path("analyses") / f"{analysis.id}.png"
        _preview(arr, valid, flood, photo_svc.upload_root() / preview_rel)

        results = {
            "image_id": str(img.id), "band": band, "method": seg.method, "model_version": seg.model_version,
            "threshold": None if seg.threshold is None else round(seg.threshold, 6),
            "threshold_units": seg.threshold_units, "low_contrast": seg.low_contrast, "notes": seg.notes,
            "flooded_pixels": flooded, "valid_pixels": valid_n,
            "flooded_share_of_valid": round(flooded / valid_n, 6) if valid_n else 0.0,
            "flooded_area_km2": round(area_m2 / 1e6, 6),
            "pixel_size_m_approx": img.raster_meta.get("pixel_size_m_approx") if img.raster_meta else None,
            "polygon_count": kept, "polygons_dropped": dropped,
            "observation_date": img.acquired_at.isoformat() if img.acquired_at else None,
            "data_status": "DEMO" if img.is_demo else "UNVERIFIED_ESTIMATE",
            "limitations": LIMITATIONS + (["DEMO: synthetic raster. Not a satellite observation."] if img.is_demo else []),
        }
        analysis.status = "completed"
        analysis.result_path = str(preview_rel)
        analysis.flooded_area_km2 = results["flooded_area_km2"]
        analysis.model_version = seg.model_version
        analysis.results = results
        analysis.message = "; ".join(seg.notes) or None
        analysis.completed_at = datetime.now(timezone.utc)
        if geom is not None:
            db.add(FloodPolygon(analysis_id=analysis.id, geom=from_shape(geom, srid=4326),
                                observed_at=img.acquired_at or analysis.completed_at,
                                source=f"AI analysis {analysis.id} ({seg.method}, unverified)",
                                confidence=None, is_demo=img.is_demo))
    except ModelUnavailable as e:
        analysis.status = "unavailable"
        analysis.message = str(e)
        analysis.completed_at = datetime.now(timezone.utc)
    except (r.RasterError, ValueError) as e:
        analysis.status = "failed"
        analysis.message = str(e)
        analysis.completed_at = datetime.now(timezone.utc)
    except Exception:  # never leave a job stuck in "processing"
        log.exception("flood analysis %s failed", analysis.id)
        analysis.status = "failed"
        analysis.message = "Unexpected error during processing. The operator log has details."
        analysis.completed_at = datetime.now(timezone.utc)
    log_action(db, user.id, "analysis.run", "flood_analysis", str(analysis.id),
               {"mode": mode, "status": analysis.status, "band": band})
    db.commit()
    db.refresh(analysis)
    return analysis
