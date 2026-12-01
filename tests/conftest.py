import re

import pytest

from notes import create_app


@pytest.fixture
def make_app(tmp_path):
    def _make(**overrides):
        config = {
            "SECRET_KEY": "test-secret-key-0123456789abcdefghij",
            "DATABASE_URL": f"sqlite:///{tmp_path}/t.db",
            "UPLOAD_DIR": str(tmp_path / "up"),
            "MAX_UPLOAD_MB": 1,
            "ALLOW_REGISTRATION": True,
        }
        config.update(overrides)
        return create_app(config)
    return _make


@pytest.fixture
def app(make_app):
    return make_app()


@pytest.fixture
def client(app):
    return app.test_client()


def csrf(client, path="/login"):
    html = client.get(path).get_data(as_text=True)
    return re.search(r'name="csrf_token" value="([^"]+)"', html).group(1)


def register(client, username="alice", password="password123"):
    return client.post("/register", data={
        "csrf_token": csrf(client, "/register"), "username": username, "password": password,
    })


def login(client, username="alice", password="password123"):
    return client.post("/login", data={
        "csrf_token": csrf(client, "/login"), "username": username, "password": password,
    })


def post_message(client, **data):
    data["csrf_token"] = csrf(client, "/")
    return client.post("/messages", data=data, content_type="multipart/form-data")
