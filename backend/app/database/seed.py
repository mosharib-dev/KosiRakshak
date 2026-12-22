"""Idempotent seed. Run: python -m app.database.seed

Creates roles, DEMO users, the Supaul district and block NAMES (no boundary geometry is invented),
and a few clearly-labelled DEMO incidents/relief requests without coordinates.
"""
from datetime import date

from sqlalchemy import select

from app.core.constants import ALL_ROLES
from app.core.security import hash_password
from app.database.session import SessionLocal
from app.models import Block, District, Incident, ReliefRequest, Role, User

DEMO_PASSWORD = "Demo@12345"  # DEMO ONLY. Never use in a real deployment.
DEMO_USERS = [
    ("admin@kosirakshak-demo.org", "Demo Admin", "admin"),
    ("coordinator@kosirakshak-demo.org", "Demo Coordinator", "coordinator"),
    ("volunteer@kosirakshak-demo.org", "Demo Volunteer", "volunteer"),
    ("citizen@kosirakshak-demo.org", "Demo Citizen", "public"),
]
# Administrative unit names only; verify against the official Supaul block list before real use.
SUPAUL_BLOCKS = ["Basantpur", "Chhatapur", "Kishanpur", "Marauna", "Nirmali", "Pipra", "Pratapganj",
                 "Raghopur", "Saraigarh Bhaptiyahi", "Supaul", "Triveniganj"]
SRC = "DEMO: administrative name only, no boundary geometry"

DEMO_INCIDENTS = [
    ("Road submerged near embankment", "road_blocked", "Village road under water, vehicles cannot pass.", "pending", "medium", "Raghopur"),
    ("Hand pumps contaminated", "drinking_water_issue", "Hand pumps are underwater; people need safe drinking water.", "under_review", "high", "Basantpur"),
    ("घरों में पानी घुस गया", "flooding", "बस्ती के कई घरों में पानी घुस गया है और लोग छत पर हैं।", "verified", "high", "Marauna"),
    ("Culvert damaged", "bridge_damaged", "Culvert cracked after high flow; unsafe for crossing.", "verified", "medium", "Pipra"),
    ("Power line down", "electricity_disruption", "No electricity since last night in the hamlet.", "resolved", "low", "Supaul"),
    ("Medical help needed", "health_emergency", "Elderly patient needs transport to the health centre.", "pending", None, "Kishanpur"),
]


def run() -> None:
    db = SessionLocal()
    try:
        roles = {}
        for name in ALL_ROLES:
            r = db.scalar(select(Role).where(Role.name == name)) or Role(name=name)
            db.add(r)
            roles[name] = r
        db.flush()
        for email, full_name, role in DEMO_USERS:
            if not db.scalar(select(User).where(User.email == email)):
                db.add(User(email=email, full_name=full_name, hashed_password=hash_password(DEMO_PASSWORD),
                            role_id=roles[role].id))
        d = db.scalar(select(District).where(District.name == "Supaul"))
        if d is None:
            d = District(name="Supaul", is_demo=True, source=SRC)
            db.add(d)
            db.flush()
        blocks = {}
        for name in SUPAUL_BLOCKS:
            b = db.scalar(select(Block).where(Block.name == name, Block.district_id == d.id))
            if b is None:
                b = Block(name=name, district_id=d.id, is_demo=True, source=SRC)
                db.add(b)
                db.flush()
            blocks[name] = b
        if not db.scalar(select(Incident).where(Incident.is_demo.is_(True))):
            for n, (title, cat, desc, status, sev, block) in enumerate(DEMO_INCIDENTS, 1):
                inc = Incident(reference=f"DEMO-{n:04d}", title=title, category=cat, description=desc,
                               status=status, severity=sev, block_id=blocks[block].id,
                               incident_date=date.today(), is_demo=True)
                db.add(inc)
                db.flush()
                if status in ("pending", "under_review", "verified") and sev in ("high", "medium"):
                    db.add(ReliefRequest(incident_id=inc.id, block_id=blocks[block].id,
                                         title=f"Assessment needed: {title}", status="open",
                                         priority=1 if sev == "high" else 2, is_demo=True))
        db.commit()
        print("Seed complete. Demo password for all demo users:", DEMO_PASSWORD)
    finally:
        db.close()


if __name__ == "__main__":
    run()
