import io
import json

import pytest
from sqlalchemy import select

from notes.models import Message
from conftest import register


def share(client, site, **data):
    headers = {"Sec-Fetch-Site": site} if site else {}
    return client.post("/share", data=data, headers=headers, content_type="multipart/form-data")


def messages(app):
    s = app.extensions["db_sessionmaker"]()
    rows = s.scalars(select(Message)).all()
    s.close()
    return rows


def test_share_from_os_creates_message(app, client):
    register(client)
    r = share(client, "none", title="Title", text="", url="https://example.com",
              file=(io.BytesIO(b"data"), "photo.jpg"))
    assert r.status_code == 302 and r.location == "/"
    [m] = messages(app)
    assert m.text == "Title\nhttps://example.com"
    assert m.file_name == "photo.jpg" and m.file_size == 4


@pytest.mark.parametrize("site", ["cross-site", "same-site", None])
def test_share_rejected_without_token_unless_browser_initiated(app, client, site):
    register(client)
    assert share(client, site, text="x").status_code == 400
    assert messages(app) == []


def test_share_requires_login(client):
    assert share(client, "none", text="x").location == "/login"


def test_exemption_only_for_share(client):
    register(client)
    r = client.post("/messages", data={"text": "x"}, headers={"Sec-Fetch-Site": "none"})
    assert r.status_code == 400


def test_service_worker_served_from_root(client):
    r = client.get("/sw.js")
    assert r.status_code == 200
    assert r.mimetype == "text/javascript"
    assert r.headers["Cache-Control"] == "no-cache"


def test_manifest_has_share_target(client):
    r = client.get("/static/manifest.webmanifest")
    assert r.status_code == 200 and r.mimetype == "application/manifest+json"
    target = json.loads(r.data)["share_target"]
    assert target["action"] == "/share" and target["method"] == "POST"
    assert 'rel="manifest"' in client.get("/login").get_data(as_text=True)
