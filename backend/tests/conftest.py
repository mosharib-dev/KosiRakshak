import os

TEST_URL = os.getenv("TEST_DATABASE_URL",
                     "postgresql+psycopg2://kosi:kosi_dev_password@127.0.0.1:5433/kosirakshak_test")
os.environ["DATABASE_URL"] = TEST_URL  # must be set before the app is imported
os.environ["RATE_LIMIT_ENABLED"] = "false"

import pytest  # noqa: E402
from fastapi.testclient import TestClient  # noqa: E402
from sqlalchemy import create_engine, text  # noqa: E402
from sqlalchemy.engine import make_url  # noqa: E402
from sqlalchemy.orm import Session  # noqa: E402

from app.core.constants import ALL_ROLES  # noqa: E402
from app.core.security import create_access_token, hash_password  # noqa: E402
from app.database.base import Base  # noqa: E402
from app.database.session import engine  # noqa: E402
from app.main import app  # noqa: E402
from app.models import Role, User  # noqa: E402


@pytest.fixture(scope="session", autouse=True)
def _database():
    url = make_url(TEST_URL)
    admin = create_engine(url.set(database="postgres"), isolation_level="AUTOCOMMIT")
    with admin.connect() as c:
        if not c.scalar(text("select 1 from pg_database where datname=:n"), {"n": url.database}):
            c.execute(text(f'create database "{url.database}"'))
    with engine.begin() as c:
        c.execute(text("create extension if not exists postgis"))
    Base.metadata.drop_all(engine)  # rebuild so the test schema always matches the models
    Base.metadata.create_all(engine)
    yield


@pytest.fixture()
def db():
    with engine.begin() as c:
        names = ", ".join(f'"{t.name}"' for t in Base.metadata.sorted_tables)
        c.execute(text(f"truncate {names} restart identity cascade"))
    with Session(engine) as s:
        for n in ALL_ROLES:
            s.add(Role(name=n))
        s.commit()
        yield s


@pytest.fixture()
def client(db):
    return TestClient(app)


@pytest.fixture()
def make_user(db):
    from sqlalchemy import select

    def _make(role: str, email: str | None = None, password: str = "Passw0rd!x") -> dict:
        email = email or f"{role}@t.org"
        r = db.scalar(select(Role).where(Role.name == role))
        u = User(email=email, full_name=f"{role} user", hashed_password=hash_password(password), role_id=r.id)
        db.add(u)
        db.commit()
        return {"id": str(u.id), "email": email, "password": password,
                "headers": {"Authorization": f"Bearer {create_access_token(str(u.id), role)}"}}

    return _make


@pytest.fixture(autouse=True)
def _isolated_uploads(tmp_path, monkeypatch):
    """Photos written by tests go to a temp directory, never into the project's data folder."""
    from app.core.config import settings as app_settings
    monkeypatch.setattr(app_settings, "upload_dir", str(tmp_path / "uploads"))


@pytest.fixture()
def block(db):
    from app.models import Block, District
    d = District(name="Supaul", is_demo=True, source="TEST")
    db.add(d)
    db.flush()
    b = Block(name="Raghopur", district_id=d.id, is_demo=True, source="TEST")
    db.add(b)
    db.commit()
    return b


@pytest.fixture()
def report(client, block):
    """Submit a community report. Pass headers=... for a signed-in reporter, files=[...] for photos."""

    def _report(headers=None, files=None, **overrides):
        data = {"title": "Road under water", "category": "road_blocked",
                "description": "The village road is under water and vehicles cannot pass.",
                "block_id": str(block.id), "latitude": "26.12", "longitude": "86.62"}
        data.update(overrides)
        data = {k: v for k, v in data.items() if v is not None}
        return client.post("/api/incidents", data=data, files=files or None, headers=headers or {})

    return _report
