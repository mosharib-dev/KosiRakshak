"""Writes a SYNTHETIC, clearly labelled demo GeoTIFF for testing the upload and analysis pipeline.

It is NOT satellite data. It contains a meandering low-backscatter channel and a few ponds on land with
noise, a nodata border, and DATA_STATUS=DEMO in its tags. The location is only an example extent.
Run:  python -m app.geospatial.demo_raster
"""
from __future__ import annotations

from pathlib import Path

import numpy as np
import rasterio
from rasterio.transform import from_origin

REPO_ROOT = Path(__file__).resolve().parents[3]

OUT = REPO_ROOT / "data" / "demo" / "DEMO_synthetic_sar_channel.tif"
WEST, NORTH, RES = 86.40, 26.30, 0.001
W, H = 400, 300


def build() -> np.ndarray:
    rng = np.random.default_rng(20240714)
    lat = NORTH - (np.arange(H) + 0.5) * RES
    lon = WEST + (np.arange(W) + 0.5) * RES
    LON, LAT = np.meshgrid(lon, lat)
    centre = 86.56 + 0.07 * np.sin(2 * np.pi * LAT * 1.5)
    channel = np.abs(LON - centre) < 0.006
    ponds = np.zeros_like(channel)
    for cx, cy, rad in [(86.66, 26.12, 0.010), (86.47, 26.22, 0.007)]:
        ponds |= (LON - cx) ** 2 + (LAT - cy) ** 2 < rad ** 2
    dark = channel | ponds
    values = np.where(dark, -21.0, -8.0) + rng.normal(0, 1.4, size=(H, W))
    values = values.astype(np.float32)
    border = 6
    values[:border, :] = -9999
    values[-border:, :] = -9999
    values[:, :border] = -9999
    values[:, -border:] = -9999
    return values


def write(path: Path = OUT) -> Path:
    path.parent.mkdir(parents=True, exist_ok=True)
    data = build()
    profile = dict(driver="GTiff", height=H, width=W, count=1, dtype="float32", crs="EPSG:4326",
                   transform=from_origin(WEST, NORTH, RES, RES), nodata=-9999)
    with rasterio.open(path, "w", **profile) as dst:
        dst.write(data, 1)
        dst.update_tags(DATA_STATUS="DEMO", DATA_NOTE="Synthetic demo raster. Not satellite data.",
                        SENSOR="SYNTHETIC", TIFFTAG_DATETIME="2024:07:14 05:12:00",
                        UNITS="dB (synthetic backscatter)")
    return path


if __name__ == "__main__":
    print("wrote", write())
