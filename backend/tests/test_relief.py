from app.models import Incident, ReliefRequest
from app.services.incidents import relief_priority


def _verified(client, report, admin, **kw):
    created = report(**kw).json()
    r = client.post(f"/api/incidents/{created['id']}/verify", json={"decision": "verified", "severity": kw.get("sev", "high")},
                    headers=admin["headers"])
    assert r.status_code == 200, r.text
    return created


def test_priority_mapping_puts_rescue_and_high_severity_first():
    assert relief_priority("rescue_assistance_request", "low") == 1
    assert relief_priority("flooding", "high") == 1
    assert relief_priority("road_blocked", "medium") == 2
    assert relief_priority("other", "low") == 3


def test_relief_queue_is_coordinator_only_and_ordered_by_priority(client, report, make_user):
    admin = make_user("admin")
    _verified(client, report, admin, category="road_blocked", severity="medium", sev="medium")
    _verified(client, report, admin, category="rescue_assistance_request", sev="high", title="Boat needed")
    assert client.get("/api/relief/priorities").status_code == 401
    vol = make_user("volunteer")
    assert client.get("/api/relief/priorities", headers=vol["headers"]).status_code == 403
    queue = client.get("/api/relief/priorities", headers=admin["headers"]).json()["queue"]
    assert [q["priority"] for q in queue] == sorted(q["priority"] for q in queue)
    assert queue[0]["incident"]["category"] == "rescue_assistance_request"
    assert queue[0]["incident"]["reference"].startswith("INC-")


def test_only_active_volunteers_can_be_assigned(client, report, make_user, db):
    admin = make_user("admin")
    _verified(client, report, admin)
    rr = db.query(ReliefRequest).one()
    coord = make_user("coordinator", "c2@t.org")
    vol = make_user("volunteer")
    bad = client.post("/api/relief/assignments", json={"relief_request_id": str(rr.id), "volunteer_id": coord["id"]},
                      headers=admin["headers"])
    assert bad.status_code == 422

    ok = client.post("/api/relief/assignments", json={"relief_request_id": str(rr.id), "volunteer_id": vol["id"],
                                                     "notes": "Take the boat from the ghat"}, headers=admin["headers"])
    assert ok.status_code == 201 and ok.json()["request_status"] == "in_progress"
    again = client.post("/api/relief/assignments", json={"relief_request_id": str(rr.id), "volunteer_id": vol["id"]},
                        headers=admin["headers"])
    assert again.status_code == 409
    queue = client.get("/api/relief/priorities", headers=admin["headers"]).json()["queue"]
    assert queue[0]["assignments"][0]["volunteer"] == "volunteer user"


def test_closing_a_relief_request_needs_notes_and_completes_assignments(client, report, make_user, db):
    admin = make_user("admin")
    _verified(client, report, admin)
    rr = db.query(ReliefRequest).one()
    vol = make_user("volunteer")
    client.post("/api/relief/assignments", json={"relief_request_id": str(rr.id), "volunteer_id": vol["id"]},
                headers=admin["headers"])
    assert client.patch(f"/api/relief/requests/{rr.id}", json={"status": "fulfilled"},
                        headers=admin["headers"]).status_code == 422
    r = client.patch(f"/api/relief/requests/{rr.id}",
                     json={"status": "fulfilled", "resolution_notes": "Two families moved to the school"},
                     headers=admin["headers"])
    assert r.status_code == 200 and r.json()["status"] == "fulfilled"
    inc = db.get(Incident, rr.incident_id)
    assert "Two families moved" in (inc.resolution_notes or "")


def test_volunteer_list_contains_only_active_volunteers(client, make_user):
    admin = make_user("admin")
    make_user("volunteer", "v1@t.org")
    make_user("public", "p1@t.org")
    names = [i["name"] for i in client.get("/api/relief/volunteers", headers=admin["headers"]).json()["items"]]
    assert names == ["volunteer user"]
