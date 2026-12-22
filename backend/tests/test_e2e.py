def test_report_to_verification_updates_dashboard(client, make_user):
    admin = make_user("admin")["headers"]

    def verified():
        return client.get("/api/dashboard/summary").json()["metrics"]["verified_incidents"]

    res = client.post("/api/incidents", data={"title": "Road under water", "category": "road_blocked",
                                              "description": "The village road is submerged.",
                                              "reported_village": "Test village"})
    assert res.status_code == 201, res.text
    item = client.get("/api/incidents?status=pending", headers=admin).json()["items"][0]
    url = f"/api/incidents/{item['id']}"
    assert verified() == 0
    assert client.patch(f"{url}/status", json={"status": "under_review"}, headers=admin).status_code == 200
    res = client.post(f"{url}/verify", json={"decision": "verified", "severity": "high"}, headers=admin)
    assert res.status_code == 200, res.text
    assert verified() == 1
