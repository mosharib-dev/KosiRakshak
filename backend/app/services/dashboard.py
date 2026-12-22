from sqlalchemy import func, select, text
from sqlalchemy.orm import Session

from app.core.config import settings
from app.models.geo import Block, Village
from app.core.constants import PUBLIC_INCIDENT_STATUSES
from app.models.ops import FloodAnalysis, FloodPolygon, Incident, Infrastructure, ReliefRequest


def _count(db: Session, model, *where) -> int:
    return db.scalar(select(func.count()).select_from(model).where(*where)) or 0


def _group(db: Session, col, *where) -> dict:
    rows = db.execute(select(col, func.count()).where(*where).group_by(col)).all()
    return {(k if k is not None else "unassessed"): n for k, n in rows}


def data_status(db: Session) -> str:
    total = sum(_count(db, m) for m in (Village, Incident, FloodPolygon, Infrastructure))
    if total == 0:
        return "DATA_UNAVAILABLE"
    has_demo = any(_count(db, m, m.is_demo.is_(True)) > 0 for m in (Village, Incident, FloodPolygon, Infrastructure))
    if has_demo:
        return "DEMO"
    return settings.data_mode if settings.data_mode in ("LIVE", "HISTORICAL") else "DATA_UNAVAILABLE"


def summary(db: Session) -> dict:
    villages_flood = db.execute(text(
        "select count(distinct v.id) from villages v join flood_polygons f "
        "on ST_Intersects(f.geom, coalesce(v.boundary, v.location))")).scalar() or 0
    infra_flood = db.execute(text(
        "select count(distinct i.id) from infrastructure i join flood_polygons f "
        "on ST_Intersects(f.geom, coalesce(i.geom, i.location))")).scalar() or 0
    by_block = db.execute(
        select(Block.name, func.count(Incident.id)).select_from(Block)
        .outerjoin(Incident, Incident.block_id == Block.id).group_by(Block.name).order_by(Block.name)).all()
    analyses = db.scalars(select(FloodAnalysis).order_by(FloodAnalysis.created_at.desc()).limit(5)).all()
    return {
        "data_status": data_status(db),
        "metrics": {
            "total_villages": _count(db, Village),
            "villages_with_flood_observations": villages_flood,
            "reported_incidents": _count(db, Incident),
            "verified_incidents": _count(db, Incident, Incident.status == "verified"),
            "potentially_affected_infrastructure": infra_flood,
            "open_relief_requests": _count(db, ReliefRequest, ReliefRequest.status.in_(["open", "in_progress"])),
        },
        "severity_distribution": _group(db, Incident.severity),
        "category_distribution": _group(db, Incident.category),
        "status_distribution": _group(db, Incident.status),
        "block_summary": [{"block": b, "incidents": n} for b, n in by_block],
        "recent_analyses": [{
            "id": str(a.id), "status": a.status, "mode": a.mode, "model_version": a.model_version,
            "flooded_area_km2": a.flooded_area_km2, "created_at": a.created_at.isoformat(),
            "is_demo": a.is_demo, "message": a.message} for a in analyses],
        "notes": [
            "Counts come from the application database; nothing here is an official flood warning.",
            "AI classifications and model outputs are suggestions/estimates until verified by a human.",
        ],
    }


def recent_incidents(db: Session, limit: int = 10, include_unverified: bool = False) -> list[dict]:
    """Public callers see only verified/resolved reports. Unverified reports are staff-only here."""
    q = select(Incident, Block.name).outerjoin(Block, Incident.block_id == Block.id)
    if not include_unverified:
        q = q.where(Incident.status.in_(PUBLIC_INCIDENT_STATUSES))
    rows = db.execute(q.order_by(Incident.created_at.desc()).limit(limit)).all()
    # contact_info and reporter identity are deliberately excluded from this public payload.
    return [{
        "id": str(i.id), "reference": i.reference, "title": i.title, "category": i.category,
        "status": i.status, "severity": i.severity, "block": b,
        "incident_date": i.incident_date.isoformat() if i.incident_date else None,
        "created_at": i.created_at.isoformat(), "is_demo": i.is_demo} for i, b in rows]
