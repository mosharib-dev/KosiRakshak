from app.database import seed


def test_empty_database_reports_data_unavailable(client):
    r = client.get("/api/dashboard/summary")
    assert r.status_code == 200
    d = r.json()
    assert d["data_status"] == "DATA_UNAVAILABLE"
    assert d["metrics"]["reported_incidents"] == 0


def test_seeded_demo_data_is_labelled_demo(client, db):
    seed.run()
    d = client.get("/api/dashboard/summary").json()
    assert d["data_status"] == "DEMO"
    assert d["metrics"]["reported_incidents"] == 6
    assert d["metrics"]["verified_incidents"] == 2
    assert d["metrics"]["total_villages"] == 0  # no fabricated villages
    assert sum(b["incidents"] for b in d["block_summary"]) == 6


def test_recent_incidents_never_expose_private_fields(client, db):
    seed.run()
    from sqlalchemy import update
    from app.models import Incident
    db.execute(update(Incident).values(contact_info="9999999999"))
    db.commit()
    r = client.get("/api/dashboard/recent-incidents?limit=3")
    assert r.status_code == 200 and len(r.json()["items"]) == 3
    assert "9999999999" not in r.text and "contact" not in r.text
    assert all(i["is_demo"] for i in r.json()["items"])


def test_limit_validation(client):
    assert client.get("/api/dashboard/recent-incidents?limit=0").status_code == 422
