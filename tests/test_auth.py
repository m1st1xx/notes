import pytest
from sqlalchemy import select

from notes.models import User
from notes.ratelimit import Limiter
from conftest import csrf, login, post_message, register


def test_register_then_login(client):
    r = register(client)
    assert r.status_code == 302 and r.location == "/"
    assert client.get("/").status_code == 200
    client.post("/logout", data={"csrf_token": csrf(client, "/")})
    assert client.get("/").status_code == 200  # landing for anonymous
    assert login(client).location == "/"
    assert client.get("/").status_code == 200


def test_anonymous_root_is_landing(client):
    html = client.get("/", headers={"Accept-Language": "ru"}).get_data(as_text=True)
    assert 'href="/login">Начать пользоваться</a>' in html
    assert 'class="features"' in html and "feat_" not in html
    for title in ("С любого устройства", "Текст и файлы", "Копирование в один клик",
                  "«Поделиться» на Android", "Только ваше", "Свой сервер"):
        assert title in html


def test_login_page_has_no_landing(client):
    html = client.get("/login").get_data(as_text=True)
    assert 'class="features"' not in html and "landing" not in html
    html = client.get("/register").get_data(as_text=True)
    assert 'class="features"' not in html and "landing" not in html


def test_logged_in_root_shows_feed(client):
    register(client)
    post_message(client, text="hello-feed")
    html = client.get("/").get_data(as_text=True)
    assert "hello-feed" in html and 'class="features"' not in html


def test_failed_login_shows_error_without_landing(client):
    register(client)
    html = login(client, password="wrong-password").get_data(as_text=True)
    assert "Wrong username or password" in html
    assert 'class="features"' not in html and "landing" not in html


def test_feed_requires_login(client):
    r = client.get("/")
    assert r.status_code == 200 and 'href="/login">Get started</a>' in r.get_data(as_text=True)


def test_duplicate_username_case_insensitive(app):
    register(app.test_client(), "alice")
    c = app.test_client()
    r = register(c, "ALICE")
    assert r.status_code == 200
    assert "username is already taken" in r.get_data(as_text=True)


def test_invalid_username_and_short_password(client):
    assert register(client, "a!").status_code == 200
    assert register(client, "bob", "short").status_code == 200
    assert client.get("/").status_code == 200  # still anonymous: landing, not the feed
    assert 'id="composer"' not in client.get("/").get_data(as_text=True)


def test_wrong_password_and_unknown_user_same_error(app):
    register(app.test_client())
    c = app.test_client()
    r1 = login(c, "alice", "wrongpassword")
    r2 = login(c, "nobody", "wrongpassword")
    assert r1.status_code == r2.status_code == 200
    assert "Wrong username or password" in r1.get_data(as_text=True)
    assert "Wrong username or password" in r2.get_data(as_text=True)
    assert c.get("/").status_code == 200  # not logged in: landing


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


def test_login_rate_limited(app):
    register(app.test_client())
    c = app.test_client()
    for _ in range(10):
        assert login(c, password="wrong-password").status_code == 200
    r = login(c)  # correct password, but blocked
    assert r.status_code == 429 and "Too many" in r.get_data(as_text=True)
    assert login(c, username="bob", password="x").status_code == 200  # other username not blocked


def test_limiter_window_and_reset():
    now = [0.0]
    lim = Limiter(max_attempts=2, window=10, clock=lambda: now[0])
    lim.fail("k")
    lim.fail("k")
    assert lim.blocked("k") and not lim.blocked("other")
    now[0] = 10.0
    assert not lim.blocked("k")
    lim.fail("k")
    lim.fail("k")
    lim.reset("k")
    assert not lim.blocked("k")


def test_limiter_drops_expired_keys_when_full(monkeypatch):
    now = [0.0]
    lim = Limiter(max_attempts=1, window=10, clock=lambda: now[0])
    monkeypatch.setattr(Limiter, "MAX_KEYS", 2)
    lim.fail("old1")
    lim.fail("old2")
    now[0] = 5.0
    lim.fail("live")
    now[0] = 12.0  # old1/old2 expired, live still inside its window
    lim.fail("new")
    assert set(lim.hits) == {"live", "new"}
    assert lim.blocked("live")
