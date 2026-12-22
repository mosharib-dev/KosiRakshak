import io
from pathlib import Path

import numpy as np
import pytest
import rasterio
from rasterio.crs import CRS
from rasterio.transform import from_origin

from app.ai.flood_model import UNAVAILABLE_MESSAGE, otsu_threshold, threshold_segment
from app.geospatial import demo_raster
from app.geospatial.raster import RasterError, describe, read_band, row_pixel_areas_m2
from app.models import FloodPolygon


def write_tif(path: Path, arr: np.ndarray, *, crs="EPSG:4326", transform=None, nodata=None, tags=None) -> Path:
    h, w = arr.shape
    transform = transform or from_origin(86.0, 26.5, 0.001, 0.001)
    with rasterio.open(path, "w", driver="GTiff", height=h, width=w, count=1, dtype="float32",
                       crs=crs, transform=transform, nodata=nodata) as dst:
        dst.write(arr.astype(np.float32), 1)
        if tags:
            dst.update_tags(**tags)
    return path


def synthetic(seed=1):
    """Known layout: 120x120 image, dark 30x40 block = flood, rest bright land, with noise."""
    rng = np.random.default_rng(seed)
    arr = np.full((120, 120), -8.0) + rng.normal(0, 1.0, (120, 120))
    truth = np.zeros((120, 120), bool)
    truth[40:70, 50:90] = True
    arr[truth] = -22.0 + rng.normal(0, 1.0, truth.sum())
    return arr.astype(np.float32), truth


def upload(client, headers, path: Path, name="scene.tif", **data):
    return client.post("/api/satellite/images", files={"file": (name, path.read_bytes(), "image/tiff")},
                       data=data, headers=headers)


# ---------- raster validation and areas ----------
def test_non_tiff_and_missing_crs_are_rejected(tmp_path):
    fake = tmp_path / "fake.tif"
    fake.write_bytes(b"<html>nope</html>")
    with pytest.raises(RasterError, match="not a TIFF"):
        describe(fake)
    no_crs = write_tif(tmp_path / "nocrs.tif", np.zeros((10, 10)), crs=None)
    with pytest.raises(RasterError, match="coordinate reference system"):
        describe(no_crs)


def test_rotated_raster_is_refused(tmp_path):
    from affine import Affine
    p = write_tif(tmp_path / "rot.tif", np.zeros((10, 10)), transform=Affine(0.001, 0.0002, 86, 0.0002, -0.001, 26.5))
    with pytest.raises(RasterError, match="Rotated"):
        describe(p)


def test_geodesic_pixel_area_matches_wgs84_reference():
    # One 1 deg x 1 deg cell at the equator. WGS84 ellipsoid value is about 12,308.8 km2.
    area_km2 = row_pixel_areas_m2(from_origin(0, 1, 1, 1), CRS.from_epsg(4326), 1)[0] / 1e6
    assert area_km2 == pytest.approx(12308.8, rel=0.001)


def test_geographic_row_areas_shrink_towards_the_pole():
    eq = row_pixel_areas_m2(from_origin(0, 1, 0.001, 0.001), CRS.from_epsg(4326), 1)[0]
    high = row_pixel_areas_m2(from_origin(0, 61, 0.001, 0.001), CRS.from_epsg(4326), 1)[0]
    assert high < eq * 0.6  # cos(60 deg) = 0.5, so the cell is roughly half the area


def test_projected_pixel_area_is_exact():
    areas = row_pixel_areas_m2(from_origin(0, 0, 10, 10), CRS.from_epsg(32645), 5)
    assert np.allclose(areas, 100.0)


# ---------- segmentation ----------
def test_otsu_separates_dark_and_bright_populations():
    arr, _ = synthetic()
    thr, dprime = otsu_threshold(arr.ravel())
    assert -20 < thr < -10  # between the dark (-22) and bright (-8) populations
    assert dprime > 6


def test_threshold_segment_recovers_the_dark_block():
    arr, truth = synthetic()
    seg = threshold_segment(arr, np.ones_like(arr, bool))
    inter = (seg.flood & truth).sum()
    union = (seg.flood | truth).sum()
    assert inter / union > 0.95
    assert seg.low_contrast is False


def test_uniform_scene_is_flagged_as_low_contrast():
    rng = np.random.default_rng(3)
    arr = rng.normal(-8, 1, (80, 80)).astype(np.float32)
    seg = threshold_segment(arr, np.ones_like(arr, bool))
    assert seg.low_contrast is True
    assert any("Low contrast" in n for n in seg.notes)


def test_nodata_pixels_never_count_as_flood(tmp_path):
    arr, _ = synthetic()
    arr[:10, :] = -9999
    p = write_tif(tmp_path / "nd.tif", arr, nodata=-9999)
    values, valid = read_band(p, 1)
    assert not valid[:10, :].any()
    seg = threshold_segment(values, valid, threshold=-15.0)
    assert not seg.flood[:10, :].any()


# ---------- API workflow ----------
def test_upload_rules(client, make_user, tmp_path):
    staff = make_user("coordinator")
    arr, _ = synthetic()
    ok = write_tif(tmp_path / "ok.tif", arr)
    assert upload(client, {}, ok).status_code == 401
    assert upload(client, make_user("volunteer", "v@t.org")["headers"], ok).status_code == 403
    assert upload(client, staff["headers"], ok, name="scene.png").status_code == 422
    fake = tmp_path / "fake.tif"
    fake.write_bytes(b"not a tiff at all")
    assert upload(client, staff["headers"], fake).status_code == 422
    r = upload(client, staff["headers"], ok, sensor="Sentinel-1", acquired_at="2024-07-14")
    assert r.status_code == 201, r.text
    body = r.json()
    assert body["is_demo"] is False and body["data_status"] == "UNVERIFIED_UPLOAD"
    assert body["width"] == 120 and body["crs"] == "EPSG:4326"


