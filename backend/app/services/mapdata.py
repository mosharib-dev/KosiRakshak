"""GeoJSON FeatureCollection builders for the map. Coordinates are rounded to 5 decimals (~1 m)
to keep payloads small on slow connections. Private fields (contact info) are never selected."""
import json

from sqlalchemy import text
from sqlalchemy.orm import Session

MAX_FEATURES = 5000


def _fc(rows, props) -> dict:
    return {"type": "FeatureCollection",
            "features": [{"type": "Feature", "geometry": json.loads(r.g), "properties": props(r)} for r in rows]}


def _bbox(expr: str, bbox):
    if not bbox:
        return "", {}
    w, s, e, n = bbox
    return f" and ST_Intersects({expr}, ST_MakeEnvelope(:w,:s,:e,:n,4326))", {"w": w, "s": s, "e": e, "n": n}


def villages(db: Session, bbox=None, limit: int = MAX_FEATURES) -> dict:
    clause, bp = _bbox("coalesce(v.boundary, v.location)", bbox)
    rows = db.execute(text(
        "select v.id::text id, v.name, b.name block, v.is_demo, v.source, v.population, v.population_source, "
        "ST_AsGeoJSON(coalesce(v.boundary, v.location), 5) g, s.score, s.factors->>'priority' priority "
        "from villages v left join blocks b on b.id = v.block_id "
        "left join lateral (select score, factors from village_impact_scores where village_id = v.id "
        "order by computed_at desc limit 1) s on true "
        f"where coalesce(v.boundary, v.location) is not null {clause} limit :lim"), {**bp, "lim": limit}).all()
    return _fc(rows, lambda r: {"layer": "village", "id": r.id, "name": r.name, "block": r.block,
                                "is_demo": r.is_demo, "source": r.source, "population": r.population,
                                "population_source": r.population_source, "score": r.score, "priority": r.priority})


def infrastructure(db: Session, kinds=None, bbox=None, limit: int = MAX_FEATURES) -> dict:
    clause, bp = _bbox("coalesce(i.geom, i.location)", bbox)
    kc = " and i.kind = any(:kinds)" if kinds else ""
    params = {**bp, "lim": limit, **({"kinds": list(kinds)} if kinds else {})}
    rows = db.execute(text(
        "select i.id::text id, i.name, i.kind, i.is_demo, i.source, "
        "ST_AsGeoJSON(coalesce(i.geom, i.location), 5) g, "
        "exists(select 1 from flood_polygons f where ST_Intersects(f.geom, coalesce(i.geom, i.location))) in_flood "
        f"from infrastructure i where coalesce(i.geom, i.location) is not null{kc} {clause} limit :lim"), params).all()
    return _fc(rows, lambda r: {"layer": "infrastructure", "id": r.id, "name": r.name, "kind": r.kind,
                                "is_demo": r.is_demo, "source": r.source, "in_observed_flood_extent": r.in_flood})


def flood_extent(db: Session, bbox=None, limit: int = 2000) -> dict:
    clause, bp = _bbox("f.geom", bbox)
    rows = db.execute(text(
        "select f.id::text id, f.observed_at, f.source, f.confidence, f.is_demo, f.analysis_id::text analysis_id, "
        "ST_AsGeoJSON(ST_SimplifyPreserveTopology(f.geom, 0.0001), 5) g "
        f"from flood_polygons f where true {clause} limit :lim"), {**bp, "lim": limit}).all()
    return _fc(rows, lambda r: {"layer": "flood", "id": r.id, "observed_at": r.observed_at.isoformat() if r.observed_at else None,
                                "source": r.source, "confidence": r.confidence, "is_demo": r.is_demo,
                                "analysis_id": r.analysis_id,
                                "kind": "demo sample polygon" if r.is_demo else "observation"})


def incidents(db: Session, bbox=None, limit: int = MAX_FEATURES) -> dict:
    clause, bp = _bbox("i.location", bbox)
    rows = db.execute(text(
        "select i.id::text id, i.reference, i.title, i.category, i.status, i.severity, i.is_demo, i.incident_date, "
        "b.name block, ST_AsGeoJSON(i.location, 5) g from incidents i left join blocks b on b.id = i.block_id "
        f"where i.location is not null and i.status <> 'rejected' {clause} order by i.created_at desc limit :lim"),
        {**bp, "lim": limit}).all()
    return _fc(rows, lambda r: {
        "layer": "incident", "id": r.id, "reference": r.reference, "title": r.title, "category": r.category,
        "status": r.status, "severity": r.severity, "is_demo": r.is_demo, "block": r.block,
        "incident_date": r.incident_date.isoformat() if r.incident_date else None,
        "verification": "verified" if r.status in ("verified", "resolved") else "unverified community report"})
