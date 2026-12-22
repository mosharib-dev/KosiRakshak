"""Transparent, configurable village PRIORITY score. Preliminary prioritisation only: it is NOT a
validated disaster-risk prediction. Missing data never yields a 'safe' label."""
from sqlalchemy import select, text
from sqlalchemy.orm import Session

from app.models.settings import AppSetting

DEFAULT_WEIGHTS = {"flood_impact": 0.35, "accessibility_risk": 0.25,
                   "verified_incident_severity": 0.25, "infrastructure_vulnerability": 0.15}
FACTOR_LABELS = {
    "flood_impact": "Observed flood coverage",
    "accessibility_risk": "Reported road/bridge access problems",
    "verified_incident_severity": "Verified incident severity",
    "infrastructure_vulnerability": "Critical infrastructure in flood extent",
}
SEV_W = {"high": 1.0, "medium": 0.6, "low": 0.3}
CRITICAL = ("school", "health", "shelter")
DISCLAIMER = ("Preliminary prioritisation score for deciding where to assess first. Not a validated risk "
              "prediction. A low score or missing data does not mean a village is safe.")


def validate_weights(w: dict) -> dict:
    if set(w) != set(DEFAULT_WEIGHTS):
        raise ValueError(f"weights must have exactly these keys: {sorted(DEFAULT_WEIGHTS)}")
    out = {}
    for k, v in w.items():
        if isinstance(v, bool) or not isinstance(v, (int, float)) or not 0 <= v <= 1:
            raise ValueError(f"weight '{k}' must be a number between 0 and 1")
        out[k] = float(v)
    if abs(sum(out.values()) - 1.0) > 0.001:
        raise ValueError(f"weights must sum to 1.0 (currently {sum(out.values()):.3f})")
    return out


def get_weights(db: Session) -> dict:
    row = db.get(AppSetting, "scoring_weights")
    return validate_weights(row.value) if row else dict(DEFAULT_WEIGHTS)


def combine(factors: dict, weights: dict) -> tuple[float, dict]:
    contrib = {k: round(weights[k] * min(1.0, max(0.0, factors[k])), 4) for k in weights}
    return round(sum(contrib.values()), 4), contrib


def band(score: float) -> str:
    return "high" if score >= 0.66 else "medium" if score >= 0.33 else "low"


_VG = "coalesce(v.boundary, v.location)"


def compute(db: Session, village_id, weights: dict | None = None, radius_m: int = 3000) -> dict:
    weights = weights or get_weights(db)
    p = {"vid": village_id, "r": radius_m}
    has_flood = bool(db.execute(text("select exists(select 1 from flood_polygons)")).scalar())

    if db.execute(text("select boundary is not null from villages where id=:vid"), p).scalar():
        flood = db.execute(text(
            "select coalesce(ST_Area(ST_Intersection(v.boundary, u.g)::geography) / "
            "nullif(ST_Area(v.boundary::geography),0), 0) from villages v, "
            "(select ST_Union(geom) g from flood_polygons) u where v.id=:vid"), p).scalar() or 0.0
        flood_mode = "share of village boundary overlapping observed flood extent"
    else:
        hit = db.execute(text(
            f"select exists(select 1 from flood_polygons f, villages v where v.id=:vid and ST_Intersects(f.geom, v.location))"), p).scalar()
        flood = 1.0 if hit else 0.0
        flood_mode = "village point inside observed flood extent (no boundary available)"

    inc = db.execute(text(
        f"select i.category, i.status, i.severity from incidents i, villages v where v.id=:vid "
        f"and i.status <> 'rejected' and (i.village_id = v.id or (i.village_id is null and i.location is not null "
        f"and ST_DWithin(i.location::geography, {_VG}::geography, 1500)))"), p).all()
    access_n = sum(1 for c, _, _ in inc if c in ("road_blocked", "bridge_damaged"))
    ver_sum = sum(SEV_W.get(s or "", 0.3) for _, st, s in inc if st == "verified")
    verified_n = sum(1 for _, st, _ in inc if st == "verified")

    infra = db.execute(text(
        f"select i.kind, exists(select 1 from flood_polygons f where ST_Intersects(f.geom, {'coalesce(i.geom,i.location)'})) "
        f"from infrastructure i, villages v where v.id=:vid and i.kind = any(:crit) "
        f"and ST_DWithin(coalesce(i.geom,i.location)::geography, {_VG}::geography, :r)"),
        {**p, "crit": list(CRITICAL)}).all()
    crit_n, crit_flooded = len(infra), sum(1 for _, fl in infra if fl)

    factors = {
        "flood_impact": float(flood),
        "accessibility_risk": min(1.0, access_n / 3),
        "verified_incident_severity": min(1.0, ver_sum / 3),
        "infrastructure_vulnerability": (crit_flooded / crit_n) if crit_n else 0.0,
    }
    score, contrib = combine(factors, weights)
    insufficient = (not has_flood) and len(inc) == 0
    return {
        "score": score, "priority": "insufficient_data" if insufficient else band(score),
        "factors": [{"key": k, "label": FACTOR_LABELS[k], "value": round(factors[k], 4), "weight": weights[k],
                     "contribution": contrib[k]} for k in weights],
        "details": {"flood_method": flood_mode, "flood_observations_loaded": has_flood,
                    "linked_incidents": len(inc), "verified_incidents": verified_n,
                    "access_incidents": access_n, "critical_facilities_in_radius": crit_n,
                    "critical_facilities_flooded": crit_flooded, "radius_m": radius_m},
        "weights": weights,
        "note": ("No flood observations and no reports are available for this village. It is NOT assessed as safe; "
                 "it needs a field check." if insufficient else DISCLAIMER),
        "disclaimer": DISCLAIMER,
    }
