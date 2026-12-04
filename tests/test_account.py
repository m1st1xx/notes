import io
from pathlib import Path

from sqlalchemy import func, select

from notes.models import Message, User
from conftest import csrf, login, post_message, register


def change(client, current, new):
    return client.post("/account/password", data={
        "csrf_token": csrf(client, "/account"), "current_password": current, "new_password": new,
    })


def delete_account(client, current):
    return client.post("/account/delete", data={
        "csrf_token": csrf(client, "/account"), "current_password": current,
    })


def count(app, model):
    s = app.extensions["db_sessionmaker"]()
    n = s.scalar(select(func.count()).select_from(model))
    s.close()
    return n


def test_account_requires_login(client):
    assert client.get("/account").location == "/login"


def test_wrong_current_password_changes_nothing(app, client):
    register(client)
    change(client, "wrong-password", "newpassword1")
    assert "Wrong current password" in client.get("/account").get_data(as_text=True)
    other = app.test_client()
    assert login(other).location == "/"


def test_current_password_checks_are_rate_limited(app, client):
    register(client)
    for _ in range(10):
        change(client, "wrong-password", "newpassword1")
    delete_account(client, "password123")  # correct password, but blocked
    assert "Too many" in client.get("/account").get_data(as_text=True)
    assert count(app, User) == 1


def test_short_new_password_rejected(client):
    register(client)
    change(client, "password123", "short")
    assert "at least 8" in client.get("/account").get_data(as_text=True)


def test_change_password_logs_out_other_devices(app, client):
    register(client)
    other = app.test_client()
    login(other)
    assert other.get("/").status_code == 200

    r = change(client, "password123", "newpassword1")
    assert r.location == "/account"
    assert client.get("/").status_code == 200  # this device stays logged in
    assert other.get("/").status_code == 200  # logged out: landing, not the feed
    assert 'id="composer"' not in other.get("/").get_data(as_text=True)

    assert login(app.test_client(), password="password123").status_code == 200  # old: form again
    assert login(app.test_client(), password="newpassword1").location == "/"


def test_delete_with_wrong_password_deletes_nothing(app, client):
    register(client)
    post_message(client, text="keep")
    delete_account(client, "wrong-password")
    assert count(app, User) == 1 and count(app, Message) == 1
    assert client.get("/").status_code == 200


def test_delete_account_removes_user_messages_and_files(app, client):
    bob = app.test_client()
    register(bob, "bob")
    post_message(bob, file=(io.BytesIO(b"bob"), "b.txt"))

    register(client)
    post_message(client, text="hi")
    post_message(client, file=(io.BytesIO(b"alice"), "a.txt"))
    up = app.config["UPLOAD_DIR"]
    assert len(list(Path(up).iterdir())) == 2

    r = delete_account(client, "password123")
    assert r.location == "/login"
    assert client.get("/").status_code == 200  # anonymous: landing

    s = app.extensions["db_sessionmaker"]()
    assert s.scalars(select(User.username)).all() == ["bob"]
    assert s.scalars(select(Message.file_name)).all() == ["b.txt"]
    s.close()
    files = list(Path(up).iterdir())
    assert len(files) == 1 and files[0].read_bytes() == b"bob"
    assert bob.get("/").status_code == 200


def test_account_posts_require_csrf(app, client):
    register(client)
    assert client.post("/account/password", data={
        "current_password": "password123", "new_password": "newpassword1"}).status_code == 400
    assert client.post("/account/delete", data={"current_password": "password123"}).status_code == 400
    assert count(app, User) == 1
