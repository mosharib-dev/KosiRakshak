"""Leads for human checking: silent villages, possibly cut-off villages, report checks."""
import json
from collections import defaultdict, deque
from datetime import datetime, timedelta, timezone

from shapely.geometry import LineString, Point, shape
from shapely.ops import unary_union
from shapely.prepared import prep
from sklearn.feature_extraction.text import TfidfVectorizer
from sklearn.metrics.pairwise import cosine_similarity
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.models import FloodPolygon, Incident, Infrastructure, Village

KM = 1 / 111  # rough degrees per km; fine for short screening distances


def _geo(db, model, column, demo):
    rows = db.execute(select(model, func.ST_AsGeoJSON(column)).where(model.is_demo == demo)).all()
    return [(m, shape(json.loads(g))) for m, g in rows if g]


def _links(lines, blocked):
    graph = defaultdict(set)
    for line in lines:
        for part in getattr(line, "geoms", [line]):
            pts = [(round(x, 5), round(y, 5)) for x, y in part.coords]
            for a, b in zip(pts, pts[1:]):
                if a != b and not blocked(LineString([a, b])):
                    graph[a].add(b)
                    graph[b].add(a)
    return graph


def _near(graph, p, limit=KM):
    best = min(graph, key=lambda n: p.distance(Point(n)), default=None)
    return best if best and p.distance(Point(best)) <= limit else None


def _reach(graph, starts):
    seen, todo = set(starts), deque(starts)
    while todo:
        for n in graph[todo.popleft()]:
            if n not in seen:
                seen.add(n)
                todo.append(n)
    return seen


def insights(db: Session, demo: bool) -> dict:
    flood = prep(unary_union([g for _, g in _geo(db, FloodPolygon, FloodPolygon.geom, demo)]))
    has_flood = bool(_geo(db, FloodPolygon, FloodPolygon.geom, demo))
    villages = _geo(db, Village, func.coalesce(Village.boundary, Village.location), demo)
    incidents = db.execute(select(Incident, func.ST_AsGeoJSON(Incident.location))
                           .where(Incident.is_demo == demo, Incident.status != "rejected")
                           .order_by(Incident.created_at.desc()).limit(300)).all()
    points = {i.id: shape(json.loads(g)) for i, g in incidents if g}
    since = datetime.now(timezone.utc) - timedelta(days=7)
    recent = [i for i, _ in incidents if i.created_at >= since]

    silent = [v.name for v, g in villages if has_flood and flood.intersects(g) and not any(
        i.village_id == v.id or (i.id in points and g.distance(points[i.id]) <= 2 * KM) for i in recent)]

    infra = _geo(db, Infrastructure, func.coalesce(Infrastructure.geom, Infrastructure.location), demo)
    roads = [g for m, g in infra if m.kind == "road"]
    safe_places = [g.centroid for m, g in infra if m.kind in ("health", "shelter")]
    reports = [points[i.id] for i, _ in incidents
               if i.id in points and i.category == "road_blocked" and i.status == "verified"]
    normal = _links(roads, lambda s: False)
    now = _links(roads, lambda s: (has_flood and flood.intersects(s)) or any(s.distance(p) <= 0.1 * KM for p in reports))

    def connected(graph):
        return _reach(graph, [n for n in (_near(graph, p) for p in safe_places) if n])

    before, after = connected(normal), connected(now)
    cut_off = []
    for v, g in villages:
        start = _near(normal, g.centroid)
        if start in before:
            still = _near(now, g.centroid)
            if still not in after:
                cut_off.append(v.name)

    checks = []
    if recent:
        texts = [f"{i.title} {i.description}" for i in recent]
        # Character n-grams work for both Hindi and English.
        sim = cosine_similarity(TfidfVectorizer(analyzer="char_wb", ngram_range=(3, 5)).fit_transform(texts))
        for a, i in enumerate(recent):
            similar = [j.reference for b, j in enumerate(recent)
                       if a != b and sim[a, b] >= 0.35 and i.category == j.category
                       and i.id in points and j.id in points and points[i.id].distance(points[j.id]) <= KM]
            inside = flood.intersects(points[i.id]) if has_flood and i.id in points else None
            if similar or inside is not None:
                checks.append({"reference": i.reference, "title": i.title, "possible_duplicates": similar,
                               "inside_mapped_flood": inside})
    return {"silent_villages": sorted(silent), "cut_off_villages": sorted(cut_off), "report_checks": checks,
            "has_flood_data": has_flood, "has_road_data": bool(roads and safe_places)}
