"""Validated GeoJSON import for villages, infrastructure, flood polygons, districts and blocks.

Rules: WGS84 only (RFC 7946), geometries must fall inside a generous Bihar bounding box, invalid
geometries are repaired or rejected, and re-importing with the same `source` label REPLACES the
earlier rows from that source (idempotent). Nothing is invented: rows without a name are skipped.
"""
from datetime import datetime

from geoalchemy2.shape import from_shape
from shapely.geometry import MultiPolygon, Polygon, shape
from shapely.validation import make_valid
from sqlalchemy import delete, select, update
from sqlalchemy.orm import Session

from app.core.constants import INFRA_KINDS
from app.models import (Block, District, FloodPolygon, Incident, Infrastructure, ReliefRequest, Village,
                        VillageImpactScore)

BIHAR_BOUNDS = (83.0, 24.0, 89.0, 28.0)  # minx, miny, maxx, maxy; deliberately generous
MAX_FEATURES = 20000
KINDS = ("villages", "infrastructure", "flood_polygons", "districts", "blocks")


class GeoImportError(Exception):
    pass


def _name(props: dict) -> str | None:
    for k in ("name", "NAME", "Name", "name:en", "village", "VILLAGE", "block", "district"):
        v = props.get(k)
        if isinstance(v, str) and v.strip():
            return v.strip()[:150]
    return None


def _polygons(g) -> list[Polygon]:
    if g.geom_type == "Polygon":
        return [g]
    if g.geom_type == "MultiPolygon":
        return list(g.geoms)
    if hasattr(g, "geoms"):
        out: list[Polygon] = []
        for part in g.geoms:
            out.extend(_polygons(part))
        return out
    return []


def _geom(feature: dict):
    raw = feature.get("geometry")
    if not raw:
        raise ValueError("missing geometry")
    try:
        g = shape(raw)
    except Exception as e:  # shapely raises various errors for malformed input
        raise ValueError(f"unreadable geometry: {e}")
    if g.is_empty:
        raise ValueError("empty geometry")
    minx, miny, maxx, maxy = g.bounds
    bx0, by0, bx1, by1 = BIHAR_BOUNDS
    if minx < bx0 or maxx > bx1 or miny < by0 or maxy > by1:
        raise ValueError("coordinates outside Bihar bounds (are they lon/lat in WGS84?)")
    if not g.is_valid:
        g = make_valid(g)
    return g


def _multipoly(g) -> MultiPolygon:
    polys = [p for p in _polygons(g) if not p.is_empty]
    if not polys:
        raise ValueError("polygon geometry required")
    return MultiPolygon(polys)


def _parse_dt(v):
    if not v:
        return None
    try:
        return datetime.fromisoformat(str(v).replace("Z", "+00:00"))
    except ValueError:
        raise ValueError(f"unparseable date: {v!r}")


def _clear_source(db: Session, kind: str, source: str) -> int:
    if kind == "villages":
        ids = select(Village.id).where(Village.source == source)
        db.execute(update(Incident).where(Incident.village_id.in_(ids)).values(village_id=None))
        db.execute(update(ReliefRequest).where(ReliefRequest.village_id.in_(ids)).values(village_id=None))
        db.execute(delete(VillageImpactScore).where(VillageImpactScore.village_id.in_(ids)))
        return db.execute(delete(Village).where(Village.source == source)).rowcount
    model = {"infrastructure": Infrastructure, "flood_polygons": FloodPolygon}.get(kind)
    if model is None:
        return 0
    return db.execute(delete(model).where(model.source == source)).rowcount