def test_demo_raster_is_marked_demo_only_from_its_own_tag(client, make_user):
    staff = make_user("admin")
    demo = demo_raster.write(Path(__file__).parent / "_tmp_demo.tif")
    try:
        r = upload(client, staff["headers"], demo)
        assert r.status_code == 201 and r.json()["is_demo"] is True
    finally:
        demo.unlink(missing_ok=True)


def test_threshold_analysis_end_to_end(client, make_user, tmp_path, db):
    staff = make_user("admin")
    arr, truth = synthetic()
    img = upload(client, staff["headers"], write_tif(tmp_path / "scene.tif", arr)).json()
    r = client.post("/api/ai/flood-analysis", json={"satellite_image_id": img["id"], "mode": "threshold"},
                    headers=staff["headers"])
    assert r.status_code == 201, r.text
    a = r.json()
    assert a["status"] == "completed" and a["mode"] == "threshold"
    res = a["results"]
    assert res["method"] == "threshold_otsu"
    assert res["data_status"] == "UNVERIFIED_ESTIMATE"
    assert res["flooded_pixels"] == pytest.approx(truth.sum(), rel=0.05)
    # Independent check of the area: counted pixels times the geodesic row areas.
    with rasterio.open(tmp_path / "scene.tif") as src:
        row_areas = row_pixel_areas_m2(src.transform, src.crs, src.height)
    flood_rows = np.asarray(threshold_segment(arr, np.ones_like(arr, bool)).flood).sum(axis=1)
    expected_km2 = float(np.dot(flood_rows, row_areas)) / 1e6
    assert a["flooded_area_km2"] == pytest.approx(expected_km2, rel=1e-4)
    assert any("not an official" in s for s in res["limitations"])
    assert a["has_preview"] is True and a["preview_url"]

    polys = db.query(FloodPolygon).filter(FloodPolygon.analysis_id == a["id"]).all()
    assert len(polys) == 1 and polys[0].is_demo is False

    png = client.get(a["preview_url"], headers=staff["headers"])
    assert png.status_code == 200 and png.headers["content-type"] == "image/png"
    assert png.content[:8] == b"\x89PNG\r\n\x1a\n"
    assert client.get(a["preview_url"]).status_code == 401


def test_model_mode_reports_unavailable_without_weights(client, make_user, tmp_path, db):
    staff = make_user("admin")
    img = upload(client, staff["headers"], write_tif(tmp_path / "s.tif", synthetic()[0])).json()
    r = client.post("/api/ai/flood-analysis", json={"satellite_image_id": img["id"], "mode": "model"},
                    headers=staff["headers"])
    a = r.json()
    assert a["status"] == "unavailable"
    assert a["message"] == UNAVAILABLE_MESSAGE
    assert a["flooded_area_km2"] is None
    assert db.query(FloodPolygon).filter(FloodPolygon.analysis_id == a["id"]).count() == 0


def test_public_sees_only_completed_analyses(client, make_user, tmp_path):
    staff = make_user("admin")
    img = upload(client, staff["headers"], write_tif(tmp_path / "s.tif", synthetic()[0])).json()
    done = client.post("/api/ai/flood-analysis", json={"satellite_image_id": img["id"]}, headers=staff["headers"]).json()
    client.post("/api/ai/flood-analysis", json={"satellite_image_id": img["id"], "mode": "model"}, headers=staff["headers"])
    public = client.get("/api/ai/analyses").json()
    assert public["scope"] == "completed_public"
    assert [i["id"] for i in public["items"]] == [done["id"]]
    assert client.get(f"/api/ai/analyses/{done['id']}").status_code == 200
    staff_view = client.get("/api/ai/analyses", headers=staff["headers"]).json()
    assert len(staff_view["items"]) == 2


def test_bad_band_and_unknown_image_are_rejected(client, make_user, tmp_path):
    staff = make_user("admin")
    img = upload(client, staff["headers"], write_tif(tmp_path / "s.tif", synthetic()[0])).json()
    r = client.post("/api/ai/flood-analysis", json={"satellite_image_id": img["id"], "band": 2}, headers=staff["headers"])
    assert r.status_code == 422
    import uuid
    r2 = client.post("/api/ai/flood-analysis", json={"satellite_image_id": str(uuid.uuid4())}, headers=staff["headers"])
    assert r2.status_code == 404


def test_status_is_honest_about_the_model(client):
    s = client.get("/api/ai/status").json()
    assert s["accuracy_reported"] is False
    modes = {m["mode"]: m for m in s["methods"]}
    assert modes["threshold"]["is_machine_learning"] is False
    assert modes["model"]["available"] is False and modes["model"]["message"] == UNAVAILABLE_MESSAGE


def test_demo_raster_has_nodata_border_and_dark_channel(tmp_path):
    p = demo_raster.write(tmp_path / "demo.tif")
    arr, valid = read_band(p, 1)
    assert not valid[:6, :].any() and valid[50:250, 50:350].all()
    assert (arr[valid] < -15).sum() > 500  # the synthetic channel and ponds exist


# ---------- optional U-Net (runs only when torch is installed) ----------
def test_unet_forward_shape():
    torch = pytest.importorskip("torch")
    from app.ai.unet import FloodUNet
    net = FloodUNet(base=4).eval()
    with torch.no_grad():
        out = net(torch.zeros(1, 1, 256, 256))
    assert tuple(out.shape) == (1, 1, 256, 256)
