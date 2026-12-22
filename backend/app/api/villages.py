import uuid

from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy import text
from sqlalchemy.orm import Session

from app.api.deps import require_roles
from app.core.constants import ROLE_ADMIN, ROLE_COORDINATOR
from app.database.session import get_db
from app.models import Village, VillageImpactScore
from app.models.user import User
from app.services import scoring
from app.services.audit import log_action
from datetime import datetime, timezone

router = APIRouter(prefix="/api/villages", tags=["villages"])


@router.get("")
def list_villages(page: int = Query(1, ge=1), page_size: int = Query(25, ge=1, le=100),
                  q: str | None = Query(None, max_length=100), block_id: uuid.UUID | None = None,
                  db: Session = Depends(get_db)):
    p = {"pat": f"%{q.strip()}%" if q and q.strip() else None, "block": str(block_id) if block_id else None,
         "lim": page_size, "off": (page - 1) * page_size}
    where = "(cast(:pat as text) is null or v.name ilike :pat) and (cast(:block as uuid) is null or v.block_id = cast(:block as uuid))"
    total = db.execute(text(f"select count(*) from villages v where {where}"), p).scalar()
    rows = db.execute(text(
        "select v.id::text id, v.name, b.name block, v.is_demo, v.source, v.boundary is not null has_boundary, "
        "ST_Y(pt.g) lat, ST_X(pt.g) lon, s.score, s.factors->>'priority' priority "
        "from villages v left join blocks b on b.id = v.block_id "
        "cross join lateral (select coalesce(v.location, ST_PointOnSurface(v.boundary)) g) pt "
        "left join lateral (select score, factors from village_impact_scores where village_id = v.id "
        "order by computed_at desc limit 1) s on true "
        f"where {where} order by v.name offset :off limit :lim"), p).mappings().all()
    return {"items": [dict(r) for r in rows], "total": total, "page": page, "page_size": page_size}


def _get(db: Session, vid: uuid.UUID) -> Village:
    v = db.get(Village, vid)
    if v is None:
        raise HTTPException(404, "Village not found")
    return v


@router.get("/{village_id}")
def village_detail(village_id: uuid.UUID, radius_m: int = Query(3000, ge=100, le=20000), db: Session = Depends(get_db)):
    v = _get(db, village_id)
    p = {"vid": village_id, "r": radius_m}
    head = db.execute(text(
        "select v.name, b.name block, d.name district, v.is_demo, v.source, v.population, v.population_source, "
        "v.boundary is not null has_boundary, ST_Y(pt.g) lat, ST_X(pt.g) lon, "
        "ST_AsGeoJSON(coalesce(v.boundary, v.location), 5) geometry, "
        "exists(select 1 from flood_polygons f where ST_Intersects(f.geom, coalesce(v.boundary, v.location))) flood_overlap, "
        "exists(select 1 from flood_polygons) any_flood "
        "from villages v left join blocks b on b.id = v.block_id left join districts d on d.id = b.district_id "
        "cross join lateral (select coalesce(v.location, ST_PointOnSurface(v.boundary)) g) pt where v.id = :vid"), p).mappings().one()
    nearby = db.execute(text(
        "select i.id::text id, i.name, i.kind, i.is_demo, "
        "ST_Distance(coalesce(i.geom,i.location)::geography, coalesce(v.boundary,v.location)::geography) dist_m, "
        "exists(select 1 from flood_polygons f where ST_Intersects(f.geom, coalesce(i.geom,i.location))) in_flood "
        "from infrastructure i, villages v where v.id = :vid "
        "and ST_DWithin(coalesce(i.geom,i.location)::geography, coalesce(v.boundary,v.location)::geography, :r) "
        "order by dist_m"), p).mappings().all()
    incidents = db.execute(text(
        "select i.id::text id, i.reference, i.title, i.category, i.status, i.severity, i.is_demo, i.incident_date "
        "from incidents i, villages v where v.id = :vid and i.status <> 'rejected' and (i.village_id = v.id or "
        "(i.village_id is null and i.location is not null and ST_DWithin(i.location::geography, "
        "coalesce(v.boundary, v.location)::geography, 1500))) order by i.created_at desc limit 50"), p).mappings().all()
    if head["flood_overlap"]:
        flood_status = "overlaps_observed_flood_extent"
    elif head["any_flood"]:
        flood_status = "no_overlap_with_loaded_observations"
    else:
        flood_status = "no_observation_available"
    facilities = [dict(n) for n in nearby if n["kind"] != "road"]
    roads = [n for n in nearby if n["kind"] == "road"]
    return {
        "id": str(v.id), **{k: head[k] for k in ("name", "block", "district", "is_demo", "source", "population",
                                                  "population_source", "has_boundary", "lat", "lon")},
        "geometry": __import__("json").loads(head["geometry"]),
        "flood_status": flood_status,
        "flood_status_note": "No observation is not evidence of safety." if flood_status != "overlaps_observed_flood_extent" else
        "Overlaps a loaded flood polygon; check its source and date on the map.",
        "radius_m": radius_m,
        "facilities": facilities[:60],
        "road_segments_nearby": len(roads),
        "nearest_road_m": round(roads[0]["dist_m"]) if roads else None,
        "incidents": [dict(i) for i in incidents],
    }


@router.get("/{village_id}/impact")
def village_impact(village_id: uuid.UUID, db: Session = Depends(get_db)):
    _get(db, village_id)
    return scoring.compute(db, village_id)


@router.post("/recompute-scores")
def recompute_scores(user: User = Depends(require_roles(ROLE_COORDINATOR, ROLE_ADMIN)), db: Session = Depends(get_db)):
    weights = scoring.get_weights(db)
    now = datetime.now(timezone.utc)
    ids = [r[0] for r in db.execute(text("select id from villages")).all()]
    for vid in ids:
        r = scoring.compute(db, vid, weights)
        db.add(VillageImpactScore(village_id=vid, score=r["score"], weights=weights, computed_at=now,
                                  factors={"priority": r["priority"], "factors": r["factors"], "details": r["details"]}))
    log_action(db, user.id, "scores.recompute", "village", None, {"villages": len(ids), "weights": weights})
    db.commit()
    return {"villages_scored": len(ids), "weights": weights, "computed_at": now.isoformat()}