def import_geojson(db: Session, kind: str, data: dict, *, is_demo: bool, source: str,
                   infra_kind: str | None = None, district_name: str = "Supaul") -> dict:
    if kind not in KINDS:
        raise GeoImportError(f"kind must be one of {KINDS}")
    source = (source or "").strip()
    if not source or len(source) > 255:
        raise GeoImportError("A data source label (1-255 chars) is required for provenance")
    if not isinstance(data, dict) or data.get("type") != "FeatureCollection" or not isinstance(data.get("features"), list):
        raise GeoImportError("Expected a GeoJSON FeatureCollection")
    crs = data.get("crs")
    if crs:
        nm = str((crs.get("properties") or {}).get("name", ""))
        if "CRS84" not in nm and "4326" not in nm:
            raise GeoImportError("Only WGS84 (EPSG:4326) GeoJSON is supported; reproject first")
    feats = data["features"]
    if len(feats) > MAX_FEATURES:
        raise GeoImportError(f"Too many features (max {MAX_FEATURES})")
    if infra_kind and infra_kind not in INFRA_KINDS:
        raise GeoImportError(f"infra_kind must be one of {INFRA_KINDS}")

    res = {"kind": kind, "imported": 0, "skipped": 0, "replaced": _clear_source(db, kind, source),
           "population_ignored_no_source": 0, "errors": []}
    district = db.scalar(select(District).where(District.name == district_name)) if kind in ("villages", "blocks") else None
    blocks = {}
    if district is not None:
        blocks = {b.name.lower(): b for b in db.scalars(select(Block).where(Block.district_id == district.id))}

    for idx, f in enumerate(feats):
        try:
            if not isinstance(f, dict) or f.get("type") != "Feature":
                raise ValueError("not a Feature")
            props = f.get("properties") or {}
            g = _geom(f)
            if kind == "villages":
                name = _name(props) or (_ for _ in ()).throw(ValueError("missing name"))
                if g.geom_type == "Point":
                    loc, boundary = g, None
                elif _polygons(g):
                    boundary = _multipoly(g)
                    loc = boundary.representative_point()
                else:
                    raise ValueError("villages must be Point or Polygon")
                bname = props.get("block") or props.get("BLOCK")
                block = blocks.get(str(bname).lower()) if bname else None
                pop = props.get("population")
                psrc = props.get("population_source")
                if pop is not None and not psrc:
                    res["population_ignored_no_source"] += 1
                    pop = None
                db.add(Village(name=name, block_id=block.id if block else None,
                               location=from_shape(loc, srid=4326),
                               boundary=from_shape(boundary, srid=4326) if boundary else None,
                               population=int(pop) if pop is not None else None,
                               population_source=str(psrc)[:255] if pop is not None else None,
                               is_demo=is_demo, source=source))
            elif kind == "infrastructure":
                k = props.get("kind") or infra_kind
                if k not in INFRA_KINDS:
                    raise ValueError(f"missing/invalid kind (one of {INFRA_KINDS})")
                db.add(Infrastructure(name=_name(props), kind=k, geom=from_shape(g, srid=4326),
                                      location=from_shape(g, srid=4326) if g.geom_type == "Point" else None,
                                      source=source, is_demo=is_demo))
            elif kind == "flood_polygons":
                conf = props.get("confidence")
                if conf is not None and not (0 <= float(conf) <= 1):
                    raise ValueError("confidence must be between 0 and 1")
                db.add(FloodPolygon(geom=from_shape(_multipoly(g), srid=4326),
                                    observed_at=_parse_dt(props.get("observed_at")),
                                    confidence=float(conf) if conf is not None else None,
                                    source=source, is_demo=is_demo))
            elif kind == "districts":
                name = _name(props) or (_ for _ in ()).throw(ValueError("missing name"))
                d = db.scalar(select(District).where(District.name == name)) or District(name=name)
                d.geom, d.is_demo, d.source = from_shape(_multipoly(g), srid=4326), is_demo, source
                db.add(d)
            elif kind == "blocks":
                name = _name(props) or (_ for _ in ()).throw(ValueError("missing name"))
                if district is None:
                    raise ValueError(f"district '{district_name}' not found; seed it first")
                b = blocks.get(name.lower()) or Block(name=name, district_id=district.id)
                b.geom, b.is_demo, b.source = from_shape(_multipoly(g), srid=4326), is_demo, source
                db.add(b)
                blocks[name.lower()] = b
            res["imported"] += 1
        except (ValueError, TypeError) as e:
            res["skipped"] += 1
            if len(res["errors"]) < 20:
                res["errors"].append(f"feature {idx}: {e}")
    db.flush()
    return res
