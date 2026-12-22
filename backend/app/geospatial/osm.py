"""OpenStreetMap ingestion via the public Overpass API (data (c) OpenStreetMap contributors, ODbL).

Usage:  python -m app.geospatial.osm [--bbox S W N E] [--dry-run]
The default bbox is an APPROXIMATE box around Supaul district, not an administrative boundary.
Respect the Overpass usage policy: run this rarely. If the service is unreachable the app keeps working.
Raw responses are saved under data/raw/ with a fetch log (acquisition date + licence).
"""
import argparse
import json
import urllib.parse
import urllib.request
from datetime import datetime, timezone
from pathlib import Path

OVERPASS_URL = "https://overpass-api.de/api/interpreter"
DEFAULT_BBOX = (25.85, 86.30, 26.60, 87.10)  # south, west, north, east (approximate)
HEALTH_AMENITIES = {"hospital", "clinic", "doctors"}
ROAD_CLASSES = "motorway|trunk|primary|secondary|tertiary|unclassified"
SOURCES = {"facilities": "OpenStreetMap contributors (ODbL) - facilities",
           "roads": "OpenStreetMap contributors (ODbL) - roads",
           "places": "OpenStreetMap contributors (ODbL) - places"}


def build_queries(bbox) -> dict[str, str]:
    b = ",".join(str(x) for x in bbox)
    return {
        "facilities": f'[out:json][timeout:120];(nwr["amenity"="school"]({b});nwr["amenity"~"^(hospital|clinic|doctors)$"]({b});nwr["healthcare"]({b}););out center;',
        "roads": f'[out:json][timeout:180];way["highway"~"^({ROAD_CLASSES})$"]({b});out geom;',
        "places": f'[out:json][timeout:120];node["place"~"^(village|hamlet)$"]({b});out;',
    }


def _fc(features): return {"type": "FeatureCollection", "features": features}


def _point(el):
    if el.get("type") == "node" and "lat" in el:
        return [el["lon"], el["lat"]]
    c = el.get("center")
    return [c["lon"], c["lat"]] if c else None


def to_geojson(name: str, payload: dict) -> dict:
    feats = []
    for el in payload.get("elements", []):
        t = el.get("tags") or {}
        if name == "facilities":
            if t.get("amenity") == "school":
                kind = "school"
            elif t.get("amenity") in HEALTH_AMENITIES or "healthcare" in t:
                kind = "health"
            else:
                continue
            pt = _point(el)
            if pt:
                feats.append({"type": "Feature", "geometry": {"type": "Point", "coordinates": pt},
                              "properties": {"name": t.get("name"), "kind": kind, "osm_id": f"{el['type']}/{el['id']}"}})
        elif name == "roads":
            coords = [[p["lon"], p["lat"]] for p in el.get("geometry", [])]
            if len(coords) >= 2:
                feats.append({"type": "Feature", "geometry": {"type": "LineString", "coordinates": coords},
                              "properties": {"name": t.get("name") or t.get("ref"), "kind": "road",
                                             "highway": t.get("highway"), "osm_id": f"way/{el['id']}"}})
        elif name == "places":
            pt = _point(el)
            if pt and (t.get("name") or t.get("name:en")):
                feats.append({"type": "Feature", "geometry": {"type": "Point", "coordinates": pt},
                              "properties": {"name": t.get("name") or t.get("name:en"), "place": t.get("place")}})
    return _fc(feats)


def fetch(query: str, timeout: int = 200) -> dict:
    req = urllib.request.Request(OVERPASS_URL, data=urllib.parse.urlencode({"data": query}).encode(),
                                 headers={"User-Agent": "KosiRakshak/0.3 (university research project)"})
    with urllib.request.urlopen(req, timeout=timeout) as r:
        return json.load(r)


def run(bbox=DEFAULT_BBOX, dry_run: bool = False) -> None:
    from app.database.session import SessionLocal
    from app.services.geojson_import import import_geojson

    raw_dir = Path("../data/raw")
    raw_dir.mkdir(parents=True, exist_ok=True)
    stamp = datetime.now(timezone.utc).isoformat()
    log = []
    db = SessionLocal()
    try:
        for name, q in build_queries(bbox).items():
            print(f"Fetching {name} ...")
            payload = fetch(q)
            (raw_dir / f"osm_{name}.json").write_text(json.dumps(payload))
            fc = to_geojson(name, payload)
            entry = {"dataset": name, "features": len(fc["features"]), "fetched_at": stamp, "bbox_swne": bbox,
                     "licence": "ODbL 1.0, (c) OpenStreetMap contributors", "endpoint": OVERPASS_URL}
            if not dry_run:
                kind = {"facilities": "infrastructure", "roads": "infrastructure", "places": "villages"}[name]
                entry["import"] = import_geojson(db, kind, fc, is_demo=False, source=SOURCES[name])
                db.commit()
            log.append(entry)
            print(entry)
        (raw_dir / "osm_fetch_log.json").write_text(json.dumps(log, indent=2))
    finally:
        db.close()


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--bbox", nargs=4, type=float, metavar=("S", "W", "N", "E"), default=list(DEFAULT_BBOX))
    ap.add_argument("--dry-run", action="store_true")
    a = ap.parse_args()
    run(tuple(a.bbox), a.dry_run)
