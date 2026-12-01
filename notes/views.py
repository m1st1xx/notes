import mimetypes
import re
import secrets
import uuid
from datetime import timezone
from functools import wraps
from pathlib import Path
from urllib.parse import urlsplit

from flask import (
    Blueprint, abort, current_app, flash, g, make_response, redirect, render_template,
    request, send_from_directory, session,
)
from sqlalchemy import select, text as sql_text
from sqlalchemy.exc import IntegrityError
from werkzeug.security import check_password_hash, generate_password_hash

from .i18n import LANGS, t
from .models import Message, User

bp = Blueprint("notes", __name__)

USERNAME_RE = re.compile(r"[a-z0-9_.-]{3,32}")
MAX_TEXT = 100_000
FEED_LIMIT = 200
INLINE_IMAGE_TYPES = {"image/png", "image/jpeg", "image/gif", "image/webp"}
DUMMY_HASH = generate_password_hash(secrets.token_urlsafe(16))


def db():
    if "db" not in g:
        g.db = current_app.extensions["db_sessionmaker"]()
    return g.db


@bp.before_app_request
def load_user():
    uid = session.get("user_id")
    g.user = db().get(User, uid) if uid else None
    if uid and g.user is None:
        session.clear()


def login_required(view):
    @wraps(view)
    def wrapped(*args, **kwargs):
        if g.user is None:
            return redirect("/login")
        return view(*args, **kwargs)
    return wrapped


def own_message(message_id):
    m = db().scalar(select(Message).where(Message.id == message_id, Message.user_id == g.user.id))
    if m is None:
        abort(404)
    return m


def image_type(m):
    mime = mimetypes.guess_type(m.file_name or "")[0]
    return mime if m.file_key and mime in INLINE_IMAGE_TYPES else None


@bp.app_template_global()
def is_image(m):
    return image_type(m) is not None


@bp.app_template_filter()
def iso(dt):
    # SQLite drops tzinfo; values are always stored as UTC.
    return (dt if dt.tzinfo else dt.replace(tzinfo=timezone.utc)).isoformat()


@bp.app_template_filter("human_size")
def human_size_filter(n):
    return human_size(n, t("size_units").split())


def human_size(n, units=("B", "KB", "MB", "GB")):
    for unit in units:
        if n < 1024 or unit == units[-1]:
            return f"{n} {unit}" if unit == units[0] else f"{n:.1f} {unit}"
        n /= 1024


def start_session(user):
    session.clear()
    session.permanent = True
    session["user_id"] = user.id


@bp.route("/register", methods=["GET", "POST"])
def register():
    if not current_app.config["ALLOW_REGISTRATION"]:
        abort(404)
    if request.method == "POST":
        username = request.form.get("username", "").strip().lower()
        password = request.form.get("password", "")
        if not USERNAME_RE.fullmatch(username):
            flash("username_invalid")
        elif len(password) < 8:
            flash("password_short")
        else:
            user = User(username=username, password_hash=generate_password_hash(password))
            db().add(user)
            try:
                db().commit()
            except IntegrityError:
                db().rollback()
                flash("username_taken")
            else:
                start_session(user)
                return redirect("/")
    return render_template("auth.html", mode="register")


@bp.route("/login", methods=["GET", "POST"])
def login():
    if request.method == "POST":
        username = request.form.get("username", "").strip().lower()
        user = db().scalar(select(User).where(User.username == username))
        # Check against a dummy hash for unknown users so timing doesn't reveal which usernames exist.
        ok = check_password_hash(user.password_hash if user else DUMMY_HASH, request.form.get("password", ""))
        if user and ok:
            start_session(user)
            return redirect("/")
        flash("bad_credentials")
    return render_template("auth.html", mode="login")


@bp.post("/logout")
def logout():
    session.clear()
    return redirect("/login")


@bp.get("/")
@login_required
def feed():
    # shortcut: no pagination; add "load older" when someone has >200 messages
    rows = db().scalars(
        select(Message).where(Message.user_id == g.user.id)
        .order_by(Message.created_at.desc(), Message.id.desc()).limit(FEED_LIMIT)
    ).all()
    return render_template("feed.html", messages=list(reversed(rows)))


@bp.post("/messages")
@login_required
def create_message():
    # Postgres rejects NUL in text/varchar columns.
    text = request.form.get("text", "").replace("\x00", "")
    text = text if text.strip() else None  # keep indentation of pasted code
    file = request.files.get("file")
    if file is not None and not file.filename:
        file = None
    if text is None and file is None:
        flash("empty_message")
        return redirect("/")
    if text and len(text) > MAX_TEXT:
        flash("text_too_long")
        return redirect("/")

    m = Message(user_id=g.user.id, text=text)
    path = None
    if file is not None:
        m.file_key = uuid.uuid4().hex
        # Browsers may send a full client path; keep only the last component, for display.
        m.file_name = re.split(r"[\\/]", file.filename.replace("\x00", ""))[-1][:255] or "file"
        path = Path(current_app.config["UPLOAD_DIR"]) / m.file_key
    try:
        if path:
            file.save(path)
            m.file_size = path.stat().st_size
        db().add(m)
        db().commit()
    except Exception:
        if path:
            path.unlink(missing_ok=True)
        raise
    return redirect("/")


@bp.post("/messages/<int:message_id>/delete")
@login_required
def delete_message(message_id):
    m = own_message(message_id)
    key = m.file_key
    db().delete(m)
    db().commit()
    if key:
        (Path(current_app.config["UPLOAD_DIR"]) / key).unlink(missing_ok=True)
    return redirect("/")


@bp.get("/files/<int:message_id>")
@login_required
def download(message_id):
    m = own_message(message_id)
    if not m.file_key:
        abort(404)
    return send_from_directory(
        current_app.config["UPLOAD_DIR"], m.file_key, as_attachment=True, download_name=m.file_name
    )


@bp.get("/files/<int:message_id>/view")
@login_required
def view_file(message_id):
    m = own_message(message_id)
    mime = image_type(m)
    if mime is None:
        abort(404)
    return send_from_directory(
        current_app.config["UPLOAD_DIR"], m.file_key, mimetype=mime, download_name=m.file_name
    )


@bp.get("/healthz")
def healthz():
    db().execute(sql_text("SELECT 1"))
    return "ok"


@bp.get("/lang/<code>")
def set_lang(code):
    if code not in LANGS:
        abort(404)
    target = "/"
    if request.referrer:
        ref = urlsplit(request.referrer)
        # Only same-host referrers; reject "//evil" and "/\evil" which browsers treat as external.
        if ref.scheme in ("http", "https") and ref.netloc == request.host \
                and ref.path.startswith("/") and ref.path[1:2] not in ("/", "\\"):
            target = ref.path + (f"?{ref.query}" if ref.query else "")
    resp = make_response(redirect(target))
    resp.set_cookie("lang", code, max_age=365 * 24 * 3600, samesite="Lax", httponly=True,
                    secure=current_app.config["SESSION_COOKIE_SECURE"])
    return resp
