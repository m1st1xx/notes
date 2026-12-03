import io
import os

from sqlalchemy import func, select

from notes import views
from notes.models import Message
from conftest import post_message, register


def test_load_older_pagination(app, client, monkeypatch):
    monkeypatch.setattr(views, "FEED_LIMIT", 2)
    bob = app.test_client()
    register(bob, "bob")
    post_message(bob, text="bob-msg")
    register(client)
    for text in ("one", "two", "three"):
        post_message(client, text=text)

    html = client.get("/").get_data(as_text=True)
    assert "two" in html and "three" in html and "one" not in html
    assert "Load older" in html and "Back to newest" not in html
    oldest_shown = int(html.split('href="/?before=')[1].split('"')[0])

    html = client.get(f"/?before={oldest_shown}").get_data(as_text=True)
    assert "one" in html and "two" not in html and "bob-msg" not in html
    assert "Load older" not in html and "Back to newest" in html

    html = client.get("/?before=abc").get_data(as_text=True)
    assert "three" in html and "Back to newest" not in html


def upload(client, name, size):
    return post_message(client, file=(io.BytesIO(os.urandom(size)), name))


def file_count(app):
    s = app.extensions["db_sessionmaker"]()
    n = s.scalar(select(func.count()).select_from(Message))
    s.close()
    return n


def test_quota_rejects_upload_over_limit(make_app):
    app = make_app(QUOTA_MB=1)
    c = app.test_client()
    register(c)
    upload(c, "a.bin", 600 * 1024)
    upload(c, "b.bin", 600 * 1024)
    html = c.get("/").get_data(as_text=True)
    assert "Not enough space" in html and "Used 600.0 KB of 1.0 MB" in html
    assert file_count(app) == 1 and len(os.listdir(app.config["UPLOAD_DIR"])) == 1

    bob = app.test_client()
    register(bob, "bob")
    upload(bob, "c.bin", 600 * 1024)
    assert file_count(app) == 2


def test_quota_zero_means_unlimited(make_app):
    app = make_app(QUOTA_MB=0)
    c = app.test_client()
    register(c)
    upload(c, "a.bin", 600 * 1024)
    upload(c, "b.bin", 600 * 1024)
    assert file_count(app) == 2
    assert "Used" not in c.get("/").get_data(as_text=True)
