def test_admin_endpoints_forbidden_for_non_admins(client, make_user):
    for role in ("public", "volunteer", "coordinator"):
        u = make_user(role)
        assert client.get("/api/admin/users", headers=u["headers"]).status_code == 403
        assert client.get("/api/admin/audit-logs", headers=u["headers"]).status_code == 403


def test_admin_endpoints_require_authentication(client):
    assert client.get("/api/admin/users").status_code == 401


def test_admin_can_change_role_and_it_is_audited(client, make_user):
    admin, citizen = make_user("admin"), make_user("public")
    r = client.patch(f"/api/admin/users/{citizen['id']}", json={"role": "coordinator"}, headers=admin["headers"])
    assert r.status_code == 200 and r.json()["role"] == "coordinator"
    logs = client.get("/api/admin/audit-logs", headers=admin["headers"]).json()["items"]
    assert any(l["action"] == "user.update" and l["detail"]["role"]["to"] == "coordinator" for l in logs)


def test_admin_cannot_demote_or_deactivate_self(client, make_user):
    admin = make_user("admin")
    assert client.patch(f"/api/admin/users/{admin['id']}", json={"role": "public"}, headers=admin["headers"]).status_code == 400
    assert client.patch(f"/api/admin/users/{admin['id']}", json={"is_active": False}, headers=admin["headers"]).status_code == 400


def test_invalid_role_rejected(client, make_user):
    admin, u = make_user("admin"), make_user("public")
    assert client.patch(f"/api/admin/users/{u['id']}", json={"role": "superuser"}, headers=admin["headers"]).status_code == 422


def test_deactivated_user_cannot_use_token(client, make_user):
    admin, u = make_user("admin"), make_user("volunteer")
    client.patch(f"/api/admin/users/{u['id']}", json={"is_active": False}, headers=admin["headers"])
    assert client.get("/api/auth/me", headers=u["headers"]).status_code == 401
