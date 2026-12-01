from notes.i18n import STRINGS
from conftest import register


def test_all_languages_have_same_keys():
    assert STRINGS["ru"].keys() == STRINGS["en"].keys()


def test_default_language_from_accept_language(client):
    assert "Войти" in client.get("/login", headers={"Accept-Language": "ru-RU,ru;q=0.9"}).get_data(as_text=True)
    assert "Log in" in client.get("/login", headers={"Accept-Language": "de-DE"}).get_data(as_text=True)


def test_switch_language(client):
    r = client.get("/lang/en", headers={"Referer": "http://localhost/register"})
    assert r.status_code == 302 and r.location == "/register"
    assert "lang=en" in r.headers["Set-Cookie"]
    assert "Sign up" in client.get("/register", headers={"Accept-Language": "ru"}).get_data(as_text=True)
    client.get("/lang/ru")
    assert "Регистрация" in client.get("/register").get_data(as_text=True)


def test_flash_translated(client):
    client.get("/lang/ru")
    r = register(client, "x")
    assert "Логин: 3–32 символа" in r.get_data(as_text=True)


def test_unknown_language_rejected(client):
    assert client.get("/lang/xx").status_code == 404


def test_no_open_redirect(client):
    for ref in ("http://evil.com/phish", "https://evil.com/", "http://localhost//evil.com",
                "http://localhost/\\evil.com", "javascript:alert(1)"):
        r = client.get("/lang/en", headers={"Referer": ref})
        assert r.location == "/", ref
    assert client.get("/lang/en").location == "/"


def test_file_size_units_translated(client):
    import io
    from conftest import post_message
    register(client)
    post_message(client, file=(io.BytesIO(b"x" * 2048), "a.bin"))
    assert "2.0 KB" in client.get("/").get_data(as_text=True)
    client.get("/lang/ru")
    assert "2.0 КБ" in client.get("/").get_data(as_text=True)
