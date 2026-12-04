import hashlib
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
from sqlalchemy import delete, func, select, text as sql_text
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
    # A password change bumps pw_version, which logs out every other device.
    if uid and (g.user is None or session.get("pwv") != pw_version(g.user)):
        session.clear()
        g.user = None


def pw_version(user):
    return hashlib.sha256(user.password_hash.encode()).hexdigest()[:16]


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
    session["pwv"] = pw_version(user)


def used_bytes(uid):
    return db().scalar(select(func.coalesce(func.sum(Message.file_size), 0)).where(Message.user_id == uid))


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
        limiter = current_app.extensions["login_limiter"]
        key = (request.remote_addr, username)
        if limiter.blocked(key):
            flash("too_many_attempts")
            return render_template("auth.html", mode="login"), 429
        user = db().scalar(select(User).where(User.username == username))
        # Check against a dummy hash for unknown users so timing doesn't reveal which usernames exist.
        ok = check_password_hash(user.password_hash if user else DUMMY_HASH, request.form.get("password", ""))
        if user and ok:
            limiter.reset(key)
            start_session(user)
            return redirect("/")
        limiter.fail(key)
        flash("bad_credentials")
    return render_template("auth.html", mode="login")


@bp.post("/logout")
def logout():
    session.clear()
    return redirect("/login")


@bp.get("/")
def feed():
    if g.user is None:
        return render_template("landing.html")
    before = request.args.get("before", type=int)  # keyset pagination: ?before=<oldest shown id>
    q = select(Message).where(Message.user_id == g.user.id)
    if before is not None:
        q = q.where(Message.id < before)
    rows = db().scalars(q.order_by(Message.id.desc()).limit(FEED_LIMIT + 1)).all()
    quota = current_app.config["QUOTA_MB"] * 1024 * 1024
    return render_template(
        "feed.html", messages=list(reversed(rows[:FEED_LIMIT])), has_more=len(rows) > FEED_LIMIT,
        before=before, quota=quota, used=used_bytes(g.user.id) if quota else None,
    )


@bp.post("/messages")
@login_required
def create_message():
    return _save_message(request.form.get("text", ""), request.files.get("file"))


@bp.post("/share")
@login_required
def share():
    # shortcut: keeps only the first shared file, and a share while logged out is lost (redirect to /login);
    # fine for a personal board, revisit if people share several files at once.
    parts = [request.form.get(k, "") for k in ("title", "text", "url")]
    return _save_message("\n".join(p for p in parts if p.strip()), request.files.get("file"))


def _save_message(text, file):
    # Postgres rejects NUL in text/varchar columns.
    text = text.replace("\x00", "")
    text = text if text.strip() else None  # keep indentation of pasted code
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
            quota = current_app.config["QUOTA_MB"] * 1024 * 1024
            # shortcut: parallel uploads can each pass this check and overshoot the quota by one file;
            # fine for a personal board, lock per user if quotas must be exact.
            if quota and used_bytes(g.user.id) + m.file_size > quota:
                path.unlink()
                flash("quota_exceeded")
                return redirect("/")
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


@bp.get("/account")
@login_required
def account():
    return render_template("account.html")


def current_password_ok():
    # Same limiter as login, so a stolen session can't brute-force the current password.
    limiter = current_app.extensions["login_limiter"]
    key = ("account", g.user.id)
    if limiter.blocked(key):
        flash("too_many_attempts")
        return False
    if check_password_hash(g.user.password_hash, request.form.get("current_password", "")):
        limiter.reset(key)
        return True
    limiter.fail(key)
    flash("wrong_password")
    return False


@bp.post("/account/password")
@login_required
def change_password():
    new = request.form.get("new_password", "")
    if len(new) < 8:
        flash("password_short")
    elif current_password_ok():
        g.user.password_hash = generate_password_hash(new)
        db().commit()
        start_session(g.user)
        flash("password_changed")
    return redirect("/account")


@bp.post("/account/delete")
@login_required
def delete_account():
    if not current_password_ok():
        return redirect("/account")
    keys = db().scalars(
        select(Message.file_key).where(Message.user_id == g.user.id, Message.file_key.is_not(None))
    ).all()
    # Explicit delete: SQLite doesn't enforce ON DELETE CASCADE without PRAGMA foreign_keys.
    db().execute(delete(Message).where(Message.user_id == g.user.id))
    db().delete(g.user)
    db().commit()
    for key in keys:
        (Path(current_app.config["UPLOAD_DIR"]) / key).unlink(missing_ok=True)
    session.clear()
    flash("account_deleted")
    return redirect("/login")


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


@bp.get("/sw.js")
def service_worker():
    # Served from the root so its scope covers the whole site.
    resp = send_from_directory(current_app.static_folder, "sw.js", mimetype="text/javascript")
    resp.headers["Cache-Control"] = "no-cache"
    return resp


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
