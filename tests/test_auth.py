import pytest
from sqlalchemy import select

from notes.models import User
from conftest import csrf, login, register


def test_register_then_login(client):
    r = register(client)
    assert r.status_code == 302 and r.location == "/"
    assert client.get("/").status_code == 200
    client.post("/logout", data={"csrf_token": csrf(client, "/")})
    assert client.get("/").location == "/login"
    assert login(client).location == "/"
    assert client.get("/").status_code == 200


def test_feed_requires_login(client):
    r = client.get("/")
    assert r.status_code == 302 and r.location == "/login"


def test_duplicate_username_case_insensitive(app):
    register(app.test_client(), "alice")
    c = app.test_client()
    r = register(c, "ALICE")
    assert r.status_code == 200
    assert "username is already taken" in r.get_data(as_text=True)


def test_invalid_username_and_short_password(client):
    assert register(client, "a!").status_code == 200
    assert register(client, "bob", "short").status_code == 200
    assert client.get("/").status_code == 302


def test_wrong_password_and_unknown_user_same_error(app):
    register(app.test_client())
    c = app.test_client()
    r1 = login(c, "alice", "wrongpassword")
    r2 = login(c, "nobody", "wrongpassword")
    assert r1.status_code == r2.status_code == 200
    assert "Wrong username or password" in r1.get_data(as_text=True)
    assert "Wrong username or password" in r2.get_data(as_text=True)
    assert c.get("/").status_code == 302


def test_post_without_csrf_rejected(client):
    r = client.post("/login", data={"username": "alice", "password": "password123"})
    assert r.status_code == 400
    csrf(client)
    r = client.post("/login", data={"csrf_token": "bad", "username": "a", "password": "b"})
    assert r.status_code == 400


def test_password_is_hashed(app):
    register(app.test_client())
    with app.app_context():
        s = app.extensions["db_sessionmaker"]()
        user = s.scalar(select(User).where(User.username == "alice"))
        assert user.password_hash != "password123"
        assert "password123" not in user.password_hash
        s.close()


def test_registration_closed(make_app):
    c = make_app(ALLOW_REGISTRATION=False).test_client()
    assert c.get("/register").status_code == 404
    assert "/register" not in c.get("/login").get_data(as_text=True)


def test_security_headers(client):
    r = client.get("/login")
    assert r.headers["X-Content-Type-Options"] == "nosniff"
    assert "script-src 'self'" in r.headers["Content-Security-Policy"]


def test_healthz(client):
    r = client.get("/healthz")
    assert r.status_code == 200 and r.get_data(as_text=True) == "ok"


@pytest.mark.parametrize("key", ["", None, "change-me", "x" * 31])
def test_weak_secret_key_fails_fast(make_app, key):
    with pytest.raises(RuntimeError, match="SECRET_KEY"):
        make_app(SECRET_KEY=key)
