import io
import os
from urllib.parse import quote

from sqlalchemy import select

from notes.models import Message
from conftest import csrf, post_message, register

PNG = b"\x89PNG\r\n\x1a\n" + b"\x00" * 32


def file_message(app):
    s = app.extensions["db_sessionmaker"]()
    m = s.scalar(select(Message).where(Message.file_key.is_not(None)))
    s.close()
    return m


def test_text_message_shown_escaped(client):
    register(client)
    r = post_message(client, text="hello <script>x</script>\n  indented")
    assert r.status_code == 302 and r.location == "/"
    html = client.get("/").get_data(as_text=True)
    assert "hello &lt;script&gt;x&lt;/script&gt;\n  indented" in html
    assert "<script>x</script>" not in html


def test_empty_message_rejected(app, client):
    register(client)
    post_message(client, text="   \n ")
    assert "Empty message" in client.get("/").get_data(as_text=True)
    s = app.extensions["db_sessionmaker"]()
    assert s.scalar(select(Message)) is None
    s.close()


def test_upload_download_roundtrip_cyrillic_name(app, client):
    register(client)
    data = os.urandom(5000)
    name = "отчёт 2024.pdf"
    post_message(client, file=(io.BytesIO(data), name))
    m = file_message(app)
    assert m.file_name == name and m.file_size == 5000
    r = client.get(f"/files/{m.id}")
    assert r.status_code == 200
    assert r.data == data
    cd = r.headers["Content-Disposition"]
    assert cd.startswith("attachment")
    assert "filename*=UTF-8''" + quote(name) in cd


def test_client_path_stripped_from_filename(app, client):
    register(client)
    post_message(client, file=(io.BytesIO(b"x"), "../../etc/secret.txt"))
    assert file_message(app).file_name == "secret.txt"


def test_other_user_cannot_access(app):
    a = app.test_client()
    register(a, "alice")
    post_message(a, text="alice secret", file=(io.BytesIO(PNG), "pic.png"))
    m = file_message(app)

    b = app.test_client()
    register(b, "bob")
    assert "alice secret" not in b.get("/").get_data(as_text=True)
    assert b.get(f"/files/{m.id}").status_code == 404
    assert b.get(f"/files/{m.id}/view").status_code == 404
    token = csrf(b, "/")
    assert b.post(f"/messages/{m.id}/delete", data={"csrf_token": token}).status_code == 404
    assert a.get(f"/files/{m.id}").status_code == 200


def test_delete_removes_row_and_file(app, client):
    register(client)
    post_message(client, text="bye", file=(io.BytesIO(b"data"), "a.txt"))
    m = file_message(app)
    path = os.path.join(app.config["UPLOAD_DIR"], m.file_key)
    assert os.path.exists(path)
    r = client.post(f"/messages/{m.id}/delete", data={"csrf_token": csrf(client, "/")})
    assert r.status_code == 302
    assert not os.path.exists(path)
    assert file_message(app) is None
    assert client.get(f"/files/{m.id}").status_code == 404


def test_oversize_upload_flashes(app, client):
    register(client)
    big = b"x" * (app.config["MAX_CONTENT_LENGTH"] + 1)
    r = post_message(client, file=(io.BytesIO(big), "big.bin"))
    assert r.status_code == 302 and r.location == "/"
    assert "File is too large" in client.get("/").get_data(as_text=True)
    assert file_message(app) is None
    assert os.listdir(app.config["UPLOAD_DIR"]) == []


def test_view_inline_png_only(app, client):
    register(client)
    post_message(client, file=(io.BytesIO(PNG), "pic.png"))
    m = file_message(app)
    assert f'src="/files/{m.id}/view"' in client.get("/").get_data(as_text=True)
    r = client.get(f"/files/{m.id}/view")
    assert r.status_code == 200
    assert r.mimetype == "image/png"
    assert "attachment" not in r.headers.get("Content-Disposition", "")
    assert r.data == PNG

    for name in ("evil.svg", "evil.html"):
        post_message(client, file=(io.BytesIO(b"<svg onload=alert(1)>"), name))
    s = app.extensions["db_sessionmaker"]()
    for m in s.scalars(select(Message).where(Message.file_name.in_(["evil.svg", "evil.html"]))):
        assert client.get(f"/files/{m.id}/view").status_code == 404
    s.close()


def test_nul_chars_stripped(app, client):
    register(client)
    post_message(client, text="a\x00b", file=(io.BytesIO(b"x"), "f\x00.txt"))
    m = file_message(app)
    assert m.text == "ab" and m.file_name == "f.txt"


def test_failed_upload_leaves_no_file(app, client, monkeypatch):
    from werkzeug.datastructures import FileStorage

    def broken_save(self, dst, *a, **kw):
        open(dst, "wb").write(b"partial")
        raise OSError("connection lost")

    register(client)
    monkeypatch.setattr(FileStorage, "save", broken_save)
    app.config["PROPAGATE_EXCEPTIONS"] = False
    r = post_message(client, file=(io.BytesIO(b"data"), "a.txt"))
    assert r.status_code == 500
    assert os.listdir(app.config["UPLOAD_DIR"]) == []
    assert file_message(app) is None


def test_image_shows_name_size_and_view_has_filename(app, client):
    register(client)
    post_message(client, file=(io.BytesIO(PNG), "фото.png"))
    m = file_message(app)
    html = client.get("/").get_data(as_text=True)
    assert f'src="/files/{m.id}/view"' in html and "фото.png" in html and "40 B" in html
    cd = client.get(f"/files/{m.id}/view").headers["Content-Disposition"]
    assert cd.startswith("inline") and quote("фото.png") in cd
