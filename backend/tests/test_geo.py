import json

import pytest
from sqlalchemy import func, select

from app.database import seed, seed_geo
from app.models import Block, FloodPolygon, Infrastructure, Village
from app.services import scoring
from app.services.geojson_import import GeoImportError, import_geojson


def fc(*features):
    return {"type": "FeatureCollection", "features": list(features)}


def pt(name, lon, lat, **props):
    return {"type": "Feature", "properties": {"name": name, **props}, "geometry": {"type": "Point", "coordinates": [lon, lat]}}


def poly(lon, lat, d=0.01, **props):
    ring = [[lon, lat], [lon + d, lat], [lon + d, lat + d], [lon, lat + d], [lon, lat]]
    return {"type": "Feature", "properties": props, "geometry": {"type": "Polygon", "coordinates": [ring]}}


# ---------- import ----------
def test_import_villages_points_and_polygons(db):
    r = import_geojson(db, "villages", fc(pt("Alpha", 86.6, 26.1), poly(86.5, 26.0, name="Beta")), is_demo=True, source="T1")
    assert r["imported"] == 2 and r["skipped"] == 0
    beta = db.scalar(select(Village).where(Village.name == "Beta"))
    assert beta.boundary is not None and beta.location is not None


def test_import_rejects_bad_features_but_keeps_good(db):
    bad = [pt("Far", 10.0, 50.0), pt("", 86.6, 26.1), {"type": "Feature", "properties": {"name": "NoGeom"}, "geometry": None}]
    r = import_geojson(db, "villages", fc(pt("Ok", 86.6, 26.1), *bad), is_demo=True, source="T2")
    assert r["imported"] == 1 and r["skipped"] == 3
    assert any("outside Bihar" in e for e in r["errors"])


def test_import_requires_source_and_wgs84_and_featurecollection(db):
    with pytest.raises(GeoImportError):
        import_geojson(db, "villages", fc(), is_demo=True, source="")
    with pytest.raises(GeoImportError):
        import_geojson(db, "villages", {"type": "Feature"}, is_demo=True, source="x")
    with pytest.raises(GeoImportError):
        import_geojson(db, "villages", {**fc(), "crs": {"properties": {"name": "urn:ogc:def:crs:EPSG::32645"}}}, is_demo=True, source="x")


def test_reimport_same_source_replaces(db):
    import_geojson(db, "villages", fc(pt("A", 86.6, 26.1), pt("B", 86.7, 26.2)), is_demo=False, source="S")
    r = import_geojson(db, "villages", fc(pt("A", 86.6, 26.1)), is_demo=False, source="S")
    assert r["replaced"] == 2
    assert db.scalar(select(func.count()).select_from(Village)) == 1


def test_population_ignored_without_source(db):
    r = import_geojson(db, "villages", fc(pt("P", 86.6, 26.1, population=1200)), is_demo=False, source="S")
    assert r["population_ignored_no_source"] == 1
    assert db.scalar(select(Village.population)) is None
    import_geojson(db, "villages", fc(pt("P", 86.6, 26.1, population=1200, population_source="Census 2011")), is_demo=False, source="S")
    assert db.scalar(select(Village.population)) == 1200


def test_import_infrastructure_kind_validation(db):
    r = import_geojson(db, "infrastructure", fc(pt("Sch", 86.6, 26.1, kind="school"), pt("X", 86.6, 26.1, kind="spaceport")),
                       is_demo=False, source="I")
    assert r["imported"] == 1 and r["skipped"] == 1


def test_import_flood_polygon_confidence_range(db):
    r = import_geojson(db, "flood_polygons", fc(poly(86.6, 26.1, confidence=0.8), poly(86.6, 26.1, confidence=3)),
                       is_demo=False, source="F")
    assert r["imported"] == 1 and r["skipped"] == 1


def test_invalid_bowtie_polygon_is_repaired(db):
    bow = {"type": "Feature", "properties": {}, "geometry": {"type": "Polygon", "coordinates": [[[86.5, 26.0], [86.6, 26.1], [86.6, 26.0], [86.5, 26.1], [86.5, 26.0]]]}}
    r = import_geojson(db, "flood_polygons", fc(bow), is_demo=False, source="F2")
    assert r["imported"] == 1


