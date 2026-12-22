def test_reports_require_staff(client, make_user):
    assert client.get("/api/reports/summary").status_code == 401
    v = make_user("volunteer")
    assert client.get("/api/reports/summary", headers=v["headers"]).status_code == 403


def test_summary_and_exports(client, make_user):
    h = make_user("admin")["headers"]
    assert client.get("/api/reports/summary", headers=h).json()["total"] == 0
    assert client.get("/api/reports/export?format=pdf", headers=h).content.startswith(b"%PDF")
    assert "reference" in client.get("/api/reports/export", headers=h).text
    assert client.get("/api/reports/summary?start=2026-02-01&end=2026-01-01", headers=h).status_code == 422
