def test_register_defaults_to_public_role(client):
    r = client.post("/api/auth/register", json={"email": "a@t.org", "full_name": "Asha K", "password": "Passw0rd!x"})
    assert r.status_code == 201
    assert r.json()["role"] == "public"
    assert "password" not in r.text and "hashed" not in r.text


def test_register_cannot_choose_role(client):
    r = client.post("/api/auth/register", json={"email": "b@t.org", "full_name": "Bad Actor",
                                                "password": "Passw0rd!x", "role": "admin"})
    assert r.status_code == 201 and r.json()["role"] == "public"


def test_register_duplicate_email(client):
    body = {"email": "c@t.org", "full_name": "Chandan", "password": "Passw0rd!x"}
    client.post("/api/auth/register", json=body)
    assert client.post("/api/auth/register", json=body).status_code == 409


def test_register_validation(client):
    assert client.post("/api/auth/register", json={"email": "nope", "full_name": "X", "password": "short"}).status_code == 422


def test_login_and_me(client):
    client.post("/api/auth/register", json={"email": "d@t.org", "full_name": "Deepa", "password": "Passw0rd!x"})
    r = client.post("/api/auth/login", json={"email": "D@T.org", "password": "Passw0rd!x"})
    assert r.status_code == 200
    token = r.json()["access_token"]
    me = client.get("/api/auth/me", headers={"Authorization": f"Bearer {token}"})
    assert me.status_code == 200 and me.json()["email"] == "d@t.org"


def test_login_wrong_password(client, make_user):
    u = make_user("public")
    assert client.post("/api/auth/login", json={"email": u["email"], "password": "wrong-pass"}).status_code == 401


def test_me_requires_valid_token(client):
    assert client.get("/api/auth/me").status_code == 401
    assert client.get("/api/auth/me", headers={"Authorization": "Bearer garbage"}).status_code == 401