# ---------- scoring ----------
def test_weights_validation():
    assert scoring.validate_weights(scoring.DEFAULT_WEIGHTS)
    for bad in ({**scoring.DEFAULT_WEIGHTS, "flood_impact": 0.9}, {"flood_impact": 1.0}, {**scoring.DEFAULT_WEIGHTS, "flood_impact": -0.1}):
        with pytest.raises(ValueError):
            scoring.validate_weights(bad)


def test_combine_is_weighted_sum_and_clamped():
    s, c = scoring.combine({"flood_impact": 1, "accessibility_risk": 0.5, "verified_incident_severity": 0, "infrastructure_vulnerability": 2},
                           scoring.DEFAULT_WEIGHTS)
    assert s == pytest.approx(0.35 + 0.125 + 0 + 0.15)
    assert c["infrastructure_vulnerability"] == pytest.approx(0.15)


def test_no_data_is_never_safe(db):
    import_geojson(db, "villages", fc(pt("Lonely", 86.6, 26.1)), is_demo=False, source="S")
    v = db.scalar(select(Village))
    r = scoring.compute(db, v.id)
    assert r["priority"] == "insufficient_data" and "NOT assessed as safe" in r["note"]


def test_demo_scoring_end_to_end(db):
    seed_geo.run()
    by = {v.name: v for v in db.scalars(select(Village))}
    a = scoring.compute(db, by["DEMO Village A"].id)
    d = scoring.compute(db, by["DEMO Village D"].id)
    f = {x["key"]: x["value"] for x in a["factors"]}
    assert f["flood_impact"] == 1.0 and f["infrastructure_vulnerability"] == 1.0
    assert f["accessibility_risk"] == pytest.approx(2 / 3, abs=0.01)
    assert a["priority"] == "high" and a["score"] > d["score"]
    assert {x["key"]: x["value"] for x in d["factors"]}["flood_impact"] == 0.0
    assert sum(x["contribution"] for x in a["factors"]) == pytest.approx(a["score"], abs=0.001)
    c = scoring.compute(db, by["DEMO Village C (with boundary)"].id)
    assert {x["key"]: x["value"] for x in c["factors"]}["flood_impact"] == 0.0  # boundary path


# ---------- API ----------
def test_map_endpoints_geojson_and_privacy(client, db):
    seed_geo.run()
    from sqlalchemy import update
    from app.models import Incident
    db.execute(update(Incident).values(contact_info="9999999999")); db.commit()
    for path, minimum in (("villages", 4), ("infrastructure", 4), ("flood-extent", 1), ("incidents", 4)):
        r = client.get(f"/api/map/{path}")
        assert r.status_code == 200 and r.json()["type"] == "FeatureCollection" and len(r.json()["features"]) >= minimum
        assert "9999999999" not in r.text and "contact" not in r.text
    assert all(f["properties"]["is_demo"] for f in client.get("/api/map/villages").json()["features"])
    kinds = {f["properties"]["kind"] for f in client.get("/api/map/infrastructure?kinds=school").json()["features"]}
    assert kinds == {"school"}


def test_map_filters_and_validation(client, db):
    seed_geo.run()
    inside = client.get("/api/map/villages?bbox=86.5,26.0,86.7,26.2").json()["features"]
    outside = client.get("/api/map/villages?bbox=80,10,81,11").json()["features"]
    assert len(inside) >= 3 and outside == []
    assert client.get("/api/map/villages?bbox=bad").status_code == 422
    assert client.get("/api/map/infrastructure?kinds=nonsense").status_code == 422


def test_rejected_incidents_not_on_map(client, db):
    seed_geo.run()
    from sqlalchemy import update
    from app.models import Incident
    n = len(client.get("/api/map/incidents").json()["features"])
    db.execute(update(Incident).where(Incident.title == "Culvert damaged").values(status="rejected")); db.commit()
    assert len(client.get("/api/map/incidents").json()["features"]) == n - 1


def test_village_list_detail_impact(client, db):
    seed_geo.run()
    lst = client.get("/api/villages?q=village a").json()
    assert lst["total"] == 1 and lst["items"][0]["lat"] is not None
    vid = lst["items"][0]["id"]
    d = client.get(f"/api/villages/{vid}").json()
    assert d["flood_status"] == "overlaps_observed_flood_extent"
    assert {f["kind"] for f in d["facilities"]} == {"school", "health"} and d["road_segments_nearby"] == 1
    assert len(d["incidents"]) == 2 and "contact" not in json.dumps(d)
    imp = client.get(f"/api/villages/{vid}/impact").json()
    assert imp["priority"] == "high" and "Not a validated" in imp["disclaimer"] or "validated" in imp["disclaimer"]
    assert client.get("/api/villages/00000000-0000-0000-0000-000000000000").status_code == 404


