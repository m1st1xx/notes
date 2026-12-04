import io

from sqlalchemy import delete, select

from notes.models import Message, User
from notes.views import MAX_TEXT, human_size
from conftest import csrf, post_message, register


def _msgs(app):
    s = app.extensions["db_sessionmaker"]()
    rows = s.scalars(select(Message).order_by(Message.id)).all()
    s.close()
    return rows


def test_text_too_long_rejected_at_limit_accepted(app, client):
    register(client)
    post_message(client, text="x" * (MAX_TEXT + 1))
    assert "Text is too long" in client.get("/").get_data(as_text=True)
    assert _msgs(app) == []
    post_message(client, text="x" * MAX_TEXT)
    assert len(_msgs(app)) == 1


def test_text_and_file_in_one_message(app, client):
    register(client)
    post_message(client, text="caption", file=(io.BytesIO(b"abc"), "a.txt"))
    [m] = _msgs(app)
    assert m.text == "caption" and m.file_name == "a.txt" and m.file_size == 3
    html = client.get("/").get_data(as_text=True)
    assert "caption" in html and "a.txt" in html and f'href="/files/{m.id}"' in html


def test_whitespace_text_with_file_stores_no_text(app, client):
    register(client)
    post_message(client, text="   ", file=(io.BytesIO(b"abc"), "a.txt"))
    [m] = _msgs(app)
    assert m.text is None and m.file_key


def test_feed_oldest_first(client):
    register(client)
    for i in range(3):
        post_message(client, text=f"msg-{i}")
    html = client.get("/").get_data(as_text=True)
    assert html.index("msg-0") < html.index("msg-1") < html.index("msg-2")


def test_logout_get_not_allowed(client):
    register(client)
    assert client.get("/logout").status_code == 405
    assert client.get("/").status_code == 200


def test_deleted_user_session_cleared(app, client):
    register(client)
    s = app.extensions["db_sessionmaker"]()
    s.execute(delete(User))
    s.commit()
    s.close()
    assert client.get("/").status_code == 200  # deleted session: landing, not the feed
    assert 'id="composer"' not in client.get("/").get_data(as_text=True)


def test_text_only_message_has_no_file_endpoints(app, client):
    register(client)
    post_message(client, text="hi")
    [m] = _msgs(app)
    assert client.get(f"/files/{m.id}").status_code == 404
    assert client.get(f"/files/{m.id}/view").status_code == 404


def test_delete_requires_csrf(app, client):
    register(client)
    post_message(client, text="keep")
    [m] = _msgs(app)
    assert client.post(f"/messages/{m.id}/delete").status_code == 400
    assert len(_msgs(app)) == 1


def test_csrf_token_rotates_on_login(client):
    before = csrf(client, "/register")
    register(client)
    assert csrf(client, "/") != before


def test_human_size():
    assert human_size(0) == "0 B"
    assert human_size(1023) == "1023 B"
    assert human_size(1536) == "1.5 KB"
    assert human_size(5 * 1024 ** 3) == "5.0 GB"
    assert human_size(3 * 1024 ** 4) == "3072.0 GB"
