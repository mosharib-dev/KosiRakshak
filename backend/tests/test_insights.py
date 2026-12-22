from shapely.geometry import LineString, Point

from app.services.insights import _links, _near, _reach


def test_blocked_road_cuts_connection():
    road = [LineString([(86.60, 26.10), (86.61, 26.10), (86.62, 26.10)])]
    end = (86.62, 26.10)
    assert end in _reach(_links(road, lambda s: False), [(86.60, 26.10)])
    flooded = _links(road, lambda s: s.intersects(Point(86.615, 26.10).buffer(0.001)))
    assert end not in _reach(flooded, [(86.60, 26.10)])
    assert _near(flooded, Point(87.5, 26.1)) is None


def test_insights_requires_staff(client, make_user):
    assert client.get("/api/relief/insights").status_code == 401
    res = client.get("/api/relief/insights", headers=make_user("coordinator")["headers"])
    assert res.status_code == 200 and res.json()["silent_villages"] == []
