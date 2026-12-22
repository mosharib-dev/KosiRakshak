from app.geospatial import osm


def test_queries_cover_all_datasets():
    q = osm.build_queries(osm.DEFAULT_BBOX)
    assert set(q) == {"facilities", "roads", "places"} and "[out:json]" in q["roads"]


def test_conversion_from_overpass_payloads():
    fac = osm.to_geojson("facilities", {"elements": [
        {"type": "node", "id": 1, "lat": 26.1, "lon": 86.6, "tags": {"amenity": "school", "name": "S"}},
        {"type": "way", "id": 2, "center": {"lat": 26.2, "lon": 86.7}, "tags": {"amenity": "clinic"}},
        {"type": "node", "id": 3, "lat": 26.1, "lon": 86.6, "tags": {"amenity": "bar"}}]})
    assert [f["properties"]["kind"] for f in fac["features"]] == ["school", "health"]
    roads = osm.to_geojson("roads", {"elements": [{"type": "way", "id": 9, "tags": {"highway": "primary", "ref": "NH57"},
                                                    "geometry": [{"lat": 26.1, "lon": 86.6}, {"lat": 26.2, "lon": 86.7}]},
                                                   {"type": "way", "id": 10, "tags": {"highway": "primary"}, "geometry": [{"lat": 26.1, "lon": 86.6}]}]})
    assert len(roads["features"]) == 1 and roads["features"][0]["geometry"]["coordinates"][0] == [86.6, 26.1]
    places = osm.to_geojson("places", {"elements": [{"type": "node", "id": 5, "lat": 26.1, "lon": 86.6, "tags": {"place": "village", "name": "X"}},
                                                      {"type": "node", "id": 6, "lat": 26.1, "lon": 86.6, "tags": {"place": "village"}}]})
    assert len(places["features"]) == 1


def test_osm_output_passes_importer(db):
    from sqlalchemy import select
    from app.models import Infrastructure
    from app.services.geojson_import import import_geojson
    fc = osm.to_geojson("facilities", {"elements": [{"type": "node", "id": 1, "lat": 26.1, "lon": 86.6, "tags": {"amenity": "school"}}]})
    assert import_geojson(db, "infrastructure", fc, is_demo=False, source=osm.SOURCES["facilities"])["imported"] == 1
    assert db.scalar(select(Infrastructure.kind)) == "school"