def test_no_observation_status_never_safe(client, db):
    import_geojson(db, "villages", fc(pt("Solo", 86.6, 26.1)), is_demo=False, source="S"); db.commit()
    vid = client.get("/api/villages").json()["items"][0]["id"]
    d = client.get(f"/api/villages/{vid}").json()
    assert d["flood_status"] == "no_observation_available" and "not evidence of safety" in d["flood_status_note"]


def test_recompute_requires_role_and_persists(client, db, make_user):
    seed_geo.run()
    assert client.post("/api/villages/recompute-scores").status_code == 401
    assert client.post("/api/villages/recompute-scores", headers=make_user("public")["headers"]).status_code == 403
    r = client.post("/api/villages/recompute-scores", headers=make_user("coordinator")["headers"])
    assert r.status_code == 200 and r.json()["villages_scored"] == 4
    items = {i["name"]: i for i in client.get("/api/villages").json()["items"]}
    assert items["DEMO Village A"]["priority"] == "high" and items["DEMO Village A"]["score"] > 0.6


def test_import_endpoint_rbac_and_limits(client, db, make_user):
    body = json.dumps(fc(pt("Z", 86.6, 26.1))).encode()
    files = lambda: {"file": ("v.geojson", body, "application/geo+json")}  # noqa: E731
    data = {"kind": "villages", "source": "API test", "is_demo": "true"}
    assert client.post("/api/admin/import/geojson", files=files(), data=data).status_code == 401
    assert client.post("/api/admin/import/geojson", files=files(), data=data, headers=make_user("coordinator")["headers"]).status_code == 403
    admin = make_user("admin")
    ok = client.post("/api/admin/import/geojson", files=files(), data=data, headers=admin["headers"])
    assert ok.status_code == 200 and ok.json()["imported"] == 1
    bad_ext = client.post("/api/admin/import/geojson", files={"file": ("v.txt", body, "text/plain")}, data=data, headers=admin["headers"])
    assert bad_ext.status_code == 422
    bad_json = client.post("/api/admin/import/geojson", files={"file": ("v.geojson", b"{nope", "application/json")}, data=data, headers=admin["headers"])
    assert bad_json.status_code == 422
    bad_kind = client.post("/api/admin/import/geojson", files=files(), data={**data, "kind": "bogus"}, headers=admin["headers"])
    assert bad_kind.status_code == 422
    logs = client.get("/api/admin/audit-logs", headers=admin["headers"]).json()["items"]
    assert any(l["action"] == "geo.import" for l in logs)


def test_scoring_weights_endpoints(client, db, make_user):
    admin, coord = make_user("admin"), make_user("coordinator")
    assert client.get("/api/admin/settings/scoring-weights", headers=coord["headers"]).status_code == 403
    cur = client.get("/api/admin/settings/scoring-weights", headers=admin["headers"]).json()
    assert cur["weights"] == scoring.DEFAULT_WEIGHTS
    new = {"flood_impact": 0.5, "accessibility_risk": 0.2, "verified_incident_severity": 0.2, "infrastructure_vulnerability": 0.1}
    assert client.put("/api/admin/settings/scoring-weights", json={"weights": new}, headers=admin["headers"]).status_code == 200
    assert client.get("/api/admin/settings/scoring-weights", headers=admin["headers"]).json()["weights"] == new
    assert client.put("/api/admin/settings/scoring-weights", json={"weights": {**new, "flood_impact": 0.9}}, headers=admin["headers"]).status_code == 422


def test_blocks_import_and_village_block_link(db):
    seed.run()
    r = import_geojson(db, "blocks", fc(poly(86.5, 26.0, 0.2, name="Supaul")), is_demo=False, source="B")
    assert r["imported"] == 1
    import_geojson(db, "villages", fc(pt("Linked", 86.6, 26.1, block="supaul")), is_demo=False, source="V")
    assert db.scalar(select(Village.block_id)) == db.scalar(select(Block.id).where(Block.name == "Supaul"))
