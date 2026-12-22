"""DEMO geodata. Run: python -m app.database.seed_geo

Everything here is SYNTHETIC and labelled DEMO: placeholder villages, a placeholder flood polygon,
placeholder facilities. They are placed near Supaul only so the map has something to show. They are not real
villages, real facilities or an observed flood. Re-running replaces them.
"""
from datetime import datetime, timezone

from geoalchemy2.shape import from_shape
from shapely.geometry import LineString, MultiPolygon, Point, box
from sqlalchemy import delete, select, update

from app.database import seed
from app.database.session import SessionLocal
from app.models import FloodPolygon, Incident, Infrastructure, ReliefRequest, Village, VillageImpactScore

SRC = "DEMO synthetic data (not real)"
S = lambda g: from_shape(g, srid=4326)  # noqa: E731


def run() -> None:
    db = SessionLocal()
    try:
        if not db.scalar(select(Incident).where(Incident.is_demo.is_(True))):
            seed.run()
        ids = select(Village.id).where(Village.source == SRC)
        db.execute(update(Incident).where(Incident.village_id.in_(ids)).values(village_id=None))
        db.execute(update(ReliefRequest).where(ReliefRequest.village_id.in_(ids)).values(village_id=None))
        db.execute(delete(VillageImpactScore).where(VillageImpactScore.village_id.in_(ids)))
        for m in (Village, Infrastructure, FloodPolygon):
            db.execute(delete(m).where(m.source == SRC))

        mk = lambda n, g, b=None: Village(name=n, location=S(g), boundary=S(MultiPolygon([b])) if b else None,  # noqa: E731
                                          is_demo=True, source=SRC)
        a, b_, d = Point(86.60, 26.12), Point(86.64, 26.16), Point(86.72, 26.23)
        c_poly = box(86.545, 26.055, 86.555, 26.065)
        va, vb, vc, vd = (mk("DEMO Village A", a), mk("DEMO Village B", b_),
                          mk("DEMO Village C (with boundary)", c_poly.representative_point(), c_poly), mk("DEMO Village D", d))
        db.add_all([va, vb, vc, vd])
        db.add(FloodPolygon(geom=S(MultiPolygon([box(86.58, 26.10, 86.66, 26.18)])), source=SRC, is_demo=True,
                            observed_at=datetime.now(timezone.utc), confidence=None))
        for name, kind, geom in [("DEMO School 1", "school", Point(86.603, 26.1215)), ("DEMO Health Centre 1", "health", Point(86.596, 26.118)),
                                 ("DEMO School 2", "school", Point(86.721, 26.231)),
                                 ("DEMO Road 1", "road", LineString([(86.55, 26.10), (86.62, 26.14), (86.70, 26.20)]))]:
            db.add(Infrastructure(name=name, kind=kind, geom=S(geom), location=S(geom) if geom.geom_type == "Point" else None,
                                  source=SRC, is_demo=True))
        db.flush()
        place = {"Road submerged near embankment": va, "Culvert damaged": va, "घरों में पानी घुस गया": vb,
                 "Hand pumps contaminated": vd, "Medical help needed": vc}
        for inc in db.scalars(select(Incident).where(Incident.is_demo.is_(True))):
            v = place.get(inc.title)
            if v is not None:
                inc.village_id = v.id
                inc.location = v.location
        db.commit()
        print("Demo geodata loaded (synthetic; labelled DEMO).")
    finally:
        db.close()


if __name__ == "__main__":
    run()
