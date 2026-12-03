import mimetypes
import os
import secrets
from datetime import timedelta
from pathlib import Path

from flask import Flask, abort, flash, g, redirect, request, session
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from werkzeug.exceptions import RequestEntityTooLarge
from werkzeug.middleware.proxy_fix import ProxyFix

from . import i18n
from .migrate import migrate
from .ratelimit import Limiter


mimetypes.add_type("application/manifest+json", ".webmanifest")


def _bool(name, default="false"):
    return os.environ.get(name, default).strip().lower() in ("1", "true", "yes", "on")


def create_app(test_config=None):
    app = Flask(__name__)
    app.config.update(
        SECRET_KEY=os.environ.get("SECRET_KEY"),
        DATABASE_URL=os.environ.get("DATABASE_URL", "sqlite:///notes.db"),
        UPLOAD_DIR=os.environ.get("UPLOAD_DIR", "uploads"),
        MAX_UPLOAD_MB=int(os.environ.get("MAX_UPLOAD_MB", "250")),
        QUOTA_MB=int(os.environ.get("QUOTA_MB", "512")),
        ALLOW_REGISTRATION=_bool("ALLOW_REGISTRATION", "true"),
        SESSION_COOKIE_SECURE=_bool("SESSION_COOKIE_SECURE"),
        TRUST_PROXY=_bool("TRUST_PROXY"),
        SESSION_COOKIE_HTTPONLY=True,
        SESSION_COOKIE_SAMESITE="Lax",
        PERMANENT_SESSION_LENGTH=timedelta(days=30),
    )
    if test_config:
        app.config.update(test_config)
    key = app.config["SECRET_KEY"] or ""
    if key == "change-me" or len(key) < 32:
        raise RuntimeError(
            "SECRET_KEY must be set to a random value of at least 32 characters, e.g. "
            "python -c \"import secrets;print(secrets.token_urlsafe(48))\""
        )
    app.config["MAX_CONTENT_LENGTH"] = app.config["MAX_UPLOAD_MB"] * 1024 * 1024
    app.config["UPLOAD_DIR"] = str(Path(app.config["UPLOAD_DIR"]).resolve())
    Path(app.config["UPLOAD_DIR"]).mkdir(parents=True, exist_ok=True)

    if app.config["TRUST_PROXY"]:
        app.wsgi_app = ProxyFix(app.wsgi_app, x_for=1, x_proto=1, x_host=1)

    migrate(app.config["DATABASE_URL"])
    engine = create_engine(app.config["DATABASE_URL"], pool_pre_ping=True)
    app.extensions["db_sessionmaker"] = sessionmaker(engine, expire_on_commit=False)
    app.extensions["login_limiter"] = Limiter()

    @app.teardown_appcontext
    def close_db(exc):
        db = g.pop("db", None)
        if db is not None:
            db.close()

    @app.before_request
    def check_csrf():
        # The OS share sheet can't send our token; Sec-Fetch-Site (unforgeable by pages) proves it isn't cross-site.
        if request.path == "/share" and request.headers.get("Sec-Fetch-Site") in ("none", "same-origin"):
            return
        if request.method == "POST":
            # request.form raises 413 for oversized bodies; the 413 handler below takes over.
            token = request.form.get("csrf_token", "")
            expected = session.get("csrf", "")
            if not expected or not secrets.compare_digest(token.encode(), expected.encode()):
                abort(400)

    @app.errorhandler(RequestEntityTooLarge)
    def too_large(e):
        flash("file_too_large")
        return redirect("/")

    @app.after_request
    def security_headers(resp):
        resp.headers["X-Content-Type-Options"] = "nosniff"
        resp.headers["Content-Security-Policy"] = (
            "default-src 'self'; img-src 'self'; style-src 'self'; script-src 'self'; frame-ancestors 'none'"
        )
        return resp

    def csrf_token():
        if "csrf" not in session:
            session["csrf"] = secrets.token_urlsafe(32)
        return session["csrf"]

    app.jinja_env.globals.update(t=i18n.t, get_lang=i18n.get_lang, csrf_token=csrf_token)

    from .views import bp

    app.register_blueprint(bp)
    return app
