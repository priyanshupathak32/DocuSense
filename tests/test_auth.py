def _register(client, email="a@example.com", password="pw-12345"):
    return client.post("/auth/register", json={"email": email, "password": password})


def test_ping(client):
    assert client.get("/ping").get_json() == {"message": "pong"}


def test_register_then_duplicate_is_conflict(client):
    assert _register(client).status_code == 201
    assert _register(client).status_code == 409


def test_login_returns_token_for_valid_credentials(client):
    _register(client)
    res = client.post("/auth/login", json={"email": "a@example.com", "password": "pw-12345"})
    assert res.status_code == 200
    assert res.get_json()["token"]


def test_login_rejects_wrong_password_and_unknown_user(client):
    _register(client)
    bad = client.post("/auth/login", json={"email": "a@example.com", "password": "nope"})
    unknown = client.post("/auth/login", json={"email": "x@example.com", "password": "pw-12345"})
    assert bad.status_code == 401
    assert unknown.status_code == 401


def test_password_is_stored_hashed(client, app):
    from app.models import User

    _register(client)
    with app.app_context():
        user = User.query.filter_by(email="a@example.com").first()
        assert user.password_hash != "pw-12345"


def test_documents_require_a_token(client):
    assert client.get("/documents/").status_code == 401


def test_documents_list_is_empty_for_new_user(client):
    _register(client)
    token = client.post(
        "/auth/login", json={"email": "a@example.com", "password": "pw-12345"}
    ).get_json()["token"]
    res = client.get("/documents/", headers={"Authorization": f"Bearer {token}"})
    assert res.status_code == 200
    assert res.get_json() in ([], {"documents": []})
